"""Unified git diff parser, hunk header validator, security checker, and dry-run applier."""
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

HUNK_HEADER_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(.*)$")
DIFF_GIT_RE = re.compile(r"^diff --git a/(.+?) b/(.+)$")


class PatchValidationError(ValueError):
    """Raised when diff input is malformed beyond recovery."""


@dataclass(frozen=True)
class PatchHunk:
    """Single @@ hunk inside a unified file diff."""

    old_start: int
    old_count: int
    new_start: int
    new_count: int
    section_header: str
    lines: Tuple[str, ...]
    start_line_in_patch: int

    @property
    def actual_old_count(self) -> int:
        return sum(1 for ln in self.lines if ln.startswith((" ", "-")))

    @property
    def actual_new_count(self) -> int:
        return sum(1 for ln in self.lines if ln.startswith((" ", "+")))

    def to_dict(self) -> Dict[str, object]:
        return {
            "old_start": self.old_start,
            "old_count": self.old_count,
            "new_start": self.new_start,
            "new_count": self.new_count,
            "actual_old_count": self.actual_old_count,
            "actual_new_count": self.actual_new_count,
            "line_count": len(self.lines),
        }


@dataclass(frozen=True)
class FilePatch:
    """Parsed unified diff for a single file."""

    old_path: str
    new_path: str
    is_new_file: bool = False
    is_deleted_file: bool = False
    hunks: Tuple[PatchHunk, ...] = ()

    @property
    def target_path(self) -> str:
        return self.old_path if self.is_deleted_file else self.new_path

    def to_dict(self) -> Dict[str, object]:
        return {
            "old_path": self.old_path,
            "new_path": self.new_path,
            "is_new_file": self.is_new_file,
            "is_deleted_file": self.is_deleted_file,
            "hunks": [h.to_dict() for h in self.hunks],
        }


@dataclass(frozen=True)
class PatchIssue:
    """Validation or dry-run failure finding."""

    code: str
    severity: str
    path: str
    message: str
    hunk_index: Optional[int] = None

    def to_dict(self) -> Dict[str, object]:
        return {
            "code": self.code,
            "severity": self.severity,
            "path": self.path,
            "message": self.message,
            "hunk_index": self.hunk_index,
        }


@dataclass(frozen=True)
class PatchValidationReport:
    """Result of validating and dry-run applying a unified diff."""

    valid: bool
    files: List[FilePatch]
    issues: List[PatchIssue]
    patched_files: Dict[str, str]
    deleted_files: List[str]

    def to_dict(self) -> Dict[str, object]:
        return {
            "valid": self.valid,
            "files": [f.to_dict() for f in self.files],
            "issues": [i.to_dict() for i in self.issues],
            "patched_files": sorted(self.patched_files.keys()),
            "deleted_files": self.deleted_files,
        }


def _strip_diff_prefix(raw: str) -> str:
    cleaned = raw.strip()
    if cleaned == "/dev/null":
        return "/dev/null"
    if cleaned.startswith(("a/", "b/")):
        return cleaned[2:]
    return cleaned


def _is_unsafe_path(path: str) -> Optional[str]:
    if path == "/dev/null":
        return None
    if not path or "\x00" in path:
        return "Empty path or null byte detected."
    norm = path.replace("\\", "/")
    if norm.startswith("/") or (len(norm) >= 2 and norm[1] == ":"):
        return f"Absolute target path forbidden: {path!r}"
    parts = norm.split("/")
    if ".." in parts:
        return f"Path traversal '..' forbidden: {path!r}"
    return None


def parse_unified_diff(patch_text: str) -> List[FilePatch]:
    """Parse a unified git diff string into FilePatch and PatchHunk structures."""
    if not isinstance(patch_text, str) or not patch_text.strip():
        raise PatchValidationError("Patch text must be a non-empty string.")

    lines = patch_text.splitlines()
    files: List[FilePatch] = []
    idx = 0
    n = len(lines)

    while idx < n:
        line = lines[idx]
        if line.startswith("diff --git ") or line.startswith("--- "):
            old_path = ""
            new_path = ""
            is_new = False
            is_del = False
            hunks: List[PatchHunk] = []

            if line.startswith("diff --git "):
                m_git = DIFF_GIT_RE.match(line)
                if m_git:
                    old_path = m_git.group(1)
                    new_path = m_git.group(2)
                idx += 1
                while idx < n and not lines[idx].startswith(("--- ", "diff --git ")):
                    if lines[idx].startswith("new file mode"):
                        is_new = True
                    elif lines[idx].startswith("deleted file mode"):
                        is_del = True
                    idx += 1

            if idx < n and lines[idx].startswith("--- "):
                raw_old = lines[idx][4:].split("\t")[0]
                if raw_old.strip() == "/dev/null":
                    is_new = True
                else:
                    old_path = _strip_diff_prefix(raw_old)
                idx += 1

            if idx < n and lines[idx].startswith("+++ "):
                raw_new = lines[idx][4:].split("\t")[0]
                if raw_new.strip() == "/dev/null":
                    is_del = True
                else:
                    new_path = _strip_diff_prefix(raw_new)
                idx += 1

            while idx < n and not lines[idx].startswith(("diff --git ", "--- ")):
                cur = lines[idx]
                m_hunk = HUNK_HEADER_RE.match(cur)
                if m_hunk:
                    old_start = int(m_hunk.group(1))
                    old_count = 1 if m_hunk.group(2) is None else int(m_hunk.group(2))
                    new_start = int(m_hunk.group(3))
                    new_count = 1 if m_hunk.group(4) is None else int(m_hunk.group(4))
                    section = m_hunk.group(5).strip()
                    hunk_start_ln = idx + 1
                    idx += 1
                    hunk_lines: List[str] = []
                    while idx < n:
                        hl = lines[idx]
                        if hl.startswith(("diff --git ", "--- ", "@@ ")):
                            break
                        if hl.startswith("\\ No newline at end of file"):
                            idx += 1
                            continue
                        if hl.startswith((" ", "+", "-")):
                            hunk_lines.append(hl)
                            idx += 1
                        elif hl == "":
                            # Empty trailing line outside hunk or blank context line missing space
                            break
                        else:
                            raise PatchValidationError(f"Invalid hunk line at line {idx + 1}: {hl!r}")
                    hunks.append(
                        PatchHunk(
                            old_start=old_start,
                            old_count=old_count,
                            new_start=new_start,
                            new_count=new_count,
                            section_header=section,
                            lines=tuple(hunk_lines),
                            start_line_in_patch=hunk_start_ln,
                        )
                    )
                else:
                    idx += 1

            if not old_path and not new_path:
                raise PatchValidationError("Encountered diff block without file paths.")
            files.append(
                FilePatch(
                    old_path=old_path or new_path,
                    new_path=new_path or old_path,
                    is_new_file=is_new,
                    is_deleted_file=is_del,
                    hunks=tuple(hunks),
                )
            )
        else:
            idx += 1

    if not files:
        raise PatchValidationError("No unified diff headers or hunks found.")
    return files


def _find_hunk_position(
    target_lines: List[str],
    expected_old: List[str],
    preferred_idx: int,
    max_fuzz_offset: int,
) -> Optional[int]:
    """Locate exact matching slice near preferred_idx within +-max_fuzz_offset."""
    need = len(expected_old)
    if need == 0:
        return max(0, min(preferred_idx, len(target_lines)))
    if 0 <= preferred_idx <= len(target_lines) - need:
        if target_lines[preferred_idx : preferred_idx + need] == expected_old:
            return preferred_idx
    for delta in range(1, max_fuzz_offset + 1):
        for cand in (preferred_idx - delta, preferred_idx + delta):
            if 0 <= cand <= len(target_lines) - need:
                if target_lines[cand : cand + need] == expected_old:
                    return cand
    return None


def validate_and_apply_patch(
    patch_text: str,
    source_files: Optional[Dict[str, str]] = None,
    max_fuzz_offset: int = 3,
) -> PatchValidationReport:
    """Validate patch headers, path safety, hunk line counts, and simulate dry-run application."""
    parsed = parse_unified_diff(patch_text)
    issues: List[PatchIssue] = []
    files_map = dict(source_files or {})
    patched_files: Dict[str, str] = {}
    deleted_files: List[str] = []

    for fpatch in parsed:
        for check_path in (fpatch.old_path, fpatch.new_path):
            unsafe = _is_unsafe_path(check_path)
            if unsafe:
                issues.append(PatchIssue("PATH_TRAVERSAL", "error", check_path, unsafe))

        if not fpatch.hunks:
            issues.append(PatchIssue("EMPTY_FILE_PATCH", "warning", fpatch.target_path, "File diff has zero hunks."))

        for h_idx, hunk in enumerate(fpatch.hunks):
            if hunk.actual_old_count != hunk.old_count:
                issues.append(
                    PatchIssue(
                        "HUNK_OLD_COUNT_MISMATCH",
                        "error",
                        fpatch.target_path,
                        f"Hunk {h_idx} header declares -{hunk.old_count} lines but body has {hunk.actual_old_count}.",
                        hunk_index=h_idx,
                    )
                )
            if hunk.actual_new_count != hunk.new_count:
                issues.append(
                    PatchIssue(
                        "HUNK_NEW_COUNT_MISMATCH",
                        "error",
                        fpatch.target_path,
                        f"Hunk {h_idx} header declares +{hunk.new_count} lines but body has {hunk.actual_new_count}.",
                        hunk_index=h_idx,
                    )
                )

        if source_files is None:
            continue

        # Skip dry-run apply if file already has structural or security errors
        if any(i.path in (fpatch.old_path, fpatch.new_path, fpatch.target_path) and i.severity == "error" for i in issues):
            continue

        if fpatch.is_new_file:
            if fpatch.new_path in files_map:
                issues.append(PatchIssue("TARGET_ALREADY_EXISTS", "error", fpatch.new_path, "Cannot create file that already exists."))
                continue
            current_lines: List[str] = []
        else:
            if fpatch.old_path not in files_map:
                issues.append(PatchIssue("TARGET_MISSING", "error", fpatch.old_path, "Target file not found in source_files."))
                continue
            current_lines = files_map[fpatch.old_path].splitlines()

        cumulative_shift = 0
        failed_apply = False
        for h_idx, hunk in enumerate(fpatch.hunks):
            expected_old = [ln[1:] for ln in hunk.lines if ln.startswith((" ", "-"))]
            replacement = [ln[1:] for ln in hunk.lines if ln.startswith((" ", "+"))]
            preferred = 0 if hunk.old_start == 0 else (hunk.old_start - 1 + cumulative_shift)
            pos = _find_hunk_position(current_lines, expected_old, preferred, max_fuzz_offset)
            if pos is None:
                issues.append(
                    PatchIssue(
                        "CONTEXT_MISMATCH",
                        "error",
                        fpatch.target_path,
                        f"Hunk {h_idx} context/deleted lines did not match target near line {preferred + 1}.",
                        hunk_index=h_idx,
                    )
                )
                failed_apply = True
                break
            current_lines = current_lines[:pos] + replacement + current_lines[pos + len(expected_old) :]
            cumulative_shift += len(replacement) - len(expected_old)

        if not failed_apply:
            if fpatch.is_deleted_file:
                deleted_files.append(fpatch.old_path)
            else:
                had_trailing_nl = (
                    files_map[fpatch.old_path].endswith("\n")
                    if not fpatch.is_new_file and fpatch.old_path in files_map
                    else True
                )
                out = "\n".join(current_lines)
                if current_lines and had_trailing_nl:
                    out += "\n"
                patched_files[fpatch.new_path] = out

    has_errors = any(i.severity == "error" for i in issues)
    return PatchValidationReport(
        valid=not has_errors,
        files=parsed,
        issues=issues,
        patched_files=patched_files,
        deleted_files=deleted_files,
    )

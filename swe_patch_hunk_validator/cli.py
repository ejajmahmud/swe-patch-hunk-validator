"""CLI entrypoint for swe-patch-hunk-validator."""
import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional

from .core import PatchValidationError, validate_and_apply_patch


def _demo_data() -> tuple:
    patch = (
        "diff --git a/src/calc.py b/src/calc.py\n"
        "--- a/src/calc.py\n"
        "+++ b/src/calc.py\n"
        "@@ -1,4 +1,5 @@\n"
        " def add(a, b):\n"
        "-    return a - b\n"
        "+    # fixed addition\n"
        "+    return a + b\n"
        " \n"
        " def mul(a, b):\n"
    )
    files = {"src/calc.py": "def add(a, b):\n    return a - b\n\ndef mul(a, b):\n    return a * b\n"}
    return patch, files


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="swe-patch-hunk-validator",
        description="Validate unified git diff hunks, path safety, and simulate dry-run patch application.",
    )
    parser.add_argument("--demo", action="store_true", help="Run built-in unified diff validation & dry-run demo")
    parser.add_argument("--input", type=str, help="Path to a .patch/.diff file or JSON {'patch': str, 'files': {...}}")
    parser.add_argument("--json", action="store_true", help="Emit structured JSON output")
    parser.add_argument("--fuzz", type=int, default=3, help="Max fuzz offset lines during dry-run")
    args = parser.parse_args(argv)

    if not args.demo and not args.input:
        parser.error("Provide --demo or --input <path>")

    try:
        if args.demo:
            patch_text, source_files = _demo_data()
        else:
            p = Path(args.input)
            raw = p.read_text(encoding="utf-8")
            if p.suffix.lower() == ".json":
                payload = json.loads(raw)
                patch_text = payload["patch"]
                source_files = payload.get("files")
            else:
                patch_text = raw
                source_files = None
        report = validate_and_apply_patch(patch_text, source_files=source_files, max_fuzz_offset=args.fuzz)
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError, PatchValidationError) as exc:
        print(json.dumps({"error": str(exc)}, indent=2), file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print(
            f"valid={report.valid} files={len(report.files)} "
            f"issues={len(report.issues)} patched={len(report.patched_files)}"
        )
    return 0 if report.valid else 2


if __name__ == "__main__":
    raise SystemExit(main())

# SWE Patch Hunk Validator ⚡

<p align="center">
  <img src="assets/architecture.svg" alt="SWE Patch Hunk Validator Architecture" width="100%">
</p>

<p align="center">
  <a href="https://github.com/ejajmahmud/swe-patch-hunk-validator/releases"><img src="https://img.shields.io/github/v/release/ejajmahmud/swe-patch-hunk-validator?color=blue&label=version" alt="GitHub release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-3.9+-3776AB.svg?style=flat&logo=python&logoColor=white" alt="Python 3.9+"></a>
  <a href="https://github.com/ejajmahmud/swe-patch-hunk-validator/actions"><img src="https://img.shields.io/badge/tests-passing-brightgreen.svg" alt="Tests"></a>
</p>

**SWE Patch Hunk Validator** is a production-ready developer tool and connector: Parses unified git diff patches, validates hunk line counts, detects path traversal or target context mismatches, and simulates dry-run patch application.

---

## 🚀 Problem Statement

Coding agents frequently emit hallucinated unified diffs with miscounted @@ hunk headers, path traversal sequences like ../, or stale context lines that fail silently or corrupt repositories if applied carelessly.

---

## ⚡ Architecture Flow

```mermaid
flowchart LR
    Diff["Raw Unified Git Diff"] --> Parse["File & Hunk Parser"]
    Parse --> Sec["Path Traversal & Mode Guard"]
    Parse --> Count["Hunk Line-Count Verifier"]
    Sec --> DryRun["Virtual Dry-Run Applier"]
    Count --> DryRun
    Files["Target Source Files"] --> DryRun
    DryRun --> Report["PatchValidationReport"]
```

---

## 📊 Performance Benchmarks

| Metric | Blind `git apply` | Line Regex Check | SWE Patch Hunk Validator | Improvement |
|---|---|---|---|---|
| Hallucinated Hunk Counts | Fails cryptically | Unchecked | Exact old/new count audit | **Instant diagnostic** |
| Path Traversal Safety | Relies on git config | Missing | Strict pre-apply guard | **Blocks `../` escapes** |
| In-Memory Simulation | Mutates working tree | None | Pure virtual file output | **Zero disk side effects** |

---

## 🛠️ Installation & Quickstart

```bash
pip install swe_patch_hunk_validator
```

### Python API

```python
from swe_patch_hunk_validator import validate_and_apply_patch

patch = "--- a/app.py\n+++ b/app.py\n@@ -1,3 +1,3 @@\n x = 1\n-y = 2\n+y = 3\n z = 4\n"
report = validate_and_apply_patch(patch, {"app.py": "x = 1\ny = 2\nz = 4\n"})
print(report.valid, report.patched_files["app.py"])
```

### CLI Usage

```bash
swe-patch-hunk-validator --help
```

---

## 📄 License

MIT License © 2026 Ejaj Mahmud

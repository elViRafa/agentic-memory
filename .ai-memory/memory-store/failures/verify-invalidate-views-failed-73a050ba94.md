---
store_path: failures/verify-invalidate-views-failed-73a050ba94
title: "verify._invalidate_views failed with ValueError on EOF '\\n---' frontmatter and m"
summary: "verify._invalidate_views failed with ValueError on EOF '\\n---' frontmatter and missing closing delimiter; Linux mypy failed with attr-defined on os.name == 'nt' guarding st_reparse_tag and IO_REPARSE_"
priority: medium
tags: [failure, fix, linux, mypy, p1, verify, windows]
schema_version: 1.3
last_updated: "2026-12-28T08:04:59-03:00"
valid_from: "2026-12-28T08:04:59-03:00"
occurrences: 1
error_signature: "verify._invalidate_views failed with valueerror on eof <val> frontmatter and missing closing delimiter; linux mypy failed with attr-defined on os.name == <val> guarding st_reparse_tag and io_reparse_tag_mount_point in _shared.py"
failure_key: valueerror
---

## Occurrence 1 — 2026-12-28T08:04:59-03:00

**Error:**
verify._invalidate_views failed with ValueError on EOF '\n---' frontmatter and missing closing delimiter; Linux mypy failed with attr-defined on os.name == 'nt' guarding st_reparse_tag and IO_REPARSE_TAG_MOUNT_POINT in _shared.py

**Fix:**
In verify.py _invalidate_views, handle both '\n---\n' and EOF '\n---' explicitly, raise FrontmatterError when missing delimiter, and catch ValueError alongside (OSError, UnicodeDecodeError, FrontmatterError). In _shared.py, switch Windows reparse-tag guards from os.name == 'nt' to sys.platform == 'win32' so mypy narrows platform attributes on Linux and Windows.

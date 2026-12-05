"""Diagnose interpreter, installation, provider, and hook health."""

from __future__ import annotations

import os
import re
import shlex
import shutil
import sys
from pathlib import Path

from memory_fabric.paths import project_root
from memory_fabric.version import __version__

_FABRIC_BIN_NAMES = frozenset(
    {"ai-memory", "ai-memory.exe", "memory-fabric-mcp", "memory-fabric-mcp.exe"}
)


def _version_tuple(text: str) -> tuple[int, ...] | None:
    match = re.search(r"(\d+)\.(\d+)\.(\d+)", text)
    if not match:
        return None
    return tuple(int(part) for part in match.groups())


def _version_near_binary(binary: Path) -> str | None:
    """Read ``memory_fabric/version.py`` from the venv that holds ``binary``."""
    try:
        root = binary.resolve().parent.parent
    except OSError:
        return None
    candidates: list[Path] = []
    lib = root / "lib"
    if lib.is_dir():
        candidates.extend(lib.glob("python*/site-packages/memory_fabric/version.py"))
    windows = root / "Lib" / "site-packages" / "memory_fabric" / "version.py"
    if windows.is_file():
        candidates.append(windows)
    for path in candidates:
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        match = re.search(r"""__version__\s*=\s*["']([^"']+)["']""", text)
        if match:
            return match.group(1)
    return None


def _older_than_doctor(version: str) -> bool:
    found = _version_tuple(version)
    running = _version_tuple(__version__)
    if found is None or running is None:
        return False
    return found < running


def _mcp_fabric_binaries(root: Path) -> list[Path]:
    path = root / ".cursor" / "mcp.json"
    if not path.is_file():
        return []
    try:
        import json as _json

        data = _json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return []
    servers = data.get("mcpServers") if isinstance(data, dict) else None
    if not isinstance(servers, dict):
        return []
    found: list[Path] = []
    for spec in servers.values():
        if not isinstance(spec, dict):
            continue
        tokens = [str(spec.get("command") or "")]
        args = spec.get("args") or []
        if isinstance(args, list):
            tokens.extend(str(arg) for arg in args)
        for token in tokens:
            name = Path(token).name
            if name not in _FABRIC_BIN_NAMES:
                continue
            candidate = Path(token)
            if not candidate.is_file():
                resolved = shutil.which(token)
                candidate = Path(resolved) if resolved else candidate
            if candidate.is_file():
                found.append(candidate)
    return found


def _check_install_drift(cwd: str, warnings: list[str]) -> None:
    """Warn when PATH, the project venv, or the MCP server is an older fabric.

    The tested machine had three coexisting copies (0.3.0 global on PATH,
    0.5.0 in the uvx cache, 0.7.0 in the project venv) with no signal — old
    hooks or other shells silently ran a stale version. A later field host
    ran pipx 1.4.2 beside a project venv still on 1.2.2.
    """
    on_path = shutil.which("ai-memory")
    if on_path:
        try:
            path_binary = Path(on_path).resolve()
            running_dir = Path(sys.executable).resolve().parent
        except OSError:
            path_binary = None
        if (
            path_binary is not None
            and path_binary.parent != running_dir
            and not _same_entry_point(path_binary, running_dir)
        ):
            warnings.append(
                f"`ai-memory` on PATH resolves to `{on_path}`, a different installation than the one "
                f"running this command (`{running_dir}`). Bare `ai-memory` invocations (old git hooks, "
                "other shells) may silently use a stale version."
            )

    root = project_root(cwd)
    labeled: list[tuple[str, Path]] = []
    if on_path:
        labeled.append((f"PATH `{on_path}`", Path(on_path)))
    for folder in ("env", ".venv"):
        for bin_dir in ("bin", "Scripts"):
            for name in ("ai-memory", "ai-memory.exe"):
                candidate = root / folder / bin_dir / name
                if candidate.is_file():
                    labeled.append((f"`{candidate}`", candidate))
    for binary in _mcp_fabric_binaries(root):
        labeled.append((f"MCP server `{binary}`", binary))

    older: list[str] = []
    seen: set[str] = set()
    for label, binary in labeled:
        key = str(binary)
        if key in seen:
            continue
        seen.add(key)
        version = _version_near_binary(binary)
        if version and _older_than_doctor(version):
            older.append(f"{label} is {version}")
    if older:
        warnings.append(
            f"Fabric CLIs are older than this doctor ({__version__}): " + "; ".join(older) + "."
        )


def _same_entry_point(path_binary: Path, running_dir: Path) -> bool:
    """Package managers can copy the same console launcher onto PATH."""
    try:
        launcher = (running_dir / path_binary.name).read_bytes()
        with path_binary.open("rb") as candidate:
            return candidate.read(len(launcher) + 1) == launcher
    except OSError:
        return False


def _check_pypi_drift(warnings: list[str]) -> None:
    """Best-effort comparison of the local version against the latest on PyPI.

    Network access is opt-in (`ai-memory doctor` passes check_network=True,
    the default unless `--offline` is given); any failure — offline, timeout,
    proxy — is silent by design.
    """
    try:
        import json as _json
        import urllib.request

        with urllib.request.urlopen(
            "https://pypi.org/pypi/memory-fabric/json", timeout=2.0
        ) as response:
            data = _json.load(response)
        latest = str(data.get("info", {}).get("version") or "")
    except (OSError, ValueError):
        return
    if latest and latest != __version__:
        warnings.append(
            f"Installed memory-fabric is {__version__} but PyPI's latest is {latest}. If your MCP "
            "client was configured via uvx, its cached server may be even older — re-run "
            "`ai-memory install` after upgrading (or `uv cache clean memory-fabric`)."
        )


def _check_llm_provider(warnings: list[str], check_network: bool) -> None:
    """Preflight the configured LLM provider so a misconfiguration surfaces in
    `ai-memory doctor` instead of as an opaque failure mid-Dream (field-test
    finding AV-2: a nonexistent OLLAMA_MODEL produced a raw HTTP-error string
    with no actionable next step).

    API-key-presence checks are pure env-var reads (no network, always run).
    The Ollama reachability + model-existence check is a real socket call —
    gated behind `check_network` (same opt-out-via-`--offline` flag as the
    PyPI check) even though it defaults to localhost, for the same
    local-first-by-default reasoning as `_check_pypi_drift`.
    """
    provider = (os.environ.get("MEMORY_FABRIC_LLM_PROVIDER") or "").strip().lower()
    if not provider:
        return

    if provider == "gemini":
        if not os.environ.get("GEMINI_API_KEY"):
            warnings.append("MEMORY_FABRIC_LLM_PROVIDER=gemini but GEMINI_API_KEY is not set.")
        return
    if provider == "openai":
        base_url = os.environ.get("OPENAI_API_BASE") or os.environ.get("OPENAI_BASE_URL") or ""
        if not os.environ.get("OPENAI_API_KEY") and (not base_url or "api.openai.com" in base_url):
            warnings.append("MEMORY_FABRIC_LLM_PROVIDER=openai but OPENAI_API_KEY is not set.")
        return
    if provider == "anthropic":
        if not os.environ.get("ANTHROPIC_API_KEY"):
            warnings.append(
                "MEMORY_FABRIC_LLM_PROVIDER=anthropic but ANTHROPIC_API_KEY is not set."
            )
        return
    if provider != "ollama":
        warnings.append(
            f"MEMORY_FABRIC_LLM_PROVIDER is set to an unrecognized value: `{provider}`."
        )
        return

    if not check_network:
        return

    host = (os.environ.get("OLLAMA_HOST") or "http://localhost:11434").rstrip("/")
    model = os.environ.get("OLLAMA_MODEL") or "gemma2"
    try:
        import json as _json
        import urllib.request

        with urllib.request.urlopen(f"{host}/api/tags", timeout=3.0) as response:
            data = _json.load(response)
        installed = {str(m.get("name") or "") for m in data.get("models", [])}
        # Ollama model names carry an implicit ":latest" tag; accept either form.
        installed_bare = {name.split(":", 1)[0] for name in installed}
        if model not in installed and model.split(":", 1)[0] not in installed_bare:
            warnings.append(
                f"Ollama is reachable at {host} but model `{model}` (OLLAMA_MODEL) is not "
                f"installed. Run `ollama pull {model}` or `ollama list` to see available models."
            )
    except (OSError, ValueError):
        warnings.append(
            f"MEMORY_FABRIC_LLM_PROVIDER=ollama but Ollama is not reachable at {host}. "
            "Start Ollama, or check OLLAMA_HOST if it runs elsewhere."
        )


def _check_hook_health(cwd: str, warnings: list[str]) -> None:
    """Warn when installed Memory Fabric git hooks cannot resolve the CLI.

    Resolves the binary the same way the hook script does (pinned path, then
    PATH fallback) so a hook that would silently skip is surfaced here.
    """
    hooks_dir = project_root(cwd) / ".git" / "hooks"
    if not hooks_dir.is_dir():
        return
    for name in ("pre-commit", "post-commit"):
        hook = hooks_dir / name
        if not hook.exists():
            continue
        try:
            content = hook.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if "memory-fabric" not in content and "Memory Fabric" not in content:
            continue
        pinned = re.search(r'^MEMORY_FABRIC_BIN="([^"]+)"', content, re.MULTILINE)
        if pinned:
            try:
                bin_path = shlex.split(pinned[0].split("=", 1)[1])[0]
            except (IndexError, ValueError):
                bin_path = pinned.group(1)
            if Path(bin_path).exists() or shutil.which(bin_path) or shutil.which("ai-memory"):
                continue
            warnings.append(
                f"Git hook `{name}` points at `{bin_path}`, which does not exist, and no "
                "`ai-memory` fallback is on PATH — the hook is being skipped. Re-run "
                "`ai-memory init --install-hooks` from the environment where memory-fabric is installed."
            )
        elif re.search(r"^\s*ai-memory ", content, re.MULTILINE) and not shutil.which("ai-memory"):
            warnings.append(
                f"Git hook `{name}` invokes `ai-memory` via PATH but it is not on PATH — the hook "
                "fails silently on every commit. Re-run `ai-memory init --install-hooks` to pin "
                "the absolute CLI path."
            )


def _check_cursor_session_hooks(cwd: str, warnings: list[str]) -> None:
    """Warn when a Cursor project has no session hooks. Does not install them."""
    root = project_root(cwd)
    cursor_dir = root / ".cursor"
    if not cursor_dir.is_dir() and not (root / "AGENTS.md").is_file():
        return
    if (cursor_dir / "hooks.json").is_file():
        return
    warnings.append(
        "Cursor project has no .cursor/hooks.json, so session start and stop are not recorded. "
        "Run `ai-memory install --client cursor --with-hooks`."
    )

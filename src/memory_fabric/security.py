"""Secret redaction helpers used before writes and provider calls."""

from __future__ import annotations

import math
import re

SECRET_VALUE = "[REDACTED_SECRET]"

_KEY_VALUE_PATTERN = re.compile(
    r"(?i)\b(?P<key>[A-Z0-9_.-]*(?:API[_-]?KEY|TOKEN|SECRET|PASSWORD|PRIVATE[_-]?KEY)[A-Z0-9_.-]*)"
    r"(?P<sep>\s*[:=]\s*)"
    r"(?P<quote>['\"]?)"
    r"(?P<value>[A-Za-z0-9_./+=:-]{12,})"
    r"(?P=quote)"
)

_TOKEN_PATTERNS = [
    re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b"),
]

# Keep Base64 padding and both filesystem separators in the candidate.
_HIGH_ENTROPY_PATTERN = re.compile(r"[A-Za-z0-9+/=_\\-]{40,}")
_BASE64_PATTERN = re.compile(r"[A-Za-z0-9+/]+={0,2}")
_FILE_SUFFIX = re.compile(
    r"(?:\.[\w-]+)*"
    r"\.(?:md|json|py|kt|js|ts|tsx|jsx|yaml|yml|toml|gguf|safetensors|log|txt|csv|ini|xml|sh)"
    r"(?![\w.-])",
    re.IGNORECASE,
)
_IDENTIFIER_WORD = r"(?:[a-z][a-z0-9]{1,23}|[A-Z][A-Z0-9]{1,23}|\d{1,9})"
_DESCRIPTIVE_IDENTIFIER = re.compile(rf"{_IDENTIFIER_WORD}(?:[-_]{_IDENTIFIER_WORD}){{2,}}")
_PATH_COMPONENT = re.compile(r"[a-z]{2,}[a-z0-9_-]*")
_CAMEL_CASE_WORD = re.compile(r"[A-Z][a-z]{2,}")
_URL_LOCATION = re.compile(
    r"\b[A-Za-z][A-Za-z0-9+.-]*://"
    r"""(?:[^\s/@<>()"'?#]+@)?(?P<location>[^\s<>()"'?#]+)"""
)


def redact_secrets(text: str) -> tuple[str, int]:
    """Redact common secret shapes and return the number of replacements."""

    redactions = 0

    def replace_key_value(match: re.Match[str]) -> str:
        nonlocal redactions
        redactions += 1
        quote = match.group("quote")
        return f"{match.group('key')}{match.group('sep')}{quote}{SECRET_VALUE}{quote}"

    redacted = _KEY_VALUE_PATTERN.sub(replace_key_value, text)

    for pattern in _TOKEN_PATTERNS:
        redacted, count = pattern.subn(SECRET_VALUE, redacted)
        redactions += count

    locations = _URL_LOCATION.finditer(redacted)
    location = next(locations, None)

    def replace_entropy(match: re.Match[str]) -> str:
        nonlocal location, redactions
        value = match.group(0)
        if not _looks_like_secret(value):
            return value
        while location is not None and location.end() <= match.start():
            location = next(locations, None)
        if (
            location is not None
            and location.start("location") <= match.start() + len(value) - len(value.lstrip("/"))
            and match.end() <= location.end()
        ):
            return value
        if _FILE_SUFFIX.match(redacted, match.end()) or _is_descriptive_path(value):
            return value
        redactions += 1
        return SECRET_VALUE

    return _HIGH_ENTROPY_PATTERN.sub(replace_entropy, redacted), redactions


def _is_descriptive_path(value: str) -> bool:
    if _DESCRIPTIVE_IDENTIFIER.fullmatch(value):
        return True
    directories, separator, name = value.replace("\\", "/").rpartition("/")
    if not separator or not any(_PATH_COMPONENT.fullmatch(part) for part in directories.split("/")):
        return False
    if _BASE64_PATTERN.fullmatch(value):
        if "+" in value or value.endswith("="):
            return False
        # A lowercase prefix and slash can occur in unpadded Base64.
        if len(value) % 4 == 0:
            return len(_CAMEL_CASE_WORD.findall(name)) >= 2
    return True


def _looks_like_secret(value: str) -> bool:
    if len(value) < 40:
        return False
    if not any(char.isdigit() for char in value):
        return False
    if not any(char.islower() for char in value):
        return False
    if not any(char.isupper() for char in value):
        return False
    return _shannon_entropy(value) >= 3.5


def _shannon_entropy(value: str) -> float:
    counts = {char: value.count(char) for char in set(value)}
    length = len(value)
    return -sum((count / length) * math.log2(count / length) for count in counts.values())

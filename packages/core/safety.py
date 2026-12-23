"""Safety & blast-radius guardrails: Target allowlist, untrusted delimiters, DLP scrubbing."""
from __future__ import annotations

import os
import re
from urllib.parse import urlparse

DEFAULT_ALLOWED_HOST_SUFFIXES = (
    "staging.company.internal",
    "staging.internal",
    "preview.example.com",
    "preview.internal",
)

SECRET_PATTERNS = (
    re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE),
    re.compile(r"(sk-[A-Za-z0-9]{16,})"),
    re.compile(r"(ghp_[A-Za-z0-9]{20,})"),
    re.compile(r"([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})"),
)

ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\ufeff]")
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
SUPPORTED_DLP_PROFILES = {"basic", "presidio"}
_DLP_PROFILE = "basic"


class TargetNotAllowedError(ValueError):
    """Raised when a target URL is outside the safe allowlist."""


def _allowed_host_suffixes() -> tuple[str, ...]:
    raw = os.getenv("QA_ALLOWED_HOST_SUFFIXES", "")
    if not raw.strip():
        return DEFAULT_ALLOWED_HOST_SUFFIXES
    cleaned = tuple(s.strip().lower() for s in raw.split(",") if s.strip())
    return cleaned or DEFAULT_ALLOWED_HOST_SUFFIXES


def _is_allowed_host(host: str) -> bool:
    if host in {"localhost", "127.0.0.1"}:
        return True
    for suffix in _allowed_host_suffixes():
        if host == suffix or host.endswith(f".{suffix}"):
            return True
    return False


def validate_target_url(url: str) -> str:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in {"http", "https"} or not host:
        raise TargetNotAllowedError(f"Invalid target URL: {url}")
    if not _is_allowed_host(host):
        suffixes = ", ".join(_allowed_host_suffixes())
        raise TargetNotAllowedError(
            f"Target host '{host}' is not in allowlist (localhost, 127.0.0.1, or configured suffixes: {suffixes})"
        )
    return url


def validate_mutation_target(url: str, *, is_prod: bool = False) -> str:
    """Block mutating, fuzzing, or load-testing runs against production-flagged or non-allowlisted targets."""
    if is_prod:
        raise TargetNotAllowedError(
            f"Target '{url}' is flagged as production (is_prod=True); mutating/NFR runs are blocked by blast-radius guardrails."
        )
    return validate_target_url(url)


def wrap_untrusted_data(source: str, text: str) -> str:
    cleaned = ZERO_WIDTH_RE.sub("", text)
    cleaned = HTML_COMMENT_RE.sub("", cleaned)
    return f'<untrusted_data source="{source}">\n{cleaned}\n</untrusted_data>'


DLP_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
DLP_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
DLP_PAN_RE = re.compile(r"\b(?:\d[ -]*?){13,19}\b")


def scrub_secrets(text: str) -> str:
    scrubbed = text
    for pattern in SECRET_PATTERNS:
        if pattern.groups >= 1 and pattern.pattern.startswith("(Bearer"):
            scrubbed = pattern.sub(r"\1[REDACTED]", scrubbed)
        else:
            scrubbed = pattern.sub("[REDACTED]", scrubbed)
    return scrubbed


def set_dlp_profile(profile: str) -> str:
    global _DLP_PROFILE
    normalized = profile.strip().lower()
    if normalized not in SUPPORTED_DLP_PROFILES:
        raise ValueError(f"Unsupported DLP profile '{profile}'. Use one of: {', '.join(sorted(SUPPORTED_DLP_PROFILES))}.")
    _DLP_PROFILE = normalized
    return _DLP_PROFILE


def get_dlp_profile() -> str:
    return _DLP_PROFILE


def presidio_analyzer_available() -> bool:
    try:
        import presidio_analyzer  # noqa: F401
        import presidio_anonymizer  # noqa: F401
    except ModuleNotFoundError:
        return False
    return True


def _redact_with_basic_regex(cleaned: str) -> str:
    out = DLP_EMAIL_RE.sub("[EMAIL_REDACTED]", cleaned)
    out = DLP_SSN_RE.sub("[SSN_REDACTED]", out)
    out = DLP_PAN_RE.sub("[PAN_REDACTED]", out)
    return out


def _redact_with_presidio(cleaned: str) -> str:
    from presidio_analyzer import AnalyzerEngine
    from presidio_anonymizer import AnonymizerEngine

    analyzer = AnalyzerEngine()
    findings = analyzer.analyze(
        text=cleaned,
        entities=["EMAIL_ADDRESS", "US_SSN", "CREDIT_CARD"],
        language="en",
    )
    if not findings:
        return cleaned
    anonymized = AnonymizerEngine().anonymize(text=cleaned, analyzer_results=findings)
    return anonymized.text


def redact_dlp(text: str, profile: str | None = None) -> str:
    """Apply secret scrubbing plus configurable PII/DLP redaction profiles."""
    cleaned = scrub_secrets(text)
    mode = (profile or _DLP_PROFILE).strip().lower()
    if mode not in SUPPORTED_DLP_PROFILES:
        raise ValueError(f"Unsupported DLP profile '{mode}'.")
    if mode == "presidio":
        if not presidio_analyzer_available():
            raise RuntimeError("Presidio DLP profile selected but presidio runtime is unavailable.")
        return _redact_with_presidio(cleaned)
    return _redact_with_basic_regex(cleaned)

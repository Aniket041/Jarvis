"""Milestone 10C: Authorization scope, rate limiting, cancellation, and secret redaction."""

from dataclasses import dataclass, field
import re
import time


class OutOfScopeError(PermissionError):
    """Raised when an assessment targets an unauthorized host, path, or method."""


class AssessmentCancelled(RuntimeError):
    """Raised when stop/cancellation is triggered."""


_SECRET_PATTERNS = (
    re.compile(r'(?i)(api[_-]?key|secret|password|passwd|token|bearer)\s*[:=]\s*["\']?([A-Za-z0-9_\-./+=]{6,})["\']?'),
    re.compile(r'\bsk-[A-Za-z0-9]{12,}\b'),
    re.compile(r'\bAKIA[0-9A-Z]{16}\b'),
)


def redact_secrets(text: str) -> str:
    """Mask credentials, tokens, and API keys before storing or reporting evidence."""
    redacted = text
    for pat in _SECRET_PATTERNS:
        if pat.groups >= 2:
            redacted = pat.sub(lambda m: f'{m.group(1)}=[REDACTED]', redacted)
        else:
            redacted = pat.sub('[REDACTED]', redacted)
    return redacted


@dataclass(frozen=True)
class AuthorizationScope:
    allowed_targets: frozenset[str]
    allowed_methods: frozenset[str]
    max_requests_per_second: float = 50.0
    window_start_utc: str = '2026-12-25T00:00:00Z'
    window_end_utc: str = '2026-12-26T00:00:00Z'
    stop_on_critical_impact: bool = True

    def check_target(self, target: str, method: str = 'GET') -> None:
        if target not in self.allowed_targets:
            raise OutOfScopeError(f'Target {target!r} is outside authorized allowlist.')
        if method.upper() not in self.allowed_methods:
            raise OutOfScopeError(f'Method {method!r} is outside authorized methods.')


class RateLimiter:
    def __init__(self, max_rps: float = 50.0) -> None:
        self.min_interval = 1.0 / max(1.0, max_rps)
        self._last = 0.0

    def acquire(self) -> None:
        now = time.monotonic()
        wait = self.min_interval - (now - self._last)
        if wait > 0:
            time.sleep(min(wait, 0.02))
        self._last = time.monotonic()


@dataclass
class CancellationToken:
    cancelled: bool = False

    def cancel(self) -> None:
        self.cancelled = True

    def check(self) -> None:
        if self.cancelled:
            raise AssessmentCancelled('Assessment cancelled by stop condition.')


@dataclass(frozen=True)
class Finding:
    finding_id: str
    domain: str  # web_api | infra_iam | code_supply
    title: str
    severity: str  # critical | high | medium | low
    confirmed: bool
    evidence: str
    business_impact: str
    remediation: str
    cve_or_cwe: str = ''

    def redacted(self) -> 'Finding':
        return Finding(
            finding_id=self.finding_id,
            domain=self.domain,
            title=self.title,
            severity=self.severity,
            confirmed=self.confirmed,
            evidence=redact_secrets(self.evidence),
            business_impact=self.business_impact,
            remediation=self.remediation,
            cve_or_cwe=self.cve_or_cwe,
        )

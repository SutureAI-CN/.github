"""SutureAI-CN ecosystem inspection, contract parity, and safe auto-fix toolkit."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

Severity = Literal["error", "warning"]


@dataclass(frozen=True, slots=True)
class Finding:
    check: str
    severity: Severity
    repo: str
    message: str
    path: str | None = None
    fixable: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class Report:
    checked_repos: list[str] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    applied_fixes: list[str] = field(default_factory=list)

    @property
    def errors(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == "error"]

    @property
    def warnings(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == "warning"]

    def to_dict(self) -> dict[str, Any]:
        return {
            "checkedRepos": list(self.checked_repos),
            "errorCount": len(self.errors),
            "warningCount": len(self.warnings),
            "findings": [f.to_dict() for f in self.findings],
            "appliedFixes": list(self.applied_fixes),
        }


__all__ = ["Finding", "Report", "Severity"]

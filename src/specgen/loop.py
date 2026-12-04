from __future__ import annotations

from dataclasses import dataclass, field

from .generator import Generator
from .spec import Operation
from .validator import Issue, validate


@dataclass
class Result:
    xml: str
    issues: list[Issue]
    history: list[list[Issue]] = field(default_factory=list)  # issues found at each iteration

    @property
    def ok(self) -> bool:
        return not self.issues

    @property
    def iterations(self) -> int:
        return len(self.history)


def run(ops: list[Operation], generator: Generator, max_iters: int = 3) -> Result:
    """generate -> validate -> repair, until clean or max_iters validations."""
    xml = generator.generate(ops)
    history: list[list[Issue]] = []
    issues = validate(xml, ops)
    history.append(issues)
    while issues and len(history) < max_iters:
        xml = generator.repair(xml, issues, ops)
        issues = validate(xml, ops)
        history.append(issues)
    return Result(xml, issues, history)

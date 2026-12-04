from __future__ import annotations

import os
import re

from .spec import Operation
from .validator import RULES, Issue

SYSTEM = (
    "You generate Mule 4 style integration flow XML from API operations. "
    "Return ONLY the XML document. Rules:\n"
    + "\n".join(f"- {k}: {v}" for k, v in RULES.items())
)


def _extract_xml(text: str) -> str:
    m = re.search(r"```(?:xml)?\s*(.*?)```", text, re.S)
    return (m.group(1) if m else text).strip()


class LLMGenerator:
    """Optional OpenAI-compatible generator. The validator's issues are fed
    back into the prompt, so the repair step is LLM-driven.
    Requires `pip install -e '.[llm]'` and OPENAI_API_KEY."""

    def __init__(self, model: str | None = None):
        from openai import OpenAI

        self.client = OpenAI(base_url=os.getenv("OPENAI_BASE_URL") or None)
        self.model = model or os.getenv("SPECGEN_MODEL", "gpt-4o-mini")

    def _ask(self, user: str) -> str:
        r = self.client.chat.completions.create(
            model=self.model,
            temperature=0,
            messages=[{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}],
        )
        return _extract_xml(r.choices[0].message.content or "")

    @staticmethod
    def _ops_text(ops: list[Operation]) -> str:
        return "\n".join(f"- {o.operation_id}: {o.method} {o.path}" for o in ops)

    def generate(self, ops: list[Operation]) -> str:
        return self._ask(f"Operations:\n{self._ops_text(ops)}")

    def repair(self, xml_text: str, issues: list[Issue], ops: list[Operation]) -> str:
        problems = "\n".join(f"- {i}" for i in issues)
        return self._ask(
            f"Operations:\n{self._ops_text(ops)}\n\nCurrent XML:\n{xml_text}\n\n"
            f"Fix these validation issues and return the full corrected XML:\n{problems}"
        )

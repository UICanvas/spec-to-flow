from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass

from .spec import Operation

SECRET_ATTRS = {"password", "clientsecret", "client-secret", "secret", "token", "apikey"}
PLACEHOLDER = re.compile(r"^\$\{[\w.\-]+\}$")

RULES = {
    "R001": "XML must be well-formed",
    "R002": "every spec operation has exactly one flow named <operationId>-flow",
    "R003": "listener path and method match the spec",
    "R004": "every flow has an error-handler",
    "R005": "no hard-coded secrets (use ${property} placeholders)",
    "R006": "backend host comes from a ${property} placeholder",
}


@dataclass(frozen=True)
class Issue:
    rule: str
    message: str
    flow: str | None = None

    def __str__(self) -> str:
        where = f" [{self.flow}]" if self.flow else ""
        return f"{self.rule}{where}: {self.message}"


def ln(tag: str) -> str:
    """Local name of a namespaced tag."""
    return tag.rsplit("}", 1)[-1]


def validate(xml_text: str, ops: list[Operation]) -> list[Issue]:
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as e:
        return [Issue("R001", f"not well-formed: {e}")]

    issues: list[Issue] = []
    flows = [el for el in root if ln(el.tag) == "flow"]
    by_name: dict[str, list[ET.Element]] = {}
    for f in flows:
        by_name.setdefault(f.get("name", ""), []).append(f)

    for op in ops:
        found = by_name.get(op.flow_name, [])
        if len(found) != 1:
            issues.append(Issue("R002", f"expected 1 flow for {op.operation_id}, found {len(found)}", op.flow_name))
            continue
        flow = found[0]
        listener = next((c for c in flow if ln(c.tag) == "listener"), None)
        if listener is None or listener.get("path") != op.path or listener.get("allowedMethods") != op.method:
            issues.append(Issue("R003", f"listener should be {op.method} {op.path}", op.flow_name))
        if not any(ln(c.tag) == "error-handler" for c in flow):
            issues.append(Issue("R004", "missing error-handler", op.flow_name))

    for el in root.iter():
        for attr, value in el.attrib.items():
            if attr.lower() in SECRET_ATTRS and not PLACEHOLDER.match(value):
                issues.append(Issue("R005", f"literal value in '{attr}' on <{ln(el.tag)}>"))
        if ln(el.tag) == "request-connection" and not PLACEHOLDER.match(el.get("host", "")):
            issues.append(Issue("R006", "request-connection host must be a ${property}"))
    return issues

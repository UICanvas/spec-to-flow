from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

HTTP_METHODS = ("get", "post", "put", "patch", "delete")


@dataclass(frozen=True)
class Operation:
    operation_id: str
    method: str  # upper-case
    path: str
    summary: str = ""

    @property
    def flow_name(self) -> str:
        return f"{self.operation_id}-flow"

    @property
    def path_params(self) -> list[str]:
        return re.findall(r"\{(\w+)\}", self.path)


def _fallback_id(method: str, path: str) -> str:
    parts = re.sub(r"[{}]", "", path).strip("/").split("/")
    return method.lower() + "".join(p[:1].upper() + p[1:] for p in parts if p)


def load_spec(path: str | Path) -> dict:
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    if p.suffix in (".yaml", ".yml"):
        import yaml  # optional dependency

        return yaml.safe_load(text)
    return json.loads(text)


def extract_operations(spec: dict) -> list[Operation]:
    ops: list[Operation] = []
    for path, item in spec.get("paths", {}).items():
        for method in HTTP_METHODS:
            if method not in item:
                continue
            o = item[method]
            op_id = re.sub(r"\W", "_", o.get("operationId") or _fallback_id(method, path))
            ops.append(Operation(op_id, method.upper(), path, o.get("summary", "")))
    ids = [o.operation_id for o in ops]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate operationIds in spec")
    return ops

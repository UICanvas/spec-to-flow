from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import Protocol

from .spec import Operation
from .validator import Issue, ln

CORE = "http://www.mulesoft.org/schema/mule/core"
HTTP = "http://www.mulesoft.org/schema/mule/http"
ET.register_namespace("", CORE)
ET.register_namespace("http", HTTP)


def _c(tag: str) -> str:
    return f"{{{CORE}}}{tag}"


def _h(tag: str) -> str:
    return f"{{{HTTP}}}{tag}"


def to_xml(root: ET.Element) -> str:
    ET.indent(root)
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode")


class Generator(Protocol):
    def generate(self, ops: list[Operation]) -> str: ...
    def repair(self, xml_text: str, issues: list[Issue], ops: list[Operation]) -> str: ...


def _error_handler(flow_name: str) -> ET.Element:
    eh = ET.Element(_c("error-handler"))
    on = ET.SubElement(eh, _c("on-error-propagate"), {"type": "ANY", "logException": "true"})
    ET.SubElement(on, _c("logger"), {"level": "ERROR", "message": f"{flow_name} failed: #[error.description]"})
    return eh


def _build_flow(op: Operation) -> ET.Element:
    flow = ET.Element(_c("flow"), {"name": op.flow_name})
    ET.SubElement(flow, _h("listener"), {"config-ref": "HTTP_Listener_config", "path": op.path, "allowedMethods": op.method})
    ET.SubElement(flow, _c("logger"), {"level": "INFO", "message": f"{op.operation_id} received"})
    req = ET.SubElement(flow, _h("request"), {"config-ref": "Backend_config", "method": op.method, "path": op.path})
    if op.path_params:
        up = ET.SubElement(req, _h("uri-params"))
        up.text = "#[{" + ", ".join(f"{p}: attributes.uriParams.{p}" for p in op.path_params) + "}]"
    flow.append(_error_handler(op.flow_name))
    return flow


class TemplateGenerator:
    """Deterministic generator. Also implements `repair` with targeted,
    rule-by-rule fixes: the same interface an LLM-backed generator implements."""

    def generate(self, ops: list[Operation]) -> str:
        root = ET.Element(_c("mule"))
        lc = ET.SubElement(root, _h("listener-config"), {"name": "HTTP_Listener_config"})
        ET.SubElement(lc, _h("listener-connection"), {"host": "0.0.0.0", "port": "${http.port}"})
        rc = ET.SubElement(root, _h("request-config"), {"name": "Backend_config"})
        conn = ET.SubElement(rc, _h("request-connection"), {"host": "${backend.host}", "port": "${backend.port}"})
        auth = ET.SubElement(conn, _h("authentication"))
        ET.SubElement(auth, _h("basic-authentication"), {"username": "${backend.user}", "password": "${backend.password}"})
        for op in ops:
            root.append(_build_flow(op))
        return to_xml(root)

    def repair(self, xml_text: str, issues: list[Issue], ops: list[Operation]) -> str:
        if any(i.rule == "R001" for i in issues):
            return self.generate(ops)  # cannot patch broken XML: regenerate
        root = ET.fromstring(xml_text)
        by_id = {o.flow_name: o for o in ops}
        flows = {el.get("name"): el for el in root if ln(el.tag) == "flow"}

        for i in issues:
            if i.rule == "R002" and i.flow in by_id:
                for dup in [f for f in root if ln(f.tag) == "flow" and f.get("name") == i.flow]:
                    root.remove(dup)
                root.append(_build_flow(by_id[i.flow]))
            elif i.rule == "R003" and i.flow in flows:
                op = by_id[i.flow]
                lst = next((c for c in flows[i.flow] if ln(c.tag) == "listener"), None)
                if lst is not None:
                    lst.set("path", op.path)
                    lst.set("allowedMethods", op.method)
            elif i.rule == "R004" and i.flow in flows:
                flows[i.flow].append(_error_handler(i.flow))
            elif i.rule == "R005":
                for el in root.iter():
                    for attr in list(el.attrib):
                        if attr.lower() in {"password", "clientsecret", "secret", "token", "apikey"}:
                            el.set(attr, "${backend." + attr.lower() + "}")
            elif i.rule == "R006":
                for el in root.iter():
                    if ln(el.tag) == "request-connection":
                        el.set("host", "${backend.host}")
        return to_xml(root)


class FlawedGenerator(TemplateGenerator):
    """Deliberately buggy generator used to demo and test the repair loop.
    Stands in for the mistakes an LLM typically makes."""

    def generate(self, ops: list[Operation]) -> str:
        root = ET.fromstring(super().generate(ops))
        flows = [el for el in root if ln(el.tag) == "flow"]
        for idx, f in enumerate(flows):
            if idx % 2 == 1:  # drop error handlers from every second flow
                for eh in [c for c in f if ln(c.tag) == "error-handler"]:
                    f.remove(eh)
        if len(flows) > 1:
            root.remove(flows[-1])  # forget the last operation entirely
        for el in root.iter():
            if ln(el.tag) == "basic-authentication":
                el.set("password", "s3cret")  # hard-coded credential
            if ln(el.tag) == "request-connection":
                el.set("host", "api.internal.example.com")  # hard-coded host
        return to_xml(root)

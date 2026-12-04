# spec-to-flow

[![CI](https://github.com/YOUR_USERNAME/spec-to-flow/actions/workflows/ci.yml/badge.svg)](https://github.com/YOUR_USERNAME/spec-to-flow/actions)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)

Generate integration flow XML from an OpenAPI spec, **validate it against explicit rules, and automatically repair what's wrong**.

The generator is swappable (deterministic template or an LLM). The part that makes it trustworthy is the validator and the repair loop, because generated integration config should never be accepted on faith.

> The output is **Mule 4-style** XML built from public documentation. It is illustrative and has not been run on a MuleSoft runtime. No employer or client code, specs or configuration are used.

## How it works

```
OpenAPI spec ─► extract operations ─► Generator.generate() ─► XML
                                                              │
                                  ┌───────────────────────────▼───────────┐
                                  │ validate (R001–R006)                  │
                                  └───────┬───────────────────────┬───────┘
                                    issues│                       │clean
                                          ▼                       ▼
                         Generator.repair(xml, issues)         write output
                                          │
                                          └──► validate again (max N iterations)
```

The loop is generator-agnostic. Any object with `generate(ops)` and `repair(xml, issues, ops)` plugs in:

| Generator | Purpose |
|---|---|
| `TemplateGenerator` | Deterministic output; `repair` applies targeted, per-rule fixes |
| `FlawedGenerator` | Deliberately buggy (stands in for typical LLM mistakes) to demo and test the loop |
| `LLMGenerator` | Any OpenAI-compatible model; validator issues are fed back into the prompt |

## Validation rules

| Rule | Check |
|---|---|
| R001 | XML is well-formed |
| R002 | Every spec operation has exactly one flow named `<operationId>-flow` |
| R003 | Listener path and HTTP method match the spec |
| R004 | Every flow has an error handler |
| R005 | No hard-coded secrets; credentials use `${property}` placeholders |
| R006 | Backend host comes from a `${property}` placeholder |

## Quick start

```bash
git clone https://github.com/YOUR_USERNAME/spec-to-flow.git
cd spec-to-flow
pip install -e ".[dev]"

specgen generate examples/petstore.json -o flows.xml     # clean generation
specgen generate examples/petstore.json --demo-flawed    # watch the repair loop work
specgen validate examples/petstore.json flows.xml        # validate any XML against a spec
specgen serve                                             # open http://127.0.0.1:8000
pytest -q
```

`specgen serve` starts a browser interface bound to localhost. Paste an OpenAPI JSON document, generate flows, and optionally demonstrate the repair loop. Stop the server with Ctrl+C.

Optional: `pip install -e ".[yaml]"` for YAML specs; `pip install -e ".[llm]"` then `export OPENAI_API_KEY=...` and use `--llm`.

## Demo: the repair loop

`specgen generate examples/petstore.json --demo-flawed -o flows.xml`

```
4 operations parsed
iteration 1: 4 issue(s)
  - R004 [createPet-flow]: missing error-handler
  - R002 [deletePetsPetId-flow]: expected 1 flow for deletePetsPetId, found 0
  - R006: request-connection host must be a ${property}
  - R005: literal value in 'password' on <basic-authentication>
iteration 2: 0 issue(s)
RESULT: valid
written to flows.xml
```

The flawed generator forgot a flow, dropped an error handler, hard-coded a password and hard-coded the backend host. The validator found all four, and one repair pass fixed them.

## Design decisions

- **Validate, don't trust.** Rules are explicit, named and unit-tested, so every failure is explainable.
- **Targeted repair over regeneration.** Fixing only what failed keeps the correct parts stable. With an LLM this also reduces drift between iterations.
- **Bounded loop.** `--max-iters` caps attempts; if the output is still invalid the CLI exits non-zero rather than shipping broken config.
- **Offline by default.** The deterministic path needs no API key, so tests and CI are fast and reproducible.
- **Secrets never inline.** Credentials and hosts are always property placeholders, enforced by R005/R006.

## Limitations

- Generates simple proxy-style flows (listener → backend request). No DataWeave transformations, request/response schema mapping, or auth schemes beyond basic.
- Validation is structural, not a full schema check against the Mule runtime.
- Only `paths` and operations are read; `components`, parameters and bodies are ignored for now.

## Roadmap

- [ ] **M1:** Map request/response schemas to DataWeave transformations
- [ ] **M2:** Validate against the official Mule XSDs
- [ ] **M3:** Evaluate LLM generation: first-pass validity and iterations-to-converge across models
- [ ] **M4:** Support $ref resolution, query/header parameters and security schemes
- [ ] **M5:** LangGraph version of the loop with a human-approval step
- [ ] **M6:** Second target format (e.g. Apache Camel routes)

## Project structure

```
src/specgen/   spec, generator, validator, loop, llm, cli
examples/      sample OpenAPI spec
tests/         unit tests (rules, repair, convergence, failure path)
.github/       CI: lint, tests, end-to-end demo run
```

## Author

**Saumyasree Banerjee**: Applied AI Engineer / Application Architect, GenAI and AI developer tooling in financial services.

[LinkedIn](https://www.linkedin.com/in/YOUR_PROFILE) · [GitHub](https://github.com/YOUR_USERNAME)

## License

MIT

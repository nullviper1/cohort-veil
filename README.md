# Cohort Veil

A release review service for workforce analytics. A table can omit names yet still disclose sensitive outcomes in small or unusually homogeneous groups. Given grouped counts, Cohort Veil tests a proposed transformation and searches for the lowest-cost broader grouping that passes the configured checks.

This project evaluates the disclosure properties of a single export. It does not calculate differential privacy budgets, guarantee anonymity or establish regulatory compliance. The dataset, organization and thresholds are synthetic. [NIST SP 800-188](https://csrc.nist.gov/pubs/sp/800/188/final) covers broader de-identification governance. [Cisco's privacy benchmark](https://www.cisco.com/c/dam/en_us/about/doing_business/trust-center/docs/cisco-privacy-benchmark-study-2026.pdf) and [YC's interest in on-premises AI](https://www.ycombinator.com/rfs) motivated the local workflow.

**Run the demonstration** with `python -m scripts.demo` after installing the development requirements. Two signed identities submit a six-person synthetic histogram and request an exact-age export. Each age group contains only three people. The first decision denies and proposes decade bands. The second request passes with one six-person group. No data leaves the process.

## Architecture

```mermaid
flowchart LR
  A[Trusted client] -->|Ed25519 signed JSON| G[FastAPI]
  O[Operator] -->|Role key| G
  G -->|Consume nonce and resolve grant| S[(SQLite WAL)]
  G --> P[Deterministic policy]
  P --> D[Decision and reasons]
  D -->|Audit| S
  D --> A
  B[Offline fixtures] --> P
  B --> R[JSON and SARIF]
```

```mermaid
stateDiagram-v2
    [*] --> Registered
    Registered --> Session: fresh signed request
    Session --> Grant: scope subset
    Grant --> Decision: fresh signed request
    Grant --> Expired: TTL reached
    Grant --> Revoked: session or agent revoked
    Decision --> Grant: grant still live
    Expired --> [*]
    Revoked --> [*]
```

## Quickstart

Use Python 3.12 in a fresh virtual environment. Run from the repository root.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest -q
python scripts/evaluate.py
export SENTINEL_BOOTSTRAP_ADMIN_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
uvicorn app.main:build_default_app --factory --no-access-log
```

PowerShell users can activate with `.venv\Scripts\Activate.ps1` and set the key with
`$env:SENTINEL_BOOTSTRAP_ADMIN_KEY = python -c "import secrets; print(secrets.token_urlsafe(32))"`.
Alternatively run `docker compose up --build` after setting the key. Keep it stable in a secret manager across restarts. Changing it replaces the bootstrap credential. Use a separate database and signing keys per deployment.

Check `GET /healthz` and browse [local API docs](http://127.0.0.1:8000/docs). See [the integration tests](tests/test_gateway.py) for a runnable signed client and [the SQLite DDL](app/store.py) for storage contracts.

## Integration

1. An admin sends a bearer key to `POST /admin/agents` with agent_id, public_key (base64 raw Ed25519) and allowed_scopes. Use `POST /admin/principals` to mint a read-only auditor key.
2. For each signed POST, get a new nonce from `POST /v1/nonces` with agent_id. Set X-Agent-Id, X-Nonce and X-Signature (base64). Sign the exact serialized bytes using [canonical_message](app/crypto.py). This binds the service context, verb, path, agent, nonce, body hash and optional bearer hash.
3. POST an empty JSON object to `/v1/sessions`, then session_id and scopes to `/v1/capabilities`. Both calls require signatures. Use the returned token as bearer on each decision. Default nonce lifetime is 60 seconds. Grants last 30 seconds.
4. Use observe:workforce to POST session_id and snapshot to `/v1/observations`. A separate reviewer with assess:workforce posts session_id and plan containing snapshot_id, export_sha256 and levels to `/v1/assessments`. Require HTTP 200 and explicit allow. Denials return 403 and can include a revised recommendation. Responses include JSON and SARIF. The approval digest identifies the plan and grants no independent access. The service never exports records.
5. POST `/admin/agents/{agent_id}/revoke` or `/admin/sessions/{session_id}/revoke` to invalidate grants. Inspect `GET /admin/audit` and `GET /admin/audit/verify` with an auditor or admin key.

## Policy

### How the search works

The observer signs grouped counts for age, site, role and employment outcome. One count represents distinct subjects with exactly those values. The reviewer submits the source export digest and proposed generalization levels. The engine merges weighted counts without materializing individual rows.

| Field | Level 0 | Level 1 | Level 2 | Costs |
| --- | --- | --- | --- | --- |
| Age | Exact years | Decade starting at a multiple of ten | Omit | 0, 1, 4 |
| Site | City | Country | Omit | 0, 2, 5 |
| Role | Job title | Job family | Omit | 0, 3, 7 |

The search never makes a field more precise. It considers at most 27 combinations in ascending total cost, resolving ties by age, site and role levels in that order. The weights encode an example preference for retaining job information. A recommendation is advisory. The original decision remains denied until the revised levels are submitted and pass. A null recommendation on denial means evidence is invalid or no available transformation passes.

| Rule | Weight | Failure |
| --- | ---: | --- |
| R1 | 30 | Stale or mismatched evidence, inconsistent count, missing confirmation of unique subjects or direct identifier removal |
| R2 | 20 | Any cohort contains fewer than five people |
| R3 | 20 | Any cohort contains fewer than two distinct outcomes |
| R4 | 15 | A single outcome exceeds 80% in any cohort |
| R5 | 15 | Total variation distance from the population outcome distribution exceeds 0.20 in any cohort |

Zero passes. Each applicable rule contributes once. R1 stops the search. For R5, compute half the sum of the absolute differences between cohort and population outcome probabilities. Integer cross-products avoid rounding at the threshold. A globally homogeneous population can fail even if all three grouping fields are omitted.

[The reference test](tests/test_lattice.py) compares the weighted algorithm against individually expanded synthetic observations using rational arithmetic for 11 datasets at all 27 levels, or 297 comparisons. The separate benchmark includes a two-million-subject example represented by four histogram cells. Regenerate the fixture file with `python -m scripts.sample`.

### Operational contract

Use one isolated deployment per release review workspace. An observer submits a complete snapshot with revision 1, UTC epoch seconds, source SHA-256, distinct subject count, attestations and up to 4,096 positive cells. The database keeps the newest observation. Equal or older timestamps are rejected. Evidence expires after 300 seconds. See [models](engine/models.py), [taxonomy](engine/lattice.py) and [the signed client example](scripts/demo.py).

## Threat model and deployment limits

| Risk | Control | Residual responsibility |
| --- | --- | --- |
| Replay or modification | Signature verification before atomic nonce consumption | Terminate TLS and protect client signing keys |
| Grant misuse | Live database checks on decisions | Isolate admin endpoints and limit nonce requests at ingress |
| Audit edits | SHA-256 chain over event details | Anchor the head externally to detect truncation or complete rewrites |
| Repeated or omitted people | Check total counts and require an independent attestation | Deduplicate and reconcile at the source |
| Sensitive small cells | Exclude cell values from decision summaries and audit records | Restrict access to SQLite and protect the observation feed |
| Export differs from the plan | Bind source digest, evidence and requested levels | Trusted exporter must verify the input digest and apply the exact transformation |
| Additional fields or linked releases | Evaluate only the specified dimensions in one table | Review auxiliary data, repeated releases and any remaining identifiers separately |

Run a single instance on local persistent storage. Restrict file access, cap request size, protect docs, enforce rate limits, plan retention and exercise restore before deployment. A lost SQLite volume loses grants and audit continuity. This build has local functional tests only. Load, disaster recovery, container runtime and independent security review remain release gates.

## Measured regression benchmark

Windows, CPython 3.12.16. 30 tests passed. Positive means block. The runner scores 20 distinct synthetic cases once and times 100 passes over the already parsed inputs after warmup. Nearest-rank p95 is in microseconds and excludes signing, database, HTTP, parsing and report I/O. Repeated timings add no labels. These results establish regression behavior on a small curated corpus only.

```json
{
  "cases": 20,
  "tp": 12,
  "fp": 0,
  "tn": 8,
  "fn": 0,
  "precision": 1.0,
  "recall": 1.0,
  "f1": 1.0,
  "samples": 2000,
  "p95_us": 298.1
}
```

The runner writes metrics.json, decisions.json and benchmark.sarif under reports/. A fixture mismatch returns a nonzero exit code. Expected fixture blocks are successful regressions. CI also runs Ruff, Bandit, pytest and a container build on pushes and pull requests.

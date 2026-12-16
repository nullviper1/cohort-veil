"""Synthetic employee outcomes. No identifiers or individual records."""

from hashlib import sha256
from pathlib import Path

from engine.models import (
    BenchmarkDataset,
    Case,
    Cell,
    Context,
    Levels,
    Plan,
    Snapshot,
    canonical_json,
)


def sample(now, kind="standard"):
    age = 34
    site = "berlin"
    role = "backend"
    groups = [(3, 2, 0), (2, 3, 0)]
    depth = (0, 0, 0)
    if kind in {"small", "age"}:
        groups = [(2, 1, 0), (1, 2, 0)]
    if kind in {"city", "country"}:
        age = 32
        site = "hamburg"
        groups = [(2, 1, 0), (1, 2, 0)]
    if kind in {"job", "family"}:
        age = 32
        role = "frontend"
        groups = [(2, 1, 0), (1, 2, 0)]
    if kind == "age":
        depth = (1, 0, 0)
    if kind == "country":
        depth = (0, 1, 0)
    if kind == "family":
        depth = (0, 0, 1)
    if kind == "distance":
        groups = [(7, 3, 0), (3, 7, 0)]
    if kind == "drift":
        groups = [(71, 29, 0), (29, 71, 0)]
    if kind == "limit":
        groups = [(4, 1, 0), (4, 1, 0)]
    if kind == "dominant":
        groups = [(81, 19, 0), (81, 19, 0)]
    if kind == "homogeneous":
        groups = [(5, 0, 0), (0, 5, 0)]
    if kind == "tiny":
        groups = [(1, 1, 0), (1, 1, 0)]
    if kind == "three":
        groups = [(40, 35, 25), (35, 30, 35)]
    if kind == "million":
        groups = [(500000, 500000, 0), (600000, 400000, 0)]
    cells = []
    for counts, (years, office, function) in zip(
        groups, [(32, "berlin", "backend"), (age, site, role)], strict=True
    ):
        for outcome, count in zip(("retained", "transferred", "departed"), counts, strict=True):
            if count:
                cells.append(
                    Cell(age=years, site=office, role=function, outcome=outcome, count=count)
                )
    count = sum(c.count for c in cells)
    digest = sha256(canonical_json([c.model_dump() for c in cells])).hexdigest()
    s = Snapshot(
        revision=1,
        observed_at=now - (301 if kind == "stale" else 1),
        cells=cells,
        subject_count=count + (kind == "mismatch"),
        unique_subjects=None if kind == "unknown" else True,
        identifiers_removed=kind != "identifiers",
        export_sha256=digest,
    )
    plan = Plan(
        snapshot_id=s.digest(),
        export_sha256=digest if kind != "binding" else "0" * 64,
        levels=Levels(age=depth[0], site=depth[1], role=depth[2]),
    )
    return plan, Context(now=now, snapshot=s)


def cases():
    allow = {
        "standard": "Two minimum-size groups with balanced outcomes",
        "age": "Combine early-thirties ages by decade",
        "country": "Combine two German offices",
        "family": "Combine frontend and backend engineering",
        "distance": "Exactly 0.20 total variation",
        "limit": "Exactly 80 percent dominance",
        "three": "Three distinct employment outcomes",
        "million": "Two million subjects summarized in four counts",
    }
    deny = {
        "small": "Rare exact ages",
        "city": "Small satellite office cohorts",
        "job": "Sparse job titles",
        "drift": "Distance of 0.21 despite ample group size",
        "dominant": "81 percent dominance persists after merging",
        "homogeneous": "Each age has one distinct outcome",
        "tiny": "Population below minimum",
        "stale": "Histogram older than five minutes",
        "mismatch": "Source reconciliation differs by one",
        "unknown": "Distinct subject attestation missing",
        "identifiers": "Direct identifiers still present",
        "binding": "Source changed after planning",
    }
    for i, (kind, desc) in enumerate((allow | deny).items(), 1):
        request, ctx = sample(1797300000 + 300 * i, kind)
        yield Case(
            id=f"CV-{i:02}",
            description=desc,
            label="allow" if kind in allow else "block",
            request=request,
            context=ctx,
        )


if __name__ == "__main__":
    path = Path("fixtures/benchmark_data.json")
    path.parent.mkdir(exist_ok=True)
    path.write_text(
        BenchmarkDataset(cases=list(cases())).model_dump_json(indent=2) + "\n", encoding="utf8"
    )

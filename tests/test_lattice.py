from collections import Counter, defaultdict
from fractions import Fraction
from itertools import product

import pytest

from engine.lattice import candidates, cost, violations
from engine.models import Levels
from engine.policy import PolicyEngine
from scripts.sample import cases, sample


def reference(cells, levels):
    # Expand small synthetic counts into individual observations for comparison.
    groups = defaultdict(list)
    all_rows = []
    for c in cells:
        age = [c.age, c.age - c.age % 10, "*"][levels.age]
        site = [c.site, "germany" if c.site in ("berlin", "hamburg") else c.site, "*"][levels.site]
        role = [c.role, "eng" if c.role in ("frontend", "backend") else c.role, "*"][levels.role]
        groups[age, site, role].extend([c.outcome] * c.count)
        all_rows.extend([c.outcome] * c.count)
    global_counts = Counter(all_rows)
    hits = set()
    for rows in groups.values():
        local = Counter(rows)
        if len(rows) < 5:
            hits.add("R2")
        if len(local) < 2:
            hits.add("R3")
        if Fraction(max(local.values()), len(rows)) > Fraction(4, 5):
            hits.add("R4")
        distance = (
            sum(
                abs(Fraction(local[t], len(rows)) - Fraction(global_counts[t], len(all_rows)))
                for t in global_counts
            )
            / 2
        )
        if distance > Fraction(1, 5):
            hits.add("R5")
    return hits


def test_independent_oracle():
    checks = 0
    for kind in (
        "standard",
        "small",
        "city",
        "job",
        "three",
        "distance",
        "limit",
        "dominant",
        "homogeneous",
        "drift",
        "tiny",
    ):
        _, ctx = sample(1000, kind)
        for a, s, r in product(range(3), repeat=3):
            levels = Levels(age=a, site=s, role=r)
            assert violations(ctx.snapshot.cells, levels) == reference(ctx.snapshot.cells, levels)
            checks += 1
    assert checks == 297


def test_all_lattice_origins():
    for start in product(range(3), repeat=3):
        levels = Levels(age=start[0], site=start[1], role=start[2])
        ordered = candidates(levels)
        assert ordered[0] == levels
        assert set((item.age, item.site, item.role) for item in ordered) == set(
            product(*(range(i, 3) for i in start))
        )
        assert list(map(cost, ordered)) == sorted(map(cost, ordered))


@pytest.mark.parametrize(
    ("kind", "expected"),
    [("small", (1, 0, 0)), ("city", (0, 1, 0)), ("job", (0, 0, 1)), ("homogeneous", (1, 0, 0))],
)
def test_minimal_changes(kind, expected):
    req, ctx = sample(1000, kind)
    result = PolicyEngine().evaluate(req, ctx)
    assert result.verdict == "deny" and result.approval_digest is None
    assert tuple(result.recommendation.model_dump().values()) == expected
    revised = req.model_copy(update={"levels": result.recommendation})
    assert PolicyEngine().evaluate(revised, ctx).verdict == "allow"


@pytest.mark.parametrize("kind", ["dominant", "tiny"])
def test_impossible(kind):
    result = PolicyEngine().evaluate(*sample(1000, kind))
    assert result.candidates_checked == 27
    assert result.recommendation is None and result.verdict == "deny"


def test_no_costly_search_on_unknowns():
    for c in cases():
        result = PolicyEngine().evaluate(c.request, c.context)
        assert result.risk_score == sum(h.weight for h in result.rule_hits)
        if any(h.rule_id == "R1" for h in result.rule_hits):
            assert result.candidates_checked == 0 and result.recommendation is None

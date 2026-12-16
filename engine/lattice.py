"""Full-domain generalization. All computations use weighted aggregate counts."""

from collections import Counter, defaultdict
from itertools import product

from engine.models import Cell, Levels

COUNTRY = {
    "berlin": "de",
    "hamburg": "de",
    "lyon": "fr",
    "paris": "fr",
    "chennai": "in",
    "pune": "in",
}
FAMILY = {
    "backend": "engineering",
    "frontend": "engineering",
    "sales": "customer",
    "support": "customer",
    "analyst": "operations",
    "finance": "operations",
}


def group_key(c: Cell, levels: Levels):
    return (
        (c.age, c.age // 10 * 10, None)[levels.age],
        (c.site, COUNTRY[c.site], None)[levels.site],
        (c.role, FAMILY[c.role], None)[levels.role],
    )


def cost(levels: Levels) -> int:
    return (0, 1, 4)[levels.age] + (0, 2, 5)[levels.site] + (0, 3, 7)[levels.role]


def candidates(start: Levels):
    triples = product(range(start.age, 3), range(start.site, 3), range(start.role, 3))
    plans = [Levels(age=a, site=s, role=r) for a, s, r in triples]
    return sorted(plans, key=lambda p: (cost(p), p.age, p.site, p.role))


def violations(cells: list[Cell], levels: Levels) -> set[str]:
    groups = defaultdict(Counter)
    population = Counter()
    for c in cells:
        groups[group_key(c, levels)][c.outcome] += c.count
        population[c.outcome] += c.count
    total = population.total()
    errors = set()
    for group in groups.values():
        n = group.total()
        if n < 5:
            errors.add("R2")
        if len(group) < 2:
            errors.add("R3")
        if 5 * max(group.values()) > 4 * n:
            errors.add("R4")
        # TV = sum(abs(local / n - global / total)) / 2. Permit exactly 1/5.
        delta = sum(abs(group[k] * total - population[k] * n) for k in population)
        if 5 * delta > 2 * n * total:
            errors.add("R5")
    return errors

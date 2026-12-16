"""A suggested transformation never grants permission for the original export."""

from hashlib import sha256

from engine.lattice import candidates, cost, violations
from engine.models import Context, Decision, Plan, RuleHit, Workspace, canonical_json

RULES = {
    "R1": (
        "Evidence quality",
        30,
        "Unbound or stale export, incomplete attestations or inconsistent counts",
    ),
    "R2": ("Minimum cohort", 20, "At least one group has fewer than five subjects"),
    "R3": ("Outcome diversity", 20, "At least one group has fewer than two distinct outcomes"),
    "R4": ("Dominance", 15, "One outcome exceeds 80 percent within a group"),
    "R5": ("Distribution shift", 15, "Group total variation distance exceeds 0.20"),
}


class PolicyEngine:
    version = "1.0"
    workspace = Workspace()

    def evaluate(self, request: Plan, ctx: Context) -> Decision:
        s = ctx.snapshot
        failed = set()
        checked = 0
        recommendation = None
        if (
            request.snapshot_id != s.digest()
            or s.export_sha256 != request.export_sha256
            or not 0 <= ctx.now - s.observed_at <= 300
            or s.revision != self.workspace.revision
            or s.unique_subjects is not True
            or s.identifiers_removed is not True
            or sum(c.count for c in s.cells) != s.subject_count
        ):
            failed.add("R1")
        else:
            for levels in candidates(request.levels):
                checked += 1
                issues = violations(s.cells, levels)
                if checked == 1:
                    failed = issues
                if not issues:
                    if checked > 1:
                        recommendation = levels
                    break
        hits = [
            RuleHit(rule_id=r, title=t, weight=w, reason=why)
            for r, (t, w, why) in RULES.items()
            if r in failed
        ]
        return Decision(
            verdict="deny" if hits else "allow",
            policy_version=self.version,
            rule_hits=hits,
            risk_score=sum(h.weight for h in hits),
            candidates_checked=checked,
            recommendation=recommendation,
            requested_cost=cost(request.levels),
            recommended_cost=cost(recommendation) if recommendation else None,
            approval_digest=None
            if hits
            else sha256(canonical_json(request.model_dump())).hexdigest(),
        )

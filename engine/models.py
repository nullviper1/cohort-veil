import json
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

NonceStatus = Literal["fresh", "expired", "unknown", "replayed", "unchecked"]
TokenStatus = Literal["valid", "invalid", "expired", "revoked"]


def canonical_json(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class Workspace(Strict):
    name: str = "workforce"
    revision: int = 1


class Cell(Strict):
    age: int = Field(ge=18, le=100)
    site: Literal["berlin", "hamburg", "lyon", "paris", "chennai", "pune"]
    role: Literal["backend", "frontend", "support", "sales", "analyst", "finance"]
    outcome: Literal["retained", "transferred", "departed"]
    count: int = Field(ge=1, le=10**9)


class Snapshot(Strict):
    revision: int = Field(ge=1)
    observed_at: int = Field(ge=0, le=2**63 - 1)
    export_sha256: Digest
    subject_count: int | None = Field(None, ge=1, le=10**13)
    unique_subjects: bool | None = None
    identifiers_removed: bool | None = None
    cells: list[Cell] = Field(min_length=1, max_length=4096)

    def digest(self) -> str:
        import hashlib

        return hashlib.sha256(canonical_json(self.model_dump())).hexdigest()


Depth = Annotated[int, Field(ge=0, le=2)]


class Levels(Strict):
    age: Depth
    site: Depth
    role: Depth


class Plan(Strict):
    snapshot_id: Digest
    export_sha256: Digest
    levels: Levels


class Context(Strict):
    now: int = Field(ge=0)
    snapshot: Snapshot


class RuleHit(Strict):
    rule_id: str
    title: str
    weight: int
    reason: str


class Decision(Strict):
    verdict: Literal["allow", "deny"]
    risk_score: int = Field(ge=0, le=100)
    rule_hits: list[RuleHit]
    policy_version: str
    recommendation: Levels | None
    candidates_checked: int
    requested_cost: int
    recommended_cost: int | None
    approval_digest: Digest | None


class Case(Strict):
    id: str
    description: str
    request: Plan
    context: Context
    label: Literal["allow", "block"]


class BenchmarkDataset(Strict):
    cases: list[Case] = Field(min_length=20, max_length=20)

"""Stage gates and the approval ledger.

A game is built in a fixed order: world -> structure -> cast -> gameplay -> marketing -> final.
Each stage has a *gate*: a pure function that says whether the stage's output is complete,
and lists every reason when it is not. A human then records a decision on a memo for that
stage. A later memo cannot be decided while an earlier one is unresolved, and a rejection
or a revision request must carry a note, so the history explains itself.

Nothing here calls a model or a database: the gates are plain checks, which is why
they can be tested exhaustively.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

STAGES = ["world", "structure", "cast", "gameplay", "marketing", "final"]
RESOLVED = {"approved", "acknowledged"}
DECISIONS = RESOLVED | {"needs_revision", "rejected"}
NOTE_REQUIRED = {"needs_revision", "rejected"}


@dataclass
class GateResult:
    stage: str
    reasons: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.reasons


def _names(characters: list[dict]) -> set[str]:
    return {c.get("character_name") or c.get("name") or "" for c in characters}


def check_world(data: dict, params: dict | None = None) -> GateResult:
    r = GateResult("world")
    story = data.get("story") or {}
    for key in ("setting", "murder_motive", "end_mechanic", "tone"):
        if not str(story.get(key, "")).strip():
            r.reasons.append(f"story.{key} is empty")
    return r


def check_structure(data: dict, params: dict | None = None) -> GateResult:
    r = GateResult("structure")
    for key, minimum in (("acts", 3), ("arcs", 5), ("timeline", 9)):
        n = len(data.get(key) or [])
        if n < minimum:
            r.reasons.append(f"{key}: {n} found, at least {minimum} needed")
    return r


def check_cast(data: dict, params: dict | None = None) -> GateResult:
    r = GateResult("cast")
    params = params or {}
    chars = data.get("characters") or []
    target = params.get("characters")
    if target is not None and len(chars) != target:
        r.reasons.append(f"cast has {len(chars)} characters, target is {target}")
    names = [c.get("character_name") or c.get("name") or "" for c in chars]
    if len(set(names)) != len(names):
        r.reasons.append("character names are not unique")
    split = params.get("gender_split")
    if split:
        for gender, wanted in split.items():
            got = sum(1 for c in chars if c.get("gender") == gender)
            if got != wanted:
                r.reasons.append(f"{gender}: {got} characters, target is {wanted}")
    murderer = (data.get("story") or {}).get("murderer_name")
    if not murderer or murderer not in set(names):
        r.reasons.append("the murderer is not part of the cast")
    return r


def check_gameplay(data: dict, params: dict | None = None) -> GateResult:
    r = GateResult("gameplay")
    params = params or {}
    chars = data.get("characters") or []
    names = _names(chars)
    clues = data.get("clues") or []
    minimum = params.get("min_clues", 1)
    if len(clues) < minimum:
        r.reasons.append(f"clues: {len(clues)} found, at least {minimum} needed")
    for c in clues:
        holder = c.get("known_by")
        if holder and holder not in names:
            r.reasons.append(f"clue {c.get('id', '?')} is known by '{holder}', who is not in the cast")
    for rel_owner, rels in (data.get("relationships") or {}).items():
        if rel_owner not in names:
            r.reasons.append(f"relationships: '{rel_owner}' is not in the cast")
        for rel in rels or []:
            if rel.get("character_name") not in names:
                r.reasons.append(f"relationships: '{rel.get('character_name')}' is not in the cast")
    for c in chars:
        if not (c.get("actionable_objectives") or []):
            r.reasons.append(f"{c.get('character_name') or c.get('name')} has no objectives")
    return r


def check_marketing(data: dict, params: dict | None = None) -> GateResult:
    r = GateResult("marketing")
    posts = data.get("posts") or []
    assets = {a.get("id") for a in data.get("assets") or []}
    if not posts:
        r.reasons.append("no campaign posts")
    for p in posts:
        pid = p.get("id", "?")
        if not str(p.get("text", "")).strip():
            r.reasons.append(f"post {pid} has no text")
        linked = p.get("asset_ids") or []
        if not linked:
            r.reasons.append(f"post {pid} has no linked asset")
        for a in linked:
            if a not in assets:
                r.reasons.append(f"post {pid} links unknown asset {a}")
    return r


GATES = {
    "world": check_world,
    "structure": check_structure,
    "cast": check_cast,
    "gameplay": check_gameplay,
    "marketing": check_marketing,
}


def run_gate(stage: str, data: dict, params: dict | None = None) -> GateResult:
    if stage not in GATES:
        raise ValueError(f"'{stage}' has no generation gate (the final stage is a decision, not a generation)")
    return GATES[stage](data, params)


class ApprovalError(Exception):
    pass


class MemoLedger:
    """Ordered decisions, one memo per stage. Keeps the full history."""

    def __init__(self) -> None:
        self.history: list[dict[str, Any]] = []

    def latest(self, stage: str) -> dict | None:
        for entry in reversed(self.history):
            if entry["stage"] == stage:
                return entry
        return None

    def is_resolved(self, stage: str) -> bool:
        e = self.latest(stage)
        return bool(e and e["decision"] in RESOLVED)

    def decide(self, stage: str, decision: str, by: str, note: str = "", gate: GateResult | None = None) -> dict:
        if stage not in STAGES:
            raise ApprovalError(f"unknown stage '{stage}'")
        if decision not in DECISIONS:
            raise ApprovalError(f"decision must be one of {sorted(DECISIONS)}")
        if decision in NOTE_REQUIRED and not note.strip():
            raise ApprovalError(f"'{decision}' needs a note, so the history explains why")
        for earlier in STAGES[: STAGES.index(stage)]:
            if not self.is_resolved(earlier):
                raise ApprovalError(f"cannot decide '{stage}' while '{earlier}' is unresolved")
        if decision in RESOLVED and gate is not None and not gate.passed:
            raise ApprovalError(f"'{stage}' cannot be {decision}: its gate fails ({'; '.join(gate.reasons)})")
        entry = {"stage": stage, "decision": decision, "by": by, "note": note}
        self.history.append(entry)
        return entry

    @property
    def operation_ready(self) -> bool:
        return all(self.is_resolved(s) for s in STAGES)

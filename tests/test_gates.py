import json
from pathlib import Path

import pytest

from artefactum.gates import (STAGES, ApprovalError, MemoLedger, run_gate)

EX = json.loads((Path(__file__).resolve().parent.parent / "examples" / "lighthouse-letters.json").read_text())


def data():
    d = json.loads(json.dumps(EX))
    d["story"].update({"setting": "A lighthouse, regatta night", "end_mechanic": "Vote", "tone": "Gothic"})
    d["timeline"] = d["story"]["timeline"] * 2  # 12 events
    d["acts"] = ["ACT_1", "ACT_2", "ACT_3"]
    d["arcs"] = [f"arc{i}" for i in range(5)]
    d["posts"] = [{"id": "P1", "text": "Storm warning", "asset_ids": ["A1"]}]
    d["assets"] = [{"id": "A1"}]
    return d


def test_every_gate_passes_on_a_complete_game():
    d = data()
    for stage in STAGES[:-1]:
        assert run_gate(stage, d, {"characters": 6, "min_clues": 5}).passed, stage


def test_structure_reports_every_shortfall():
    d = data(); d["acts"] = ["a"]; d["arcs"] = []; d["timeline"] = []
    r = run_gate("structure", d)
    assert len(r.reasons) == 3


def test_cast_target_and_murderer():
    d = data()
    assert not run_gate("cast", d, {"characters": 13}).passed
    d["story"]["murderer_name"] = "Nobody"
    assert any("murderer" in x for x in run_gate("cast", d).reasons)


def test_cast_names_must_be_unique():
    d = data(); d["characters"].append(dict(d["characters"][0]))
    assert any("unique" in x for x in run_gate("cast", d).reasons)


def test_gender_split_is_enforced():
    d = data()
    for i, c in enumerate(d["characters"]):
        c["gender"] = "f" if i < 4 else "m"
    assert run_gate("cast", d, {"gender_split": {"f": 4, "m": 2}}).passed
    assert not run_gate("cast", d, {"gender_split": {"f": 3, "m": 3}}).passed


def test_gameplay_catches_dangling_references():
    d = data(); d["clues"][0]["known_by"] = "Ghost"
    d["relationships"]["Tomas Reid"].append({"character_name": "Nobody", "relationship_type": "ALLY"})
    reasons = run_gate("gameplay", d).reasons
    assert any("Ghost" in x for x in reasons) and any("Nobody" in x for x in reasons)


def test_gameplay_needs_objectives_for_everyone():
    d = data(); d["characters"][2]["actionable_objectives"] = []
    assert any("Noor Hale has no objectives" in x for x in run_gate("gameplay", d).reasons)


def test_marketing_needs_linked_assets():
    d = data(); d["posts"][0]["asset_ids"] = ["missing"]
    assert any("unknown asset" in x for x in run_gate("marketing", d).reasons)


def test_final_has_no_generation_gate():
    with pytest.raises(ValueError):
        run_gate("final", data())


def test_cannot_approve_out_of_order():
    m = MemoLedger()
    with pytest.raises(ApprovalError, match="unresolved"):
        m.decide("structure", "approved", "ana")


def test_revision_needs_a_note():
    m = MemoLedger()
    with pytest.raises(ApprovalError, match="note"):
        m.decide("world", "needs_revision", "ana")
    m.decide("world", "needs_revision", "ana", note="motive is generic")
    assert not m.is_resolved("world")


def test_a_failing_gate_blocks_approval():
    d = data(); d["acts"] = []
    m = MemoLedger()
    m.decide("world", "approved", "ana", gate=run_gate("world", d))
    with pytest.raises(ApprovalError, match="gate fails"):
        m.decide("structure", "approved", "ana", gate=run_gate("structure", d))


def test_unresolved_after_a_revision_blocks_the_next_stage():
    m = MemoLedger()
    m.decide("world", "approved", "ana")
    m.decide("world", "needs_revision", "ana", note="again")
    with pytest.raises(ApprovalError):
        m.decide("structure", "approved", "ana")


def test_full_sequence_makes_the_game_operation_ready():
    m = MemoLedger()
    assert not m.operation_ready
    for s in STAGES:
        m.decide(s, "approved" if s != "final" else "acknowledged", "ana")
    assert m.operation_ready and len(m.history) == 6


def test_unknown_decision_is_refused():
    with pytest.raises(ApprovalError):
        MemoLedger().decide("world", "maybe", "ana")

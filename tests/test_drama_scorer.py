"""The scoring metrics that do not need a language model, plus the Polti metric with a fake judge."""
import json
from pathlib import Path

import pytest

from artefactum.optimization import drama_scorer as ds
from artefactum.optimization.drama_scorer import DramaScorer, WEIGHTS

GAME = json.loads((Path(__file__).resolve().parent.parent / "examples" / "lighthouse-letters.json").read_text())


class FakeJudge:
    """Stands in for the LLM: always says the motive is specific, score 0.9."""
    def __init__(self, reply=None):
        self.calls = 0
        self._reply = reply or {"polti_situation": "Crime pursued by vengeance", "polti_number": 2, "is_generic": False, "specificity_score": 0.9, "reasoning": "specific"}
        self.chat = self
        self.completions = self

    def create(self, **kw):
        self.calls += 1
        msg = type("M", (), {"content": json.dumps(self._reply)})
        return type("R", (), {"choices": [type("C", (), {"message": msg})]})


@pytest.fixture
def scorer():
    return DramaScorer(client=FakeJudge())


def test_weights_sum_to_one():
    assert sum(WEIGHTS.values()) == pytest.approx(1.0)


def test_all_six_metrics_are_reported_in_range(scorer):
    r = scorer.score(GAME)
    assert set(r["metrics"]) == set(WEIGHTS)
    assert all(0.0 <= v <= 1.0 for v in r["metrics"].values())
    assert 0.0 <= r["overall"] <= 1.0


def test_overall_is_the_weighted_sum(scorer):
    r = scorer.score(GAME)
    expected = sum(r["metrics"][k] * WEIGHTS[k] for k in WEIGHTS)
    assert r["overall"] == pytest.approx(expected, abs=1e-3)


def test_scoring_is_deterministic_without_the_judge():
    a = DramaScorer(client=FakeJudge()).score(GAME)
    b = DramaScorer(client=FakeJudge()).score(GAME)
    assert a == b


def test_no_llm_call_unless_the_polti_metric_runs():
    judge = FakeJudge()
    s = DramaScorer(client=judge)
    s._score_relationship_diversity(GAME)
    s._score_murderer_centrality(GAME)
    s._score_freytag_structure(GAME)
    s._score_information_asymmetry(GAME)
    s._score_ensemble_equity(GAME)
    assert judge.calls == 0
    s._score_polti_motive(GAME)
    assert judge.calls == 1


def test_freytag_rewards_a_rising_story(scorer):
    score, d = scorer._score_freytag_structure(GAME)
    assert score == 1.0
    assert d["act_event_counts"] == {"ACT_1": 2, "ACT_2": 2, "ACT_3": 2}


def test_freytag_penalises_a_flat_story(scorer):
    flat = json.loads(json.dumps(GAME))
    for e in flat["story"]["timeline"]:
        e["participants"] = ["Ines Varga", "Tomas Reid"]
    score, _ = scorer._score_freytag_structure(flat)
    assert score < 1.0


def test_information_asymmetry_is_higher_when_clues_are_concentrated(scorer):
    spread = json.loads(json.dumps(GAME))
    names = [c["character_name"] for c in spread["characters"]]
    for i, c in enumerate(spread["clues"]):
        c["known_by"] = names[i % len(names)]
    even, _ = scorer._score_information_asymmetry(spread)
    uneven, _ = scorer._score_information_asymmetry(GAME)
    assert uneven > even


def test_ensemble_equity_gini_is_reported(scorer):
    score, d = scorer._score_ensemble_equity(GAME)
    assert 0 <= d["gini_coefficient"] <= 1
    assert d["objectives_per_character"]["Ines Varga"] == 3


def test_missing_data_gives_a_neutral_score_not_a_crash(scorer):
    empty = {"story": {}}
    r = scorer.score(empty)
    assert r["overall"] >= 0
    assert "murderer_centrality" in r["metrics"]


def test_generic_motive_is_capped(scorer):
    s = DramaScorer(client=FakeJudge({"polti_situation": "Vengeance", "polti_number": 1, "is_generic": True, "specificity_score": 0.95, "reasoning": "generic"}))
    score, _ = s._score_polti_motive(GAME)
    assert score <= 0.4


def test_llm_failure_degrades_to_a_neutral_score():
    class Broken:
        chat = completions = None
    b = Broken(); b.chat = b; b.completions = b
    b.create = lambda **kw: (_ for _ in ()).throw(RuntimeError("down"))
    score, d = DramaScorer(client=b)._score_polti_motive(GAME)
    assert score == 0.4 and "LLM error" in d["note"]


def test_gini_helper():
    assert ds._gini([1, 1, 1, 1]) == 0
    assert ds._gini([0, 0, 0, 10]) > 0.7

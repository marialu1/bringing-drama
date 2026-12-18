"""
DramaScorer — Composite dramatic scoring using NetworkX + scipy + LLM-as-judge.

Metrics (all in [0, 1]):
  relationship_diversity  0.25  KL divergence from target distribution (Tarantino)
  murderer_centrality     0.15  Betweenness centrality percentile 30-70 (Aristotle hamartia)
  freytag_structure       0.20  Information density per ACT (Freytag)
  information_asymmetry   0.20  Std-dev of clue knowledge per character (Aristotle anagnorisis)
  ensemble_equity         0.10  Gini coefficient of objectives (Tarantino ensemble)
  polti_motive            0.10  LLM classifies motive into Polti's 36 situations

Overall weighted score >= 0.72 is considered acceptable; >= 0.85 is Tarantino-level.
"""

import json
import math
import os
from pathlib import Path
from typing import Any

import networkx as nx
from scipy.stats import entropy



# --------------------------------------------------------------------------- #
# Constants
# --------------------------------------------------------------------------- #

WEIGHTS = {
    "relationship_diversity": 0.25,
    "murderer_centrality": 0.15,
    "freytag_structure": 0.20,
    "information_asymmetry": 0.20,
    "ensemble_equity": 0.10,
    "polti_motive": 0.10,
}

# Target relationship-type distribution
TARGET_DIST = {
    "ally": 0.35,
    "adversarial": 0.25,
    "suspicious": 0.25,
    "other": 0.15,
}

# Mapping raw relationship_type → category
REL_CATEGORY = {
    "ALLY": "ally",
    "FRIEND": "ally",
    "PARTNER": "ally",
    "MENTOR": "ally",
    "PROTEGE": "ally",
    "LOVER": "ally",
    "FAMILY": "ally",
    "COLLEAGUE": "ally",
    "CONFIDANT": "ally",
    "ENEMY": "adversarial",
    "ADVERSARY": "adversarial",
    "ANTAGONIST": "adversarial",
    "FOE": "adversarial",
    "NEMESIS": "adversarial",
    "RIVAL": "suspicious",
    "SUSPICIOUS": "suspicious",
    "DISTRUSTFUL": "suspicious",
    "SUSPECT": "suspicious",
    "BLACKMAILER": "suspicious",
    "VICTIM": "suspicious",
    "OPPORTUNIST": "suspicious",
}

# Polti motives considered "generic" (penalised)
POLTI_GENERIC = {
    "Vengeance",
    "Jealousy",
    "Rivalry",
    "Greed",
    "Betrayal",
}

DEFAULT_MODEL = "openai/gpt-oss-120b"


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #

def _categorise_rel(rel_type: str) -> str:
    t = rel_type.upper().strip()
    return REL_CATEGORY.get(t, "other")


def _extract_relationships(game: dict) -> list[dict]:
    """
    Extract all (char_a, char_b, category) relationship triples from
    either V1 (game_data.relationships as list) or standalone relationships.json
    dict format.
    """
    rels = game.get("relationships")
    if not rels:
        return []

    triples = []

    if isinstance(rels, list):
        # V1 format: [{character: "X", relationships: [{character_name: "Y", relationship_type: "Z"}]}]
        for entry in rels:
            char_a = entry.get("character", "")
            for r in entry.get("relationships", []):
                char_b = r.get("character_name", "")
                rel_type = r.get("relationship_type", "other")
                triples.append({
                    "a": char_a,
                    "b": char_b,
                    "type": rel_type,
                    "category": _categorise_rel(rel_type),
                })
    elif isinstance(rels, dict):
        # Standalone relationships.json format: {char_a: [{character_name: ..., relationship_type: ...}]}
        for char_a, rel_list in rels.items():
            for r in (rel_list or []):
                char_b = r.get("character_name", "")
                rel_type = r.get("relationship_type", "other")
                triples.append({
                    "a": char_a,
                    "b": char_b,
                    "type": rel_type,
                    "category": _categorise_rel(rel_type),
                })

    return triples


def _extract_characters(game: dict) -> list[dict]:
    chars = game.get("characters", [])
    if not chars and "characters" in game.get("story", {}):
        chars = game["story"]["characters"]
    # V2 format: character_names is a list of strings in story
    if not chars:
        names = game.get("story", {}).get("character_names", [])
        if names:
            chars = [{"character_name": n, "name": n} for n in names]
    # V2: inject objectives from objectives_v2 if available
    objectives_v2 = game.get("objectives_v2")
    if objectives_v2 and isinstance(objectives_v2, dict):
        for char in chars:
            name = char.get("character_name", char.get("name", ""))
            if name in objectives_v2 and not char.get("actionable_objectives"):
                char["actionable_objectives"] = objectives_v2[name]
    return chars or []


def _extract_story(game: dict) -> dict:
    s = game.get("story", {})
    if isinstance(s, str):
        return {}
    return s or {}


def _extract_timeline(game: dict) -> list[dict]:
    s = _extract_story(game)
    tl = s.get("timeline", [])
    # V2 timeline file
    if not tl:
        tl = game.get("timeline", [])
    # V2 timeline has {"timeline": [...], "victim_metadata": {...}}
    if isinstance(tl, dict):
        tl = tl.get("timeline", [])
    return tl or []


def _extract_clues(game: dict) -> list[dict]:
    cs = game.get("clue_system") or game.get("clues")
    if isinstance(cs, dict):
        clues = (
            cs.get("physical_clues", [])
            + cs.get("testimony_clues", [])
            + cs.get("red_herrings", [])
        )
        return clues
    if isinstance(cs, list):
        return cs
    return []


def _gini(values: list[float]) -> float:
    """Compute Gini coefficient for a list of non-negative values."""
    if not values or sum(values) == 0:
        return 0.0
    n = len(values)
    s = sorted(values)
    numerator = sum((2 * i - n - 1) * v for i, v in enumerate(s, 1))
    return abs(numerator) / (n * sum(s))


# --------------------------------------------------------------------------- #
# DramaScorer
# --------------------------------------------------------------------------- #

class DramaScorer:
    """
    Scores a game dict on 6 dramatic dimensions and returns a composite score.

    Usage:
        scorer = DramaScorer()
        result = scorer.score(game_dict)
        # result["overall"] in [0, 1]
        # result["metrics"] dict with per-metric scores
        # result["weaknesses"] list of weak metric names
    """

    def __init__(self, api_key: str | None = None, model: str = DEFAULT_MODEL, client: Any = None):
        # The LLM client is only needed for the Polti metric, so it is created lazily.
        # Pass `client` to inject any object with `chat.completions.create` (used by the tests).
        self._api_key = api_key
        self._client = client
        self.model = model.replace("groq/", "") if model.startswith("groq/") else model

    @property
    def client(self) -> Any:
        if self._client is None:
            from groq import Groq
            self._client = Groq(api_key=self._api_key or os.environ.get("GROQ_API_KEY"))
        return self._client

    # ------------------------------------------------------------------ #
    # Public
    # ------------------------------------------------------------------ #

    def score(self, game: dict) -> dict[str, Any]:
        """
        Score all 6 metrics and return composite result.

        Returns:
            {
                "overall": float,
                "metrics": {name: float, ...},
                "details": {name: dict, ...},
                "weaknesses": [name, ...],   # metrics scoring < 0.5
            }
        """
        metrics: dict[str, float] = {}
        details: dict[str, dict] = {}

        m, d = self._score_relationship_diversity(game)
        metrics["relationship_diversity"] = m
        details["relationship_diversity"] = d

        m, d = self._score_murderer_centrality(game)
        metrics["murderer_centrality"] = m
        details["murderer_centrality"] = d

        m, d = self._score_freytag_structure(game)
        metrics["freytag_structure"] = m
        details["freytag_structure"] = d

        m, d = self._score_information_asymmetry(game)
        metrics["information_asymmetry"] = m
        details["information_asymmetry"] = d

        m, d = self._score_ensemble_equity(game)
        metrics["ensemble_equity"] = m
        details["ensemble_equity"] = d

        m, d = self._score_polti_motive(game)
        metrics["polti_motive"] = m
        details["polti_motive"] = d

        overall = sum(metrics[k] * WEIGHTS[k] for k in WEIGHTS)
        weaknesses = [k for k, v in metrics.items() if v < 0.5]

        return {
            "overall": round(overall, 4),
            "metrics": {k: round(v, 4) for k, v in metrics.items()},
            "details": details,
            "weaknesses": weaknesses,
        }

    # ------------------------------------------------------------------ #
    # Metric 1: Relationship diversity (Tarantino)
    # ------------------------------------------------------------------ #

    def _score_relationship_diversity(self, game: dict) -> tuple[float, dict]:
        triples = _extract_relationships(game)
        if not triples:
            return 0.1, {"note": "no relationships found"}

        counts = {"ally": 0, "adversarial": 0, "suspicious": 0, "other": 0}
        for t in triples:
            counts[t["category"]] += 1

        total = sum(counts.values())
        actual = {k: v / total for k, v in counts.items()}

        # Jensen-Shannon divergence: bounded [0, ln2], symmetric, handles zeros
        # Use smoothed distributions to avoid log(0)
        eps = 1e-6
        cats = ["ally", "adversarial", "suspicious", "other"]
        p = [TARGET_DIST[c] + eps for c in cats]
        q = [actual.get(c, 0) + eps for c in cats]
        # Normalise
        p_sum = sum(p)
        q_sum = sum(q)
        p = [x / p_sum for x in p]
        q = [x / q_sum for x in q]
        m = [(pi + qi) / 2 for pi, qi in zip(p, q)]
        js = 0.5 * entropy(p, m) + 0.5 * entropy(q, m)  # JSD in nats, max = ln(2) ≈ 0.693

        # Map JSD → [0,1]: JSD=0 perfect, JSD≥0.5 very bad
        score = max(0.0, 1.0 - js / 0.5)

        # Bonus: penalise if ally fraction > 0.6 (the original bug we're trying to fix)
        ally_pct = actual.get("ally", 0)
        if ally_pct > 0.6:
            score *= 1.0 - (ally_pct - 0.6) / 0.4

        score = max(0.0, min(1.0, score))

        return score, {
            "counts": counts,
            "actual_dist": {k: round(v, 3) for k, v in actual.items()},
            "target_dist": TARGET_DIST,
            "jsd": round(float(js), 4),
            "ally_pct": round(ally_pct, 3),
        }

    # ------------------------------------------------------------------ #
    # Metric 2: Murderer centrality (Aristotle — hamartia)
    # ------------------------------------------------------------------ #

    def _score_murderer_centrality(self, game: dict) -> tuple[float, dict]:
        story = _extract_story(game)
        murderer = story.get("murderer_name", "")
        triples = _extract_relationships(game)

        if not triples or not murderer:
            return 0.5, {"note": "insufficient data for centrality"}

        # Build weighted directed graph (adversarial edges = higher weight)
        G = nx.Graph()
        for t in triples:
            weight = 2.0 if t["category"] in ("adversarial", "suspicious") else 1.0
            if G.has_edge(t["a"], t["b"]):
                G[t["a"]][t["b"]]["weight"] += weight
            else:
                G.add_edge(t["a"], t["b"], weight=weight)

        if murderer not in G:
            return 0.2, {"note": f"murderer '{murderer}' not in relationship graph"}

        if len(G.nodes) < 2:
            return 0.5, {"note": "too few nodes for centrality"}

        # Try betweenness first; fall back to degree if all zeros (complete graph)
        bc = nx.betweenness_centrality(G, weight="weight")
        all_vals = list(bc.values())

        if max(all_vals) == 0.0:
            # Complete graph — use weighted degree centrality instead
            dc = nx.degree_centrality(G)
            bc = dc
            centrality_type = "degree"
        else:
            centrality_type = "betweenness"

        all_vals = list(bc.values())
        murderer_val = bc.get(murderer, 0.0)

        # If all centralities are equal (flat graph), metric is indeterminate → neutral
        if max(all_vals) == min(all_vals):
            return 0.5, {
                "murderer": murderer,
                "centrality_type": centrality_type,
                "note": "flat graph — all nodes have equal centrality, cannot distinguish",
                "centrality_value": round(murderer_val, 4),
            }

        sorted_vals = sorted(bc.values())
        n = len(sorted_vals)

        # Percentile: strict rank (exclude ties with self)
        rank = sum(1 for v in all_vals if v < murderer_val)
        pct = rank / max(n - 1, 1)

        # Target: percentile 30-70 (visible but not obvious)
        if 0.3 <= pct <= 0.7:
            score = 1.0
        elif pct < 0.3:
            score = pct / 0.3
        else:
            score = (1.0 - pct) / 0.3

        score = max(0.0, min(1.0, score))

        return score, {
            "murderer": murderer,
            "centrality_type": centrality_type,
            "centrality_value": round(murderer_val, 4),
            "percentile": round(pct, 3),
            "target_range": "30-70%",
            "all_centralities": {k: round(v, 4) for k, v in bc.items()},
        }

    # ------------------------------------------------------------------ #
    # Metric 3: Freytag structure
    # ------------------------------------------------------------------ #

    def _score_freytag_structure(self, game: dict) -> tuple[float, dict]:
        timeline = _extract_timeline(game)
        if not timeline:
            return 0.3, {"note": "no timeline found"}

        # Group events by ACT
        acts: dict[str, list] = {"ACT_1": [], "ACT_2": [], "ACT_3": []}
        for event in timeline:
            act = event.get("act", event.get("phase", ""))
            if not act:
                # Try to infer from position
                pass
            for key in acts:
                if key in str(act).upper():
                    acts[key].append(event)
                    break
            else:
                # Distribute by thirds if no act label
                pass

        if not any(acts.values()):
            # No act labels — distribute by thirds
            n = len(timeline)
            acts["ACT_1"] = timeline[: n // 3]
            acts["ACT_2"] = timeline[n // 3 : 2 * n // 3]
            acts["ACT_3"] = timeline[2 * n // 3 :]

        def density(events: list) -> float:
            """Proxy: avg participants per event = information density."""
            if not events:
                return 0.0
            return sum(len(e.get("participants", [])) for e in events) / len(events)

        d1 = density(acts["ACT_1"])
        d2 = density(acts["ACT_2"])
        d3 = density(acts["ACT_3"])

        # Freytag: ACT_1 < ACT_2, ACT_3 should peak then drop
        # Ideal: d1 < d2 and d3 >= d2 * 0.7 (climax near ACT_3)
        score = 0.0
        if d1 < d2:
            score += 0.5
        if d2 > 0 and d3 >= d2 * 0.7:
            score += 0.5

        return score, {
            "act_densities": {"ACT_1": round(d1, 2), "ACT_2": round(d2, 2), "ACT_3": round(d3, 2)},
            "act_event_counts": {k: len(v) for k, v in acts.items()},
        }

    # ------------------------------------------------------------------ #
    # Metric 4: Information asymmetry (Aristotle — anagnorisis)
    # ------------------------------------------------------------------ #

    def _score_information_asymmetry(self, game: dict) -> tuple[float, dict]:
        clues = _extract_clues(game)
        characters = _extract_characters(game)
        char_names = [c.get("character_name", c.get("name", "")) for c in characters]

        if not clues or not char_names:
            return 0.5, {"note": "no clue system present — metric indeterminate"}

        # Count how many clues each character "knows"
        # Use assigned_to_player field (V2), or estimate from location matching character name
        knowledge: dict[str, int] = {name: 0 for name in char_names}

        for clue in clues:
            assigned = clue.get("assigned_to_player") or clue.get("known_by")
            if assigned:
                for name in char_names:
                    if name.lower() in str(assigned).lower():
                        knowledge[name] = knowledge.get(name, 0) + 1
            else:
                # Estimate from location text matching character name
                loc = str(clue.get("location", ""))
                for name in char_names:
                    first_name = name.split()[0].lower() if name else ""
                    if first_name and first_name in loc.lower():
                        knowledge[name] = knowledge.get(name, 0) + 1

        values = list(knowledge.values())
        if not any(values):
            # Fall back to tier-based estimate: tier 1 widely known, tier 3 narrow
            for clue in clues:
                tier = clue.get("tier", 2)
                holders = max(1, len(char_names) // max(tier, 1))
                for name in char_names[:holders]:
                    knowledge[name] = knowledge.get(name, 0) + 1
            values = list(knowledge.values())

        mean_k = sum(values) / len(values) if values else 0
        std_k = math.sqrt(sum((v - mean_k) ** 2 for v in values) / len(values)) if values else 0

        # High std_k = high asymmetry = good drama
        # Normalise: target std ~2-4, max useful ~6
        score = min(1.0, std_k / 4.0)

        return score, {
            "knowledge_per_character": {k: v for k, v in knowledge.items()},
            "std_deviation": round(std_k, 3),
            "mean": round(mean_k, 3),
        }

    # ------------------------------------------------------------------ #
    # Metric 5: Ensemble equity (Tarantino)
    # ------------------------------------------------------------------ #

    def _score_ensemble_equity(self, game: dict) -> tuple[float, dict]:
        characters = _extract_characters(game)
        if not characters:
            return 0.3, {"note": "no characters found"}

        # Count objectives per character
        obj_counts = []
        for char in characters:
            objectives = char.get("actionable_objectives") or char.get("goals") or []
            obj_counts.append(len(objectives))

        if not any(obj_counts):
            return 0.4, {"note": "no objectives/goals found, defaulting to neutral"}

        gini = _gini([float(v) for v in obj_counts])
        # Target Gini ~0.35: not perfectly equal but not too concentrated
        # Score is highest when gini is near 0.35
        deviation = abs(gini - 0.35)
        score = max(0.0, 1.0 - deviation / 0.65)

        return score, {
            "objectives_per_character": dict(
                zip(
                    [c.get("character_name", c.get("name", f"char_{i}")) for i, c in enumerate(characters)],
                    obj_counts,
                )
            ),
            "gini_coefficient": round(gini, 4),
            "target_gini": 0.35,
        }

    # ------------------------------------------------------------------ #
    # Metric 6: Polti motive (LLM judge)
    # ------------------------------------------------------------------ #

    def _score_polti_motive(self, game: dict) -> tuple[float, dict]:
        story = _extract_story(game)
        motive = story.get("murder_motive", "")
        crime_desc = story.get("crime_description", "")

        if not motive:
            return 0.2, {"note": "no murder motive found"}

        prompt = f"""You are an expert in dramatic theory. Classify the following murder motive
using Polti's 36 Dramatic Situations. Then evaluate if it is generic or specific.

MURDER MOTIVE: {motive}
CRIME DESCRIPTION (for context): {crime_desc[:400]}

Respond ONLY with valid JSON:
{{
  "polti_situation": "Name of the closest Polti situation (e.g., 'Vengeance taken for kindred upon kindred')",
  "polti_number": 1-36,
  "is_generic": true/false,
  "specificity_score": 0.0-1.0,
  "reasoning": "Brief explanation of why this motive is generic or specific"
}}

A motive is GENERIC if it's simply 'Vengeance', 'Jealousy', 'Greed', 'Rivalry', or 'Betrayal'
with no specific dramatic twist. Specific motives have unique character-driven reasons."""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "You are a dramatic theory expert. Respond only with valid JSON."},
                    {"role": "user", "content": prompt},
                ],
                response_format={"type": "json_object"},
                temperature=0.3,
            )
            result = json.loads(response.choices[0].message.content)
            score = float(result.get("specificity_score", 0.5))
            if result.get("is_generic"):
                score = min(score, 0.4)
            return score, result
        except Exception as e:
            return 0.4, {"note": f"LLM error: {e}", "motive": motive}

    # ------------------------------------------------------------------ #
    # Weakness report
    # ------------------------------------------------------------------ #

    def weakness_report(self, score_result: dict) -> str:
        """Generate a human-readable critique from score results."""
        lines = [f"Drama Score: {score_result['overall']:.2f}/1.00", ""]
        for metric, value in score_result["metrics"].items():
            status = "" if value >= 0.5 else ""
            weight = WEIGHTS[metric]
            lines.append(f"  {status} {metric:<30} {value:.2f}  (weight={weight})")

        if score_result["weaknesses"]:
            lines.append("")
            lines.append("Weaknesses requiring refinement:")
            for w in score_result["weaknesses"]:
                d = score_result["details"].get(w, {})
                lines.append(f"  → {w}: {d}")

        return "\n".join(lines)

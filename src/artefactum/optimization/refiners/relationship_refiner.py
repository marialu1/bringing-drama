"""
RelationshipRefiner — patches weak relationships using Groq JSON generation.

Only modifies relationships scoring < 0.5 individually; does not regenerate the
whole relationship graph.
"""

import json
import os
from typing import Any

from groq import Groq

DEFAULT_MODEL = "openai/gpt-oss-120b"

# Target distribution for relationships
TARGET_DIST = {"ally": 0.35, "adversarial": 0.25, "suspicious": 0.25, "other": 0.15}

REL_CATEGORY = {
    "ALLY": "ally", "FRIEND": "ally", "PARTNER": "ally", "MENTOR": "ally",
    "PROTEGE": "ally", "LOVER": "ally", "FAMILY": "ally", "COLLEAGUE": "ally",
    "CONFIDANT": "ally",
    "ENEMY": "adversarial", "ADVERSARY": "adversarial", "ANTAGONIST": "adversarial",
    "FOE": "adversarial", "NEMESIS": "adversarial",
    "RIVAL": "suspicious", "SUSPICIOUS": "suspicious", "DISTRUSTFUL": "suspicious",
    "SUSPECT": "suspicious", "BLACKMAILER": "suspicious",
}


class RelationshipRefiner:
    """
    Patches the relationship graph to improve dramatic diversity.

    - Identifies which relationship pairs are "too generic" (all ally)
    - Rewrites them to target: 35% ally, 25% adversarial, 25% suspicious, 15% other
    - Preserves all existing relationships that are already diverse
    """

    def __init__(self, api_key: str | None = None, model: str = DEFAULT_MODEL):
        self.client = Groq(api_key=api_key or os.environ.get("GROQ_API_KEY"))
        self.model = model.replace("groq/", "") if model.startswith("groq/") else model

    def refine(self, game: dict, critique: str) -> tuple[dict, list[str]]:
        """
        Patch relationships to improve dramatic diversity.

        Args:
            game: full game dict (mutated in place, original not modified)
            critique: weakness description from DramaScorer

        Returns:
            (updated_game, list_of_changes_applied)
        """
        import copy
        game = copy.deepcopy(game)
        changes = []

        rels = game.get("relationships")
        story = game.get("story", {})
        murderer = story.get("murderer_name", "")
        victim = story.get("victim_name", "")
        theme = game.get("theme", "unknown theme")
        chars = [c.get("character_name", c.get("name", "")) for c in game.get("characters", [])]
        # V2: try character_names from story if chars list is empty
        if not chars:
            chars = story.get("character_names", [])

        if not rels:
            if not chars:
                return game, ["no relationships to refine"]
            bootstrapped = self._bootstrap_relationships(chars, murderer, victim, theme, changes)
            game["relationships"] = bootstrapped
            return game, changes

        if isinstance(rels, list):
            updated = self._refine_list_format(rels, chars, murderer, victim, theme, critique, changes)
            game["relationships"] = updated
        elif isinstance(rels, dict):
            updated = self._refine_dict_format(rels, chars, murderer, victim, theme, critique, changes)
            game["relationships"] = updated

        return game, changes

    # ------------------------------------------------------------------ #
    # Internal
    # ------------------------------------------------------------------ #

    def _count_categories(self, rels_list: list) -> dict[str, int]:
        counts = {"ally": 0, "adversarial": 0, "suspicious": 0, "other": 0}
        for entry in rels_list:
            for r in entry.get("relationships", []):
                cat = REL_CATEGORY.get(r.get("relationship_type", "").upper(), "other")
                counts[cat] += 1
        return counts

    def _count_categories_dict(self, rels_dict: dict) -> dict[str, int]:
        counts = {"ally": 0, "adversarial": 0, "suspicious": 0, "other": 0}
        for rel_list in rels_dict.values():
            for r in (rel_list or []):
                cat = REL_CATEGORY.get(r.get("relationship_type", "").upper(), "other")
                counts[cat] += 1
        return counts

    def _target_changes_needed(self, counts: dict[str, int]) -> dict[str, int]:
        """How many of each category we need to ADD (or convert)."""
        total = sum(counts.values())
        if total == 0:
            return {}
        target = {k: int(total * v) for k, v in TARGET_DIST.items()}
        needed = {k: max(0, target[k] - counts[k]) for k in target}
        return needed

    def _refine_list_format(
        self, rels: list, chars: list, murderer: str, victim: str,
        theme: str, critique: str, changes: list
    ) -> list:
        counts = self._count_categories(rels)
        needed = self._target_changes_needed(counts)

        if not any(needed.values()):
            changes.append("relationship distribution already acceptable")
            return rels

        # Find pairs to convert (preferring ally→adversarial/suspicious)
        pairs_to_convert: list[tuple[int, int]] = []
        for i, entry in enumerate(rels):
            for j, r in enumerate(entry.get("relationships", [])):
                cat = REL_CATEGORY.get(r.get("relationship_type", "").upper(), "other")
                if cat == "ally" and (needed.get("adversarial", 0) > 0 or needed.get("suspicious", 0) > 0):
                    pairs_to_convert.append((i, j))
                if len(pairs_to_convert) >= sum(needed.values()):
                    break
            if len(pairs_to_convert) >= sum(needed.values()):
                break

        if not pairs_to_convert:
            return rels

        # Build context for LLM
        convert_target = "adversarial" if needed.get("adversarial", 0) >= needed.get("suspicious", 0) else "suspicious"
        pairs_text = []
        for i, j in pairs_to_convert[:4]:
            entry = rels[i]
            r = entry["relationships"][j]
            pairs_text.append(
                f"- {entry['character']} ↔ {r['character_name']}: currently {r['relationship_type']}"
            )

        prompt = f"""You are a dramatic writer specialising in murder mystery games.
Theme: {theme}
Murderer: {murderer}, Victim: {victim}
Characters: {', '.join(chars)}

CRITIQUE: {critique}

The following character pairs have generic ALLY relationships that need more dramatic tension.
Convert them to {convert_target.upper()} relationships with proper backstory.

Pairs to convert:
{chr(10).join(pairs_text)}

For each pair, produce a richer, more dramatically tense relationship.
Respond ONLY with valid JSON array:
[
  {{
    "char_a": "Character A name",
    "char_b": "Character B name",
    "relationship_type": "ENEMY|RIVAL|SUSPICIOUS|ADVERSARY|BLACKMAILER",
    "intensity": 7-9,
    "public_facade": "How they appear publicly (1 sentence)",
    "private_truth": "The real tension between them (2-3 sentences with specific conflict)",
    "shared_secret": null or "shared secret if any"
  }}
]"""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "You are a dramatic writer. Respond only with valid JSON array."},
                    {"role": "user", "content": prompt},
                ],
                response_format={"type": "json_object"},
                temperature=0.9,
            )
            content = response.choices[0].message.content
            # Handle both array and {data: [...]} responses
            parsed = json.loads(content)
            if isinstance(parsed, dict):
                new_rels = parsed.get("relationships", parsed.get("data", parsed.get("pairs", [])))
            else:
                new_rels = parsed

            # Apply changes
            applied = 0
            for new_r in new_rels:
                char_a = new_r.get("char_a", "")
                char_b = new_r.get("char_b", "")
                for entry in rels:
                    if entry.get("character") == char_a:
                        for r in entry.get("relationships", []):
                            if r.get("character_name") == char_b:
                                old_type = r.get("relationship_type", "?")
                                r["relationship_type"] = new_r.get("relationship_type", r["relationship_type"])
                                r["intensity"] = new_r.get("intensity", r.get("intensity", 7))
                                r["public_facade"] = new_r.get("public_facade", r.get("public_facade", ""))
                                r["private_truth"] = new_r.get("private_truth", r.get("private_truth", ""))
                                if new_r.get("shared_secret"):
                                    r["shared_secret"] = new_r["shared_secret"]
                                changes.append(f"{char_a}↔{char_b}: {old_type} → {r['relationship_type']}")
                                applied += 1
                                break

            if applied == 0:
                changes.append("LLM returned relationships but names didn't match — no patches applied")

        except Exception as e:
            changes.append(f"relationship_refiner LLM error: {e}")

        return rels

    def _refine_dict_format(
        self, rels: dict, chars: list, murderer: str, victim: str,
        theme: str, critique: str, changes: list
    ) -> dict:
        # Convert to list format, refine, convert back
        list_format = [
            {"character": char_a, "relationships": rel_list}
            for char_a, rel_list in rels.items()
        ]
        refined = self._refine_list_format(list_format, chars, murderer, victim, theme, critique, changes)
        return {entry["character"]: entry["relationships"] for entry in refined}

    def _bootstrap_relationships(
        self, chars: list, murderer: str, victim: str, theme: str, changes: list
    ) -> list:
        """Generate a full relationship graph from scratch when none exists (V2 games)."""
        # Build ~35% ally, 25% adversarial, 25% suspicious, 15% other
        prompt = f"""You are a dramatic writer for a murder mystery game.
Theme: {theme}
Murderer: {murderer}, Victim: {victim}
Characters: {', '.join(chars)}

Generate a rich relationship graph for ALL characters.
Each character should have 2-4 relationships with others.
Target distribution: 35% ally, 25% adversarial, 25% suspicious, 15% other.
The murderer should have adversarial/suspicious relationships with the victim.

Respond ONLY with valid JSON array (list-of-characters format):
[
  {{
    "character": "Character A name",
    "relationships": [
      {{
        "character_name": "Character B name",
        "relationship_type": "ALLY|ENEMY|RIVAL|SUSPICIOUS|FRIEND|ADVERSARY|BLACKMAILER|LOVER|CONFIDANT",
        "intensity": 5-9,
        "public_facade": "How they appear publicly (1 sentence)",
        "private_truth": "The real dynamic between them (1-2 sentences)"
      }}
    ]
  }}
]"""
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "You are a dramatic writer. Respond only with valid JSON array."},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.8,
                max_tokens=3000,
            )
            raw = response.choices[0].message.content.strip()
            # Strip markdown fences if present
            import re as _re
            m = _re.search(r"```(?:json)?\s*(.*?)\s*```", raw, _re.DOTALL)
            if m:
                raw = m.group(1)
            bootstrapped = json.loads(raw)
            changes.append(f"bootstrapped {len(bootstrapped)} character relationships from scratch")
            return bootstrapped
        except Exception as e:
            changes.append(f"bootstrap_relationships error: {e}")
            # Fallback: minimal graph with ally relationships
            result = []
            for i, char in enumerate(chars):
                others = [c for c in chars if c != char][:3]
                result.append({
                    "character": char,
                    "relationships": [
                        {"character_name": o, "relationship_type": "ALLY" if i % 3 != 0 else "RIVAL",
                         "intensity": 5, "public_facade": "acquaintances", "private_truth": "complex history"}
                        for o in others
                    ]
                })
            changes.append("used fallback relationship graph")
            return result

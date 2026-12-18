"""
ClueRefiner — rebalances clue knowledge distribution.

Patches known_by / assigned_to_player flags to increase information asymmetry
without regenerating the clues themselves.
"""

import json
import os
import random

from groq import Groq

DEFAULT_MODEL = "openai/gpt-oss-120b"


class ClueRefiner:
    """
    Rebalances clue knowledge to increase information_asymmetry score.

    Strategy:
    - Tier 1 clues: 60-70% of characters know them (wide)
    - Tier 2 clues: 30-40% of characters know them (medium)
    - Tier 3 clues: 10-20% of characters know them (narrow, creates tension)
    - Murderer-pointing clues: assign to non-murderer characters asymmetrically
    """

    def __init__(self, api_key: str | None = None, model: str = DEFAULT_MODEL):
        self.client = Groq(api_key=api_key or os.environ.get("GROQ_API_KEY"))
        self.model = model.replace("groq/", "") if model.startswith("groq/") else model

    def refine(self, game: dict, critique: str) -> tuple[dict, list[str]]:
        """
        Rebalance clue knowledge distribution.

        Args:
            game: full game dict
            critique: weakness from DramaScorer

        Returns:
            (updated_game, list_of_changes)
        """
        import copy
        game = copy.deepcopy(game)
        changes = []

        clue_system = game.get("clue_system") or game.get("clues")
        story = game.get("story", {})
        murderer = story.get("murderer_name", "")
        raw_chars = game.get("characters", [])
        if not raw_chars:
            # V2 format: get character_names from story
            names = story.get("character_names", [])
            raw_chars = [{"character_name": n} for n in names]
        chars = [c.get("character_name", c.get("name", "")) for c in raw_chars]

        if not clue_system or not chars:
            return game, ["no clue system or characters found"]

        if isinstance(clue_system, dict):
            all_clues = (
                clue_system.get("physical_clues", [])
                + clue_system.get("testimony_clues", [])
                + clue_system.get("red_herrings", [])
            )
            clue_keys = ["physical_clues", "testimony_clues", "red_herrings"]
        elif isinstance(clue_system, list):
            all_clues = clue_system
            clue_keys = None
        else:
            return game, ["unrecognised clue format"]

        if not all_clues:
            return game, ["no clues to rebalance"]

        # Use LLM to produce an asymmetric knowledge assignment
        clues_summary = []
        for c in all_clues[:20]:  # limit context size
            clues_summary.append({
                "id": c.get("id", ""),
                "title": c.get("title", ""),
                "tier": c.get("tier", 2),
                "clue_type": c.get("clue_type", "physical"),
                "points_to": c.get("points_to", "")[:80],
            })

        prompt = f"""You are a game designer creating information asymmetry for a murder mystery.
Characters: {', '.join(chars)}
Murderer (must NOT know their own incriminating clues): {murderer}
Critique: {critique}

Clues to assign (tier 1=easy/wide, tier 3=hard/narrow):
{json.dumps(clues_summary, indent=2)}

Create asymmetric knowledge: different players know different clues.
Rules:
- Tier 1 clues: 60-70% of players know them
- Tier 2 clues: 30-40% of players know them
- Tier 3 clues: only 1-2 players know them
- Murderer should NOT know clues that point directly to them
- Red herring clues: assign broadly (they mislead)

Respond ONLY with valid JSON:
{{
  "assignments": [
    {{
      "clue_id": "physical_001",
      "known_by": ["Character Name 1", "Character Name 2"],
      "can_be_stolen": true/false
    }}
  ],
  "reasoning": "Brief explanation of the asymmetry strategy"
}}"""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "You are a game designer. Respond only with valid JSON."},
                    {"role": "user", "content": prompt},
                ],
                response_format={"type": "json_object"},
                temperature=0.7,
            )
            result = json.loads(response.choices[0].message.content)
            assignments = result.get("assignments", [])

            # Apply assignments to clues
            assignment_map = {a["clue_id"]: a for a in assignments}
            applied = 0

            def apply_to_clue_list(clue_list: list) -> list:
                nonlocal applied
                for clue in clue_list:
                    clue_id = clue.get("id", "")
                    if clue_id in assignment_map:
                        a = assignment_map[clue_id]
                        clue["known_by"] = a.get("known_by", [])
                        clue["can_be_stolen"] = a.get("can_be_stolen", True)
                        applied += 1
                return clue_list

            if isinstance(clue_system, dict):
                for key in clue_keys:
                    if key in clue_system:
                        clue_system[key] = apply_to_clue_list(clue_system[key])
            else:
                clue_system = apply_to_clue_list(clue_system)

            if applied > 0:
                changes.append(f"knowledge assignments updated for {applied} clues")
            else:
                # Fallback: mechanical rebalancing without LLM match
                changes.append("LLM assignments didn't match clue IDs; applying mechanical rebalance")
                clue_system = self._mechanical_rebalance(
                    clue_system if isinstance(clue_system, list) else all_clues,
                    chars, murderer
                )

            if result.get("reasoning"):
                changes.append(f"strategy: {result['reasoning'][:100]}")

        except Exception as e:
            changes.append(f"clue_refiner LLM error: {e} — applying mechanical rebalance")
            target_clues = clue_system if isinstance(clue_system, list) else all_clues
            clue_system = self._mechanical_rebalance(target_clues, chars, murderer)

        # Write back
        if isinstance(game.get("clue_system"), dict) and isinstance(clue_system, dict):
            game["clue_system"] = clue_system
        elif isinstance(game.get("clues"), list) or isinstance(clue_system, list):
            game["clues"] = clue_system if isinstance(clue_system, list) else all_clues

        return game, changes

    def _mechanical_rebalance(self, clues: list, chars: list, murderer: str) -> list:
        """Fallback: assign known_by mechanically by tier."""
        n = len(chars)
        non_murderer_chars = [c for c in chars if c != murderer]

        for clue in clues:
            tier = clue.get("tier", 2)
            clue_type = clue.get("clue_type", "physical")
            points_to = clue.get("points_to", "").lower()

            # Determine share ratio
            if clue_type == "red_herring":
                ratio = 0.6  # red herrings shared widely
            elif tier == 1:
                ratio = 0.65
            elif tier == 2:
                ratio = 0.35
            else:
                ratio = 0.15

            count = max(1, int(n * ratio))

            # Murderer shouldn't know clues pointing to them
            if murderer and ("murderer" in points_to or murderer.lower().split()[0] in points_to):
                pool = non_murderer_chars
            else:
                pool = chars

            selected = random.sample(pool, min(count, len(pool)))
            clue["known_by"] = selected
            clue["can_be_stolen"] = tier >= 2

        return clues

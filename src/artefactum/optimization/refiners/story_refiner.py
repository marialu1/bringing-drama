"""
StoryRefiner — patches story connections and plot structure.

Only patches weak connections between sub-plots; does not regenerate the
full crime description.
"""

import json
import os

from groq import Groq

DEFAULT_MODEL = "openai/gpt-oss-120b"


class StoryRefiner:
    """
    Patches story arcs to strengthen plot interconnections.

    Targets:
    - Weak plot connections between sub-plots
    - Under-developed peripeteia (sudden reversal)
    - Missing or weak anagnorisis moments
    """

    def __init__(self, api_key: str | None = None, model: str = DEFAULT_MODEL):
        self.client = Groq(api_key=api_key or os.environ.get("GROQ_API_KEY"))
        self.model = model.replace("groq/", "") if model.startswith("groq/") else model

    def refine(self, game: dict, critique: str) -> tuple[dict, list[str]]:
        """
        Patch story arc to improve dramatic structure.

        Args:
            game: full game dict
            critique: weakness description

        Returns:
            (updated_game, list_of_changes)
        """
        import copy
        game = copy.deepcopy(game)
        changes = []

        story = game.get("story", {})
        if not story:
            return game, ["no story found"]

        story_arc = story.get("story_arc", {}) or {}
        subplots = story_arc.get("subplots", [])
        murderer = story.get("murderer_name", "")
        motive = story.get("murder_motive", "")
        theme = game.get("theme", "")
        chars = [c.get("character_name", "") for c in game.get("characters", [])]

        # Build patch prompt
        current_arc_summary = json.dumps({
            "subplots": subplots,
            "peripeteia": story_arc.get("peripeteia", ""),
            "plot_twists": story_arc.get("plot_twists", []),
            "resolution": story_arc.get("resolution", ""),
        }, indent=2)

        prompt = f"""You are a master dramatist specialising in murder mysteries.
Theme: {theme}
Characters: {', '.join(chars)}
Murderer: {murderer}, Motive: {motive}

CRITIQUE: {critique}

Current story arc:
{current_arc_summary}

The story needs stronger dramatic connections. Generate PATCHES only — do not rewrite everything.
Focus on:
1. Strengthening subplot connections (how do sub-plots intersect?)
2. Improving peripeteia (sudden reversal of fortune)
3. Adding/improving plot twists that recontextualise earlier events

Respond ONLY with valid JSON:
{{
  "patched_subplots": ["updated subplot descriptions — keep existing ones, improve weak ones"],
  "patched_peripeteia": "Improved sudden reversal description (2-3 sentences)",
  "patched_plot_twists": ["twist 1", "twist 2", "twist 3"],
  "new_anagnorisis_moments": [
    {{"character": "name", "moment": "when they realise X about themselves"}}
  ],
  "patch_summary": "Brief description of what was improved and why"
}}"""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "You are a dramatist. Respond only with valid JSON."},
                    {"role": "user", "content": prompt},
                ],
                response_format={"type": "json_object"},
                temperature=0.8,
            )
            patch = json.loads(response.choices[0].message.content)

            # Apply patches
            if not story.get("story_arc"):
                story["story_arc"] = {}

            if patch.get("patched_subplots"):
                story["story_arc"]["subplots"] = patch["patched_subplots"]
                changes.append(f"subplots patched: {len(patch['patched_subplots'])} plots")

            if patch.get("patched_peripeteia"):
                story["story_arc"]["peripeteia"] = patch["patched_peripeteia"]
                changes.append("peripeteia strengthened")

            if patch.get("patched_plot_twists"):
                story["story_arc"]["plot_twists"] = patch["patched_plot_twists"]
                changes.append(f"plot_twists updated: {len(patch['patched_plot_twists'])} twists")

            # Apply anagnorisis moments back to character fields
            for moment in patch.get("new_anagnorisis_moments", []):
                char_name = moment.get("character", "")
                moment_text = moment.get("moment", "")
                for char in game.get("characters", []):
                    if char.get("character_name") == char_name:
                        char["anagnorisis"] = moment_text
                        changes.append(f"anagnorisis added for {char_name}")
                        break

            if patch.get("patch_summary"):
                changes.append(f"story patch summary: {patch['patch_summary']}")

            game["story"] = story

        except Exception as e:
            changes.append(f"story_refiner LLM error: {e}")

        return game, changes

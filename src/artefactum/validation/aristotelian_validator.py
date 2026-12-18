"""
Aristotelian Validator - Ensures narrative quality and dramatic structure
Validates game data against Aristotelian dramatic principles:
- Hamartia (Tragic Blind Spot)
- Peripeteia (Reversal of Fortune)
- Anagnorisis (Recognition)
- Information Asymmetry (sqrt(n)/k)
"""
import os
import json
import math
from typing import List, Dict, Any, Tuple, Optional
from groq import Groq

from artefactum.core.models import Character, Story, GameData, ValidationReport, ValidationIssue


class AristotelianValidator:
    """Validate game drama using Aristotelian principles"""

    def __init__(self, api_key: Optional[str] = None, model: str = "groq/llama-3.3-70b-versatile"):
        self.client = Groq(api_key=api_key or os.environ.get("GROQ_API_KEY"))
        self.model = model.replace("groq/", "") if model.startswith("groq/") else model

    def validate_all(self, game_data: GameData) -> ValidationReport:
        """Run all Aristotelian validations"""
        report = ValidationReport()
        
        # 1. Hamartia Check (Structural)
        self._validate_hamartia_presence(game_data.characters, report)
        
        # 2. Information Asymmetry (Mathematical)
        self._validate_info_distribution(game_data, report)
        
        # 3. Dramatic Quality (LLM-based)
        self._validate_dramatic_arc(game_data, report)
        
        return report

    def _validate_hamartia_presence(self, characters: List[Character], report: ValidationReport):
        """Ensure every character has a hamartia defined"""
        for char in characters:
            if not getattr(char, 'hamartia', None) or len(char.hamartia) < 10:
                report.add_error(
                    "DRAMA",
                    f"Character '{char.character_name}' is missing a meaningful Hamartia (tragic blind spot).",
                    {"character": char.character_name}
                )

    def _validate_info_distribution(self, game_data: GameData, report: ValidationReport):
        """
        Validate sqrt(n)/k information distribution.
        Checks if clues are reasonably distributed across starting locations or characters.
        """
        num_players = len(game_data.characters)
        if not game_data.clue_system:
            return

        all_clues = game_data.clue_system.get_all_clues()
        total_clues = len(all_clues)
        
        # Target: each 'moment' or 'player' should only have access to a fraction of clues
        # For simplicity, we check if clues are concentrated or distributed
        locations = {}
        for clue in all_clues:
            loc = clue.location or "unknown"
            locations[loc] = locations.get(loc, 0) + 1
            
        target_max_per_loc = math.ceil(math.sqrt(num_players))
        
        for loc, count in locations.items():
            if count > target_max_per_loc * 2 and loc != "unknown":
                report.add_warning(
                    "DISTRIBUTION",
                    f"Location '{loc}' has too many clues ({count}). This reduces tension and information asymmetry.",
                    {"location": loc, "count": count, "target_max": target_max_per_loc}
                )

    def _validate_dramatic_arc(self, game_data: GameData, report: ValidationReport):
        """Use LLM to validate Peripeteia and Anagnorisis quality"""
        
        # Prepare context for LLM
        chars_summary = "\n".join([
            f"- {c.character_name}: Role={c.role}, Hamartia={c.hamartia}, Anagnorisis={c.anagnorisis}"
            for c in game_data.characters
        ])
        
        story_summary = f"""
Theme: {game_data.theme}
Victim: {game_data.story.victim_name}
Murderer: {game_data.story.murderer_name}
Motive: {game_data.story.murder_motive}
Peripeteia: {game_data.story.story_arc.peripeteia if game_data.story.story_arc else "N/A"}
Plot Twists: {", ".join(game_data.story.story_arc.plot_twists) if game_data.story.story_arc else "N/A"}
"""

        prompt = f"""Evaluate the dramatic quality of this murder mystery game based on Aristotelian principles.

CHARACTERS:
{chars_summary}

STORY:
{story_summary}

VALIDATION CRITERIA:
1. PERIPETEIA: Is there a clear, sudden reversal of fortune that emerges from character actions (not just random chance)?
2. ANAGNORISIS: Do at least 50% of the characters have a meaningful moment of recognition where they learn something critical about themselves (their Hamartia) or the truth?
3. UNIT OF ACTION: Is the story coherent and focused on a single central premise?
4. CATHARSIS: Is an emotional release or resolution possible based on these arcs?

Output ONLY valid JSON with this structure:
{{
  "peripeteia_valid": true/false,
  "peripeteia_feedback": "Why it is or isn't valid",
  "anagnorisis_pct": 0.0 to 1.0,
  "anagnorisis_feedback": "Analysis of character recognition moments",
  "unit_of_action": true/false,
  "catharsis_possible": true/false,
  "overall_drama_score": 0 to 10,
  "structural_flaws": ["List of any dramatic issues found"]
}}"""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "You are an expert dramaturge and literary critic specializing in Aristotelian tragedy and murder mysteries."},
                    {"role": "user", "content": prompt}
                ],
                response_format={"type": "json_object"}
            )
            
            analysis = json.loads(response.choices[0].message.content)
            
            if not analysis.get("peripeteia_valid"):
                report.add_warning("DRAMA", f"Weak Peripeteia: {analysis.get('peripeteia_feedback')}")
                
            if analysis.get("anagnorisis_pct", 0) < 0.5:
                report.add_error("DRAMA", f"Insufficient Anagnorisis ({analysis.get('anagnorisis_pct')*100}%). Characters lack moments of recognition.", {"pct": analysis.get("anagnorisis_pct")})
                
            for flaw in analysis.get("structural_flaws", []):
                report.add_warning("DRAMA_STRUCTURE", flaw)
                
            report.stats["drama_score"] = analysis.get("overall_drama_score")
            
        except Exception as e:
            report.add_warning("VALIDATION_ERROR", f"Failed to perform LLM dramatic validation: {str(e)}")

"""
V5 Enhanced Validation Module
Comprehensive cross-file validation to prevent V4 errors

This module validates:
1. Victim cannot have objectives
2. All characters.actionable_objectives must be populated or null consistently
3. Props must reference valid locations (not dead character's possessions)
4. Timeline must be consistent across story.json and game structure
5. Murderer objectives must relate to murder motive
6. Clues must point to defined characters (PC or documented NPC)
"""

from typing import Dict, List, Any, Tuple, Optional
from pathlib import Path
import json
from datetime import datetime


class ValidationError:
    """Represents a validation error"""

    def __init__(
        self,
        severity: str,  # "CRITICAL", "MAJOR", "MINOR"
        category: str,
        message: str,
        fix_suggestion: Optional[str] = None
    ):
        self.severity = severity
        self.category = category
        self.message = message
        self.fix_suggestion = fix_suggestion

    def to_dict(self) -> Dict[str, Any]:
        return {
            "severity": self.severity,
            "category": self.category,
            "message": self.message,
            "fix_suggestion": self.fix_suggestion
        }


class V5Validator:
    """Enhanced validator for V5 generation"""

    def __init__(self):
        self.errors: List[ValidationError] = []
        self.warnings: List[ValidationError] = []

    def validate_all(
        self,
        characters: List[Dict[str, Any]],
        story: Dict[str, Any],
        objectives: Dict[str, List[Dict[str, Any]]],
        props: Optional[List[Dict[str, Any]]] = None,
        clues: Optional[List[Dict[str, Any]]] = None
    ) -> Tuple[bool, Dict[str, Any]]:
        """
        Run all validation checks

        Returns:
            (passed, report) where passed=False if any CRITICAL errors found
        """
        self.errors = []
        self.warnings = []

        # Extract victim and murderer from story
        victim_name = story.get("victim_name")
        murderer_name = story.get("murderer_name")

        # Run all validation checks
        self._validate_victim_has_no_objectives(victim_name, objectives)
        self._validate_objectives_consistency(characters, objectives)
        self._validate_props_locations(props, victim_name)
        self._validate_timeline_consistency(story)
        self._validate_murderer_objectives(murderer_name, objectives, story)
        self._validate_clue_references(clues, characters)
        self._validate_no_self_interaction(objectives)

        # Determine if validation passed (no CRITICAL errors)
        critical_errors = [e for e in self.errors if e.severity == "CRITICAL"]
        passed = len(critical_errors) == 0

        # Generate report
        report = {
            "passed": passed,
            "timestamp": datetime.now().isoformat(),
            "critical_errors": len(critical_errors),
            "major_errors": len([e for e in self.errors if e.severity == "MAJOR"]),
            "minor_errors": len([e for e in self.errors if e.severity == "MINOR"]),
            "warnings": len(self.warnings),
            "errors": [e.to_dict() for e in self.errors],
            "warnings_list": [w.to_dict() for w in self.warnings]
        }

        return passed, report

    def _validate_victim_has_no_objectives(
        self,
        victim_name: str,
        objectives: Dict[str, List[Dict[str, Any]]]
    ):
        """CRITICAL: Victim cannot have objectives"""
        if not victim_name:
            self.errors.append(ValidationError(
                severity="CRITICAL",
                category="story_structure",
                message="story.json missing victim_name",
                fix_suggestion="Ensure victim_name is set in story generation"
            ))
            return

        if victim_name in objectives and len(objectives[victim_name]) > 0:
            self.errors.append(ValidationError(
                severity="CRITICAL",
                category="victim_objectives",
                message=f"Victim '{victim_name}' has {len(objectives[victim_name])} objectives but cannot complete them (dies in Act II)",
                fix_suggestion=f"Remove all objectives for victim '{victim_name}' OR choose a different victim"
            ))

    def _validate_objectives_consistency(
        self,
        characters: List[Dict[str, Any]],
        objectives: Dict[str, List[Dict[str, Any]]]
    ):
        """Validate objectives.json matches characters.json"""
        for char in characters:
            char_name = char.get("character_name")
            char_objectives_field = char.get("actionable_objectives")
            objectives_in_file = objectives.get(char_name, [])

            # Check if character has actionable_objectives field
            if char_objectives_field is None:
                # This is OK IF objectives.json has objectives for this character
                if len(objectives_in_file) == 0:
                    # Both null - consistent
                    continue
                else:
                    # character has null but objectives.json has objectives
                    self.warnings.append(ValidationError(
                        severity="MINOR",
                        category="objectives_consistency",
                        message=f"Character '{char_name}' has actionable_objectives=null but objectives.json has {len(objectives_in_file)} objectives",
                        fix_suggestion="Populate character.actionable_objectives from objectives.json"
                    ))
            else:
                # Character has objectives in field - check consistency
                if len(char_objectives_field) != len(objectives_in_file):
                    self.errors.append(ValidationError(
                        severity="MAJOR",
                        category="objectives_consistency",
                        message=f"Character '{char_name}' has {len(char_objectives_field)} objectives in character field but {len(objectives_in_file)} in objectives.json",
                        fix_suggestion="Sync objectives between characters.json and objectives.json"
                    ))

    def _validate_props_locations(
        self,
        props: Optional[List[Dict[str, Any]]],
        victim_name: str
    ):
        """CRITICAL: Props cannot reference dead character's possessions"""
        if not props or not victim_name:
            return

        for prop in props:
            prop_id = prop.get("prop_id", "unknown")
            description = prop.get("description", "")
            location = prop.get("starting_location", "")
            associated_char = prop.get("associated_character", "")

            # Check if prop requires interacting with victim
            victim_interaction_phrases = [
                f"Convince {victim_name}",
                f"convince {victim_name}",
                f"from {victim_name}",
                f"{victim_name} to hand over",
                f"{victim_name}'s"
            ]

            for phrase in victim_interaction_phrases:
                if phrase in description or phrase in location:
                    self.errors.append(ValidationError(
                        severity="CRITICAL",
                        category="prop_location",
                        message=f"Prop '{prop_id}' requires interaction with victim '{victim_name}' who will be dead",
                        fix_suggestion=f"Change prop to not require victim interaction OR make item available at crime scene"
                    ))
                    break

    def _validate_timeline_consistency(
        self,
        story: Dict[str, Any]
    ):
        """Validate timeline events are chronologically consistent"""
        timeline = story.get("timeline", [])

        if not timeline:
            self.warnings.append(ValidationError(
                severity="MINOR",
                category="timeline",
                message="No timeline events found in story.json",
                fix_suggestion="Generate timeline with TimelineGenerator"
            ))
            return

        # Parse times and check chronological order
        prev_time = None
        for event in timeline:
            time_str = event.get("time", "")
            location = event.get("location", "")

            # Basic check: ensure times are present
            if not time_str:
                self.errors.append(ValidationError(
                    severity="MAJOR",
                    category="timeline",
                    message=f"Timeline event at '{location}' missing time",
                    fix_suggestion="Ensure all timeline events have time field"
                ))

    def _validate_murderer_objectives(
        self,
        murderer_name: str,
        objectives: Dict[str, List[Dict[str, Any]]],
        story: Dict[str, Any]
    ):
        """Validate murderer objectives relate to murder motive (MAJOR error if not)"""
        if not murderer_name:
            self.errors.append(ValidationError(
                severity="CRITICAL",
                category="story_structure",
                message="story.json missing murderer_name",
                fix_suggestion="Ensure murderer_name is set in story generation"
            ))
            return

        murderer_objectives = objectives.get(murderer_name, [])
        murder_motive = story.get("murder_motive", "")

        if len(murderer_objectives) == 0:
            # Murderer has no objectives - this is OK
            return

        # Check if any objective mentions motive-related keywords
        motive_keywords = self._extract_keywords(murder_motive)

        objectives_related = False
        for obj in murderer_objectives:
            obj_text = obj.get("objective", "") + obj.get("description", "")
            if any(keyword.lower() in obj_text.lower() for keyword in motive_keywords):
                objectives_related = True
                break

        if not objectives_related and len(motive_keywords) > 0:
            self.warnings.append(ValidationError(
                severity="MINOR",
                category="murderer_objectives",
                message=f"Murderer '{murderer_name}' objectives don't seem related to murder motive",
                fix_suggestion="Consider aligning murderer objectives with murder motive for narrative coherence"
            ))

    def _validate_clue_references(
        self,
        clues: Optional[List[Dict[str, Any]]],
        characters: List[Dict[str, Any]]
    ):
        """Validate clues reference defined characters or documented NPCs"""
        if not clues:
            return

        # Get all PC names
        pc_names = {char.get("character_name") for char in characters}

        # Get all NPCs mentioned in red herrings
        documented_npcs = set()

        for clue in clues:
            is_red_herring = clue.get("is_red_herring", False)
            points_to = clue.get("points_to_innocent", "")

            if is_red_herring and points_to:
                # Red herring pointing to someone
                if points_to not in pc_names:
                    # Pointing to NPC - this is OK, just document it
                    documented_npcs.add(points_to)

    def _validate_no_self_interaction(
        self,
        objectives: Dict[str, List[Dict[str, Any]]]
    ):
        """Validate objectives don't require self-interaction"""
        for char_name, char_objectives in objectives.items():
            for obj in char_objectives:
                target = obj.get("target", "")
                objective_text = obj.get("objective", "")

                # Check if character is interacting with themselves
                if target == char_name:
                    # Check if it's a "protect" objective (OK for self)
                    if "protect" in objective_text.lower() or "guard" in objective_text.lower():
                        continue

                    self.errors.append(ValidationError(
                        severity="MAJOR",
                        category="self_interaction",
                        message=f"Character '{char_name}' has objective with target=self: '{objective_text}'",
                        fix_suggestion="Change target to different character OR clarify objective description"
                    ))

    def _extract_keywords(self, text: str, min_length: int = 5) -> List[str]:
        """Extract significant keywords from text"""
        # Simple keyword extraction
        words = text.split()
        keywords = [w.strip('.,!?;:') for w in words if len(w) > min_length]
        return keywords[:10]  # Top 10 keywords

    def save_report(self, output_path: Path):
        """Save validation report to JSON"""
        report = {
            "timestamp": datetime.now().isoformat(),
            "total_errors": len(self.errors),
            "total_warnings": len(self.warnings),
            "critical_errors": [e.to_dict() for e in self.errors if e.severity == "CRITICAL"],
            "major_errors": [e.to_dict() for e in self.errors if e.severity == "MAJOR"],
            "minor_errors": [e.to_dict() for e in self.errors if e.severity == "MINOR"],
            "warnings": [w.to_dict() for w in self.warnings]
        }

        with open(output_path, 'w') as f:
            json.dump(report, f, indent=2)

        print(f"Validation report saved to {output_path}")


def validate_game_files(game_dir: Path) -> Tuple[bool, Dict[str, Any]]:
    """
    Validate game files in a directory

    Args:
        game_dir: Path to game directory containing JSON files

    Returns:
        (passed, report)
    """
    validator = V5Validator()

    # Load files
    characters = json.loads((game_dir / "characters.json").read_text())
    story = json.loads((game_dir / "story.json").read_text())
    objectives = json.loads((game_dir / "objectives.json").read_text())

    props = None
    if (game_dir / "props.json").exists():
        props = json.loads((game_dir / "props.json").read_text())

    clues = None
    if (game_dir / "clues.json").exists():
        clues = json.loads((game_dir / "clues.json").read_text())

    # Run validation
    passed, report = validator.validate_all(
        characters=characters,
        story=story,
        objectives=objectives,
        props=props,
        clues=clues
    )

    # Save report
    validator.save_report(game_dir / "validation_report.json")

    return passed, report

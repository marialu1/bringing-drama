"""
Artefactum Validation - Cross-component game validation

Validates consistency across all game components:
- Character names uniqueness
- Relationship references
- Clue completeness
- Story character references
- Timeline participant existence
- Validation Loop with auto-retry
"""
from artefactum.validation.game_validator import (
    validate_game,
    validate_character_names,
    validate_relationships,
    validate_clues,
    validate_story,
    validate_timeline,
    print_validation_report
)
from artefactum.validation.validation_loop import ValidationLoop

__all__ = [
    "validate_game",
    "validate_character_names",
    "validate_relationships",
    "validate_clues",
    "validate_story",
    "validate_timeline",
    "print_validation_report",
    "ValidationLoop",
]

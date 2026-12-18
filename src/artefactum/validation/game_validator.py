"""
Game Validator - Cross-component validation for murder mystery games

Validates consistency across all game components:
- Character names uniqueness
- Relationship references
- Clue completeness
- Story character references
- Timeline participant existence
"""
from typing import List, Set
from artefactum.core.models import (
    Character,
    Story,
    Clue,
    ClueSystem,
    TimelineEvent,
    GameData,
    ValidationReport
)


def validate_character_names(characters: List[Character], report: ValidationReport) -> bool:
    """
    Validate that all character names are unique

    Args:
        characters: List of Character objects
        report: ValidationReport to add issues to

    Returns:
        True if all names are unique, False otherwise
    """
    names = [c.character_name for c in characters]
    duplicates = set([n for n in names if names.count(n) > 1])

    if duplicates:
        report.add_error(
            "CHARACTERS",
            f"Duplicate character names found: {', '.join(duplicates)}",
            {"duplicates": list(duplicates)}
        )
        return False

    return True


def validate_relationships(characters: List[Character], report: ValidationReport) -> bool:
    """
    Validate that relationship references point to existing characters

    Args:
        characters: List of Character objects
        report: ValidationReport to add issues to

    Returns:
        True if all relationships are valid, False otherwise
    """
    char_names: Set[str] = {c.character_name for c in characters}
    issues = 0

    for char in characters:
        for rel in char.relationships:
            # Check if target character exists
            if rel.character not in char_names:
                report.add_error(
                    "RELATIONSHIPS",
                    f"{char.character_name} has relationship with non-existent character: {rel.character}"
                )
                issues += 1

    return issues == 0


def validate_clues(clue_system: ClueSystem, characters: List[Character], report: ValidationReport) -> bool:
    """
    Validate clue system completeness and references

    Args:
        clue_system: ClueSystem object
        characters: List of Character objects
        report: ValidationReport to add issues to

    Returns:
        True if all clues are valid, False otherwise
    """
    char_names: Set[str] = {c.character_name for c in characters}
    all_clues = clue_system.get_all_clues()
    issues = 0

    for clue in all_clues:
        # Check tier is valid
        if clue.tier not in [1, 2, 3]:
            report.add_warning(
                "CLUES",
                f"Clue {clue.id} has invalid tier: {clue.tier} (must be 1, 2, or 3)"
            )
            issues += 1

        # Check if points_to mentions an existing character
        if clue.points_to:
            found_chars = [name for name in char_names if name.lower() in clue.points_to.lower()]
            if not found_chars and clue.clue_type != "red_herring":
                report.add_warning(
                    "CLUES",
                    f"Clue {clue.id} doesn't clearly point to any character"
                )

    return issues == 0


def validate_story(story: Story, characters: List[Character], report: ValidationReport) -> bool:
    """
    Validate story references real characters (victim and murderer)

    Args:
        story: Story object
        characters: List of Character objects
        report: ValidationReport to add issues to

    Returns:
        True if story is valid, False otherwise
    """
    char_names: Set[str] = {c.character_name for c in characters}
    issues = 0

    # Check victim exists
    if story.victim_name not in char_names:
        available = ', '.join(sorted(char_names))
        report.add_error(
            "STORY",
            f"CRITICAL: Victim '{story.victim_name}' is not in character list. Available: {available}"
        )
        issues += 1

    # Check murderer exists
    if story.murderer_name not in char_names:
        available = ', '.join(sorted(char_names))
        report.add_error(
            "STORY",
            f"CRITICAL: Murderer '{story.murderer_name}' is not in character list. Available: {available}"
        )
        issues += 1

    return issues == 0


def validate_timeline(timeline: List[TimelineEvent], characters: List[Character], report: ValidationReport) -> bool:
    """
    Validate timeline participants exist in character list

    Args:
        timeline: List of TimelineEvent objects
        characters: List of Character objects
        report: ValidationReport to add issues to

    Returns:
        True if timeline is valid, False otherwise
    """
    char_names: Set[str] = {c.character_name for c in characters}
    issues = 0

    for event in timeline:
        for participant in event.participants:
            if participant not in char_names:
                report.add_warning(
                    "TIMELINE",
                    f"Event at {event.time} has unknown participant: {participant}"
                )
                issues += 1

    return issues == 0


def validate_game(game_data: GameData) -> ValidationReport:
    """
    Validate entire game for cross-component consistency

    Validates:
    - Character names are unique
    - Relationships reference existing characters
    - Clues have valid tiers and reference characters
    - Story victim/murderer exist in character list
    - Timeline participants exist in character list

    Args:
        game_data: Complete GameData object

    Returns:
        ValidationReport with all issues found
    """
    report = ValidationReport()

    # Validate character names
    validate_character_names(game_data.characters, report)

    # Validate relationships
    validate_relationships(game_data.characters, report)

    # Validate clues (if present)
    if game_data.clue_system:
        validate_clues(game_data.clue_system, game_data.characters, report)

    # Validate story
    validate_story(game_data.story, game_data.characters, report)

    # Validate timeline
    if game_data.story.timeline:
        validate_timeline(game_data.story.timeline, game_data.characters, report)

    # Add stats
    report.stats = {
        "num_characters": len(game_data.characters),
        "num_relationships": sum(len(c.relationships) for c in game_data.characters),
        "num_clues": len(game_data.clue_system.get_all_clues()) if game_data.clue_system else 0,
        "num_timeline_events": len(game_data.story.timeline) if game_data.story.timeline else 0,
        "total_errors": len(report.errors),
        "total_warnings": len(report.warnings)
    }

    return report


def print_validation_report(report: ValidationReport, verbose: bool = True):
    """
    Print formatted validation report to console

    Args:
        report: ValidationReport to print
        verbose: If True, print all details; if False, print summary only
    """
    print("\n" + "="*70)
    print("VALIDATION REPORT")
    print("="*70)

    if report.errors:
        print(f"\n ERRORS ({len(report.errors)}):")
        for err in report.errors:
            print(f"[{err.category}] {err.message}")

    if report.warnings and verbose:
        print(f"\n  WARNINGS ({len(report.warnings)}):")
        for warn in report.warnings:
            print(f"[{warn.category}] {warn.message}")

    if report.fixes_applied and verbose:
        print(f"\n FIXES APPLIED ({len(report.fixes_applied)}):")
        for fix in report.fixes_applied:
            print(f"[{fix.category}] {fix.message}")
            if fix.before and fix.after:
                print(f"Before: {fix.before}")
                print(f"After:  {fix.after}")

    if not report.has_issues():
        print("\n NO ISSUES FOUND - PERFECT!")
    elif report.is_valid():
        print(f"\n VALIDATION PASSED (with {len(report.warnings)} warnings)")
    else:
        print(f"\n VALIDATION FAILED ({len(report.errors)} errors)")

    # Print stats
    if verbose and report.stats:
        print("\n Statistics:")
        for key, value in report.stats.items():
            print(f"{key}: {value}")

"""
Validation Loop - Auto-retry system for game validation

Runs validation repeatedly until success or max attempts reached.
Identifies failing components and applies auto-fixes automatically.
"""
import json
import logging
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Tuple, Optional, Any
from dataclasses import dataclass, field

from artefactum.core.models import ValidationReport, GameData
from artefactum.validation.game_validator import validate_game


# ============================================================================
# DATA CLASSES
# ============================================================================

@dataclass
class AttemptLog:
    """Log entry for a single validation attempt"""
    attempt_number: int
    timestamp: str
    errors_found: List[Dict[str, Any]] = field(default_factory=list)
    warnings_found: List[Dict[str, Any]] = field(default_factory=list)
    fixes_applied: List[Dict[str, Any]] = field(default_factory=list)
    components_fixed: List[str] = field(default_factory=list)
    success: bool = False
    error_message: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization"""
        return {
            "attempt_number": self.attempt_number,
            "timestamp": self.timestamp,
            "errors_found": self.errors_found,
            "warnings_found": self.warnings_found,
            "fixes_applied": self.fixes_applied,
            "components_fixed": self.components_fixed,
            "success": self.success,
            "error_message": self.error_message,
        }


# ============================================================================
# VALIDATION LOOP CONTROLLER
# ============================================================================

class ValidationLoop:
    """
    Main controller for the validation loop.

    Runs validation repeatedly, identifies failing components,
    applies fixes, and retries until success or max attempts reached.

    Example:
        >>> loop = ValidationLoop(max_attempts=3)
        >>> success, fixed_data = loop.run(game_data=game_data_obj)
    """

    # Component mapping: error category -> component identifier
    COMPONENT_MAPPING = {
        "CHARACTERS": "characters",
        "STORY": "story",
        "CLUES": "clues",
        "RELATIONSHIPS": "relationships",
        "TIMELINE": "timeline",
        "NAMES": "characters",  # Name errors are character errors
    }

    def __init__(
        self,
        max_attempts: int = 3,
        log_dir: str = "logs",
        verbose: bool = True
    ):
        """
        Initialize the validation loop controller.

        Args:
            max_attempts: Maximum number of validation attempts (default: 3)
            log_dir: Directory to store log files (default: "logs")
            verbose: Print detailed progress messages (default: True)
        """
        self.max_attempts = max_attempts
        self.log_dir = Path(log_dir)
        self.verbose = verbose

        # Create logs directory
        self.log_dir.mkdir(parents=True, exist_ok=True)

        # Setup logging
        self.logger = self._setup_logger()

        # Track attempts
        self.attempts: List[AttemptLog] = []

    def _setup_logger(self) -> logging.Logger:
        """
        Setup file and console logging.

        Returns:
            Configured logger instance
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        log_file = self.log_dir / f"validation_loop_{timestamp}.log"

        # Create logger
        logger = logging.getLogger(f"ValidationLoop_{timestamp}")
        logger.setLevel(logging.DEBUG)

        # Remove existing handlers to avoid duplicates
        logger.handlers = []

        # File handler (detailed)
        file_handler = logging.FileHandler(log_file)
        file_handler.setLevel(logging.DEBUG)
        file_formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
        file_handler.setFormatter(file_formatter)
        logger.addHandler(file_handler)

        # Console handler (important messages only)
        if self.verbose:
            console_handler = logging.StreamHandler()
            console_handler.setLevel(logging.INFO)
            console_formatter = logging.Formatter('%(message)s')
            console_handler.setFormatter(console_formatter)
            logger.addHandler(console_handler)

        logger.info(f"Logging to: {log_file}")
        return logger

    def _identify_failing_component(self, report: ValidationReport) -> List[str]:
        """
        Map error categories to component identifiers.

        Analyzes error categories and returns the list of components
        that need to be fixed.

        Args:
            report: ValidationReport with errors

        Returns:
            List of unique component identifiers that need fixing

        Example:
            >>> report.add_error("CHARACTERS", "Duplicate name")
            >>> report.add_error("STORY", "Invalid victim")
            >>> loop._identify_failing_component(report)
            ['characters', 'story']
        """
        components = set()

        for error in report.errors:
            category = error.category
            component = self.COMPONENT_MAPPING.get(category, 'unknown')
            components.add(component)
            self.logger.debug(f"Category '{category}' -> Component '{component}'")

        return sorted(list(components))

    def _run_validation(self, game_data: GameData) -> ValidationReport:
        """
        Run all validation checks.

        Args:
            game_data: GameData object

        Returns:
            ValidationReport with errors, warnings, and fixes
        """
        self.logger.debug("Running validation checks...")

        report = validate_game(game_data)

        self.logger.debug(
            f"Validation complete: {len(report.errors)} errors, "
            f"{len(report.warnings)} warnings"
        )

        return report

    def _apply_auto_fixes(
        self,
        game_data: GameData,
        components: List[str]
    ) -> Tuple[GameData, ValidationReport]:
        """
        Apply auto-fix strategies to failing components.

        Args:
            game_data: GameData object
            components: List of component identifiers to fix

        Returns:
            Tuple of (fixed_game_data, fix_report)
        """
        self.logger.info(f"Applying auto-fixes to components: {components}")

        fix_report = ValidationReport()

        # Note: Auto-fix strategies would go here
        # For now, we just log warnings for components that need regeneration

        if 'characters' in components:
            self.logger.warning(
                "Character fixes require regeneration (not yet fully implemented)"
            )
            fix_report.add_fix(
                "CHARACTERS",
                "Character issues detected - may require manual intervention or regeneration"
            )

        if 'story' in components:
            self.logger.warning(
                "Story fixes require regeneration (not yet implemented)"
            )
            fix_report.add_fix(
                "STORY",
                "Story issues detected - requires regeneration"
            )

        if 'clues' in components:
            self.logger.warning(
                "Clue fixes require regeneration (not yet implemented)"
            )
            fix_report.add_fix(
                "CLUES",
                "Clue issues detected - requires regeneration"
            )

        if 'relationships' in components:
            self.logger.warning(
                "Relationship fixes require regeneration (not yet implemented)"
            )
            fix_report.add_fix(
                "RELATIONSHIPS",
                "Relationship issues detected - requires regeneration"
            )

        if 'timeline' in components:
            self.logger.warning(
                "Timeline fixes require regeneration (not yet implemented)"
            )
            fix_report.add_fix(
                "TIMELINE",
                "Timeline issues detected - requires regeneration"
            )

        self.logger.info(f"Auto-fixes applied: {len(fix_report.fixes_applied)}")

        return game_data, fix_report

    def run(self, game_data: GameData) -> Tuple[bool, GameData]:
        """
        Main validation loop execution.

        Runs validation repeatedly until success or max attempts reached.

        Args:
            game_data: GameData object

        Returns:
            Tuple of (success: bool, game_data: GameData)
            - success: True if validation passed, False otherwise
            - game_data: Fixed GameData object

        Example:
            >>> loop = ValidationLoop(max_attempts=3)
            >>> success, fixed_data = loop.run(game_data)
            >>> if success:
            ...     print("Validation passed!")
            ... else:
            ...     print("Validation failed after 3 attempts")
        """
        self.logger.info("=" * 70)
        self.logger.info("VALIDATION LOOP STARTED")
        self.logger.info("=" * 70)
        self.logger.info(f"Max attempts: {self.max_attempts}")
        self.logger.info(f"Characters: {len(game_data.characters)}")
        self.logger.info(f"Story: {game_data.story.theme}")
        self.logger.info(f"Clues: {len(game_data.clue_system.get_all_clues()) if game_data.clue_system else 0}")
        self.logger.info("")

        # Main validation loop
        for attempt_num in range(1, self.max_attempts + 1):
            self.logger.info("")
            self.logger.info("=" * 70)
            self.logger.info(f"ATTEMPT {attempt_num}/{self.max_attempts}")
            self.logger.info("=" * 70)

            attempt_log = AttemptLog(
                attempt_number=attempt_num,
                timestamp=datetime.now().isoformat()
            )

            try:
                # Run validation
                self.logger.info("Running validation...")
                report = self._run_validation(game_data)

                # Log errors and warnings
                attempt_log.errors_found = [
                    {"category": e.category, "message": e.message}
                    for e in report.errors
                ]
                attempt_log.warnings_found = [
                    {"category": w.category, "message": w.message}
                    for w in report.warnings
                ]

                if report.errors:
                    self.logger.warning(f"Found {len(report.errors)} errors:")
                    for err in report.errors[:5]:  # Show first 5
                        self.logger.warning(f"[{err.category}] {err.message}")
                    if len(report.errors) > 5:
                        self.logger.warning(f"... and {len(report.errors) - 5} more")

                if report.warnings:
                    self.logger.info(f"Found {len(report.warnings)} warnings:")
                    for warn in report.warnings[:3]:  # Show first 3
                        self.logger.info(f"[{warn.category}] {warn.message}")
                    if len(report.warnings) > 3:
                        self.logger.info(f"... and {len(report.warnings) - 3} more")

                # Check if validation passed
                if not report.errors:
                    self.logger.info("")
                    self.logger.info("ALL VALIDATION CHECKS PASSED!")
                    attempt_log.success = True
                    self.attempts.append(attempt_log)

                    # Save attempt log
                    self._save_attempt_log()

                    self.logger.info("")
                    self.logger.info("GAME IS 100% VALID!")
                    self.logger.info(f"Total attempts: {attempt_num}")
                    self.logger.info("")

                    return True, game_data

                # Identify failing components
                components = self._identify_failing_component(report)
                self.logger.info(f"Failing components: {components}")
                attempt_log.components_fixed = components

                # Apply auto-fixes
                self.logger.info("Applying auto-fixes...")
                game_data, fix_report = self._apply_auto_fixes(game_data, components)
                attempt_log.fixes_applied = [
                    {"category": f.category, "message": f.message}
                    for f in fix_report.fixes_applied
                ]

                if fix_report.fixes_applied:
                    self.logger.info(f"Applied {len(fix_report.fixes_applied)} fixes")
                    for fix in fix_report.fixes_applied[:3]:
                        self.logger.info(f"[{fix.category}] {fix.message}")
                else:
                    self.logger.warning("No fixes could be applied")

            except Exception as e:
                self.logger.error(f"Attempt {attempt_num} failed with exception: {e}")
                attempt_log.error_message = str(e)
                attempt_log.success = False

            self.attempts.append(attempt_log)

        # All attempts exhausted
        self.logger.error("")
        self.logger.error("=" * 70)
        self.logger.error(f"VALIDATION FAILED AFTER {self.max_attempts} ATTEMPTS")
        self.logger.error("=" * 70)
        self.logger.error("")
        self.logger.error("Final error summary:")

        # Show errors from last attempt
        if self.attempts:
            last_attempt = self.attempts[-1]
            for err in last_attempt.errors_found:
                self.logger.error(f"[{err['category']}] {err['message']}")

        # Save attempt log
        self._save_attempt_log()

        return False, game_data

    def _save_attempt_log(self) -> None:
        """Save detailed attempt log to JSON file"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        log_file = self.log_dir / f"attempt_log_{timestamp}.json"

        log_data = {
            "max_attempts": self.max_attempts,
            "total_attempts": len(self.attempts),
            "success": self.attempts[-1].success if self.attempts else False,
            "attempts": [attempt.to_dict() for attempt in self.attempts]
        }

        try:
            with open(log_file, 'w') as f:
                json.dump(log_data, f, indent=2, ensure_ascii=False)
            self.logger.info(f"Attempt log saved to: {log_file}")
        except Exception as e:
            self.logger.error(f"Failed to save attempt log: {e}")

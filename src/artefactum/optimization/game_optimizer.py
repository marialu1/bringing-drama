"""
GameOptimizer — main optimization loop.

Architecture: Generate → Score → Critique → Refine (cascade)

Loop:
  1. Score with DramaScorer
  2. If score >= target_score → accept
  3. Identify 2 weakest metrics
  4. Run cascade: relationship_refiner → story_refiner → clue_refiner (if needed)
  5. Re-score
  6. Repeat until max_iterations or target reached

Output: optimized game dict + optimization_trace dict
"""

import json
import os
import time
from pathlib import Path
from typing import Any


class _SafeEncoder(json.JSONEncoder):
    """Handle numpy/scipy types that aren't natively JSON-serializable."""
    def default(self, obj):
        try:
            import numpy as np
            if isinstance(obj, (np.bool_, np.integer)):
                return int(obj)
            if isinstance(obj, np.floating):
                return float(obj)
            if isinstance(obj, np.ndarray):
                return obj.tolist()
        except ImportError:
            pass
        if hasattr(obj, "item"):  # generic numpy scalar fallback
            return obj.item()
        return super().default(obj)

from .drama_scorer import DramaScorer
from .refiners.relationship_refiner import RelationshipRefiner
from .refiners.story_refiner import StoryRefiner
from .refiners.clue_refiner import ClueRefiner

DEFAULT_MODEL = "openai/gpt-oss-120b"


def load_game_from_dir(game_dir: Path) -> dict:
    """
    Load game data from a game directory.
    Supports V1 format (game_data.json + relationships.json)
    and V2 format (numbered component files).
    """
    game_dir = Path(game_dir)
    game: dict = {}

    # V1: combined game_data.json
    game_data_file = game_dir / "game_data.json"
    if game_data_file.exists():
        game = json.loads(game_data_file.read_text(encoding="utf-8"))

    # V1: separate relationships.json (may override or augment)
    rel_file = game_dir / "relationships.json"
    if rel_file.exists():
        rels = json.loads(rel_file.read_text(encoding="utf-8"))
        if isinstance(rels, dict) and not game.get("relationships"):
            # Convert {char: [rels]} dict to list format used by GameData
            game["relationships"] = [
                {"character": char, "relationships": rel_list}
                for char, rel_list in rels.items()
            ]
        elif isinstance(rels, list):
            game["relationships"] = rels

    # V1: separate story.json
    story_file = game_dir / "story.json"
    if story_file.exists() and not game.get("story"):
        game["story"] = json.loads(story_file.read_text(encoding="utf-8"))

    # V1: separate characters.json
    chars_file = game_dir / "characters.json"
    if chars_file.exists() and not game.get("characters"):
        data = json.loads(chars_file.read_text(encoding="utf-8"))
        if isinstance(data, list):
            game["characters"] = data
        elif isinstance(data, dict):
            game["characters"] = list(data.values())

    # V2: numbered component files
    story_v2 = game_dir / "1_story.json"
    if story_v2.exists() and not game.get("story"):
        game["story"] = json.loads(story_v2.read_text(encoding="utf-8"))

    clues_v2 = game_dir / "2_clues.json"
    if clues_v2.exists() and not game.get("clues") and not game.get("clue_system"):
        game["clues"] = json.loads(clues_v2.read_text(encoding="utf-8"))

    objectives_v2 = game_dir / "3_objectives.json"
    if objectives_v2.exists():
        game["objectives_v2"] = json.loads(objectives_v2.read_text(encoding="utf-8"))
        # Inject objectives into character objects if present
        if game.get("characters") and isinstance(game["objectives_v2"], dict):
            for char in game["characters"]:
                name = char.get("character_name", "")
                if name in game["objectives_v2"]:
                    char.setdefault("actionable_objectives", game["objectives_v2"][name])

    timeline_v2 = game_dir / "4_timeline.json"
    if timeline_v2.exists() and not game.get("timeline"):
        game["timeline"] = json.loads(timeline_v2.read_text(encoding="utf-8"))

    if not game:
        raise FileNotFoundError(f"No recognised game files found in {game_dir}")

    return game


def save_game_to_dir(game: dict, output_dir: Path, filename: str = "optimized_game.json") -> Path:
    """Save optimised game dict to output directory."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    out_file = output_dir / filename
    out_file.write_text(json.dumps(game, indent=2, ensure_ascii=False), encoding="utf-8")
    return out_file


class GameOptimizer:
    """
    Iterative drama optimizer.

    Usage:
        optimizer = GameOptimizer()
        optimized, trace = optimizer.optimize(game_dict, max_iterations=3, target_score=0.72)
    """

    # Cascade order: which refiners to call based on weak metrics
    REFINER_MAP = {
        "relationship_diversity": "relationship",
        "murderer_centrality": "relationship",
        "information_asymmetry": "clue",
        "ensemble_equity": "clue",
        "freytag_structure": "story",
        "polti_motive": "story",
    }

    def __init__(self, api_key: str | None = None, model: str = DEFAULT_MODEL):
        api_key = api_key or os.environ.get("GROQ_API_KEY")
        self.scorer = DramaScorer(api_key=api_key, model=model)
        self.rel_refiner = RelationshipRefiner(api_key=api_key, model=model)
        self.story_refiner = StoryRefiner(api_key=api_key, model=model)
        self.clue_refiner = ClueRefiner(api_key=api_key, model=model)

    def optimize(
        self,
        game: dict,
        max_iterations: int = 3,
        target_score: float = 0.72,
        verbose: bool = True,
    ) -> tuple[dict, dict]:
        """
        Run the optimization loop.

        Args:
            game: game dict (will be deep-copied, original unchanged)
            max_iterations: max refinement cycles (default 3)
            target_score: overall drama score to reach (default 0.72)
            verbose: print progress

        Returns:
            (optimized_game, optimization_trace)
            trace contains scores, weaknesses, changes per iteration
        """
        import copy

        game = copy.deepcopy(game)
        trace: dict[str, Any] = {
            "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "target_score": target_score,
            "max_iterations": max_iterations,
            "iterations": [],
            "accepted": False,
            "final_score": None,
        }

        for iteration in range(max_iterations):
            iter_log: dict[str, Any] = {
                "iteration": iteration + 1,
                "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            }

            # --- Score ---
            score_result = self.scorer.score(game)
            iter_log["score"] = score_result

            overall = score_result["overall"]
            if verbose:
                print(f"\n[Iteration {iteration + 1}] Drama score: {overall:.4f} (target: {target_score})")
                print(self.scorer.weakness_report(score_result))

            if overall >= target_score:
                iter_log["accepted"] = True
                trace["iterations"].append(iter_log)
                trace["accepted"] = True
                trace["final_score"] = overall
                if verbose:
                    print(f"\n Target score reached at iteration {iteration + 1}!")
                break

            # --- Identify weakest 2 metrics (always, even if all pass 0.5) ---
            weaknesses = score_result["weaknesses"]
            sorted_metrics = sorted(score_result["metrics"].items(), key=lambda x: x[1])
            # Skip metrics stuck at neutral (flat graph / no data) — they can't improve
            STUCK_METRICS = {"murderer_centrality", "information_asymmetry"}
            improvable = [(m, v) for m, v in sorted_metrics if m not in STUCK_METRICS or v < 0.49]
            weakest_2 = [m for m, _ in (improvable or sorted_metrics)[:2]]
            iter_log["weaknesses"] = weaknesses
            iter_log["targeting"] = weakest_2

            # Build targeted critique — mention specific metrics to improve
            gap_to_target = target_score - score_result["overall"]
            targeted_critique = (
                self.scorer.weakness_report(score_result)
                + f"\n\nSPECIFIC TARGETS for this iteration (gap to target: {gap_to_target:.3f}):\n"
                + "\n".join(
                    f"  → improve '{m}' (currently {score_result['metrics'][m]:.2f})"
                    for m in weakest_2
                )
            )

            # --- Cascade refinement ---
            cascade_changes: dict[str, list[str]] = {}

            # Determine which refiners to call
            refiners_needed = set()
            for metric in weakest_2:
                refiners_needed.add(self.REFINER_MAP.get(metric, "relationship"))

            critique = targeted_critique

            # Always run in cascade order: relationship → story → clue
            # Small sleep between refiners to avoid Groq TPM rate limit (8000/min)
            if "relationship" in refiners_needed:
                if verbose:
                    print("→ Running relationship_refiner...")
                game, changes = self.rel_refiner.refine(game, critique)
                cascade_changes["relationship_refiner"] = changes
                time.sleep(3)

            if "story" in refiners_needed or "relationship" in refiners_needed:
                # Story refiner runs if relationships changed (story must reflect new tensions)
                if verbose:
                    print("→ Running story_refiner...")
                game, changes = self.story_refiner.refine(game, critique)
                cascade_changes["story_refiner"] = changes

            if "clue" in refiners_needed or "story" in refiners_needed:
                # Clue refiner runs if story changed (clues must reflect new state)
                if verbose:
                    print("→ Running clue_refiner...")
                game, changes = self.clue_refiner.refine(game, critique)
                cascade_changes["clue_refiner"] = changes

            iter_log["cascade_changes"] = cascade_changes
            iter_log["accepted"] = False
            trace["iterations"].append(iter_log)

        else:
            # Loop exhausted without reaching target
            final_score_result = self.scorer.score(game)
            trace["final_score"] = final_score_result["overall"]
            trace["accepted"] = final_score_result["overall"] >= target_score
            if verbose:
                print(f"\n{' Accepted' if trace['accepted'] else ' Rejected'} after {max_iterations} iterations. Final score: {trace['final_score']:.4f}")

        trace["finished_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        return game, trace

    def optimize_from_dir(
        self,
        game_dir: Path,
        output_dir: Path | None = None,
        max_iterations: int = 3,
        target_score: float = 0.72,
        verbose: bool = True,
    ) -> tuple[Path, Path, dict]:
        """
        Load game from directory, optimize, and save results.

        Returns:
            (optimized_game_path, trace_path, trace_dict)
        """
        game_dir = Path(game_dir)
        output_dir = Path(output_dir) if output_dir else game_dir

        if verbose:
            print(f"Loading game from {game_dir}...")
        game = load_game_from_dir(game_dir)

        if verbose:
            print(f"Optimizing (max {max_iterations} iterations, target {target_score})...")
        optimized, trace = self.optimize(game, max_iterations=max_iterations, target_score=target_score, verbose=verbose)

        # Save outputs
        game_path = save_game_to_dir(optimized, output_dir, "optimized_game.json")
        trace_path = output_dir / "optimization_trace.json"
        trace_path.write_text(json.dumps(trace, indent=2, ensure_ascii=False, cls=_SafeEncoder), encoding="utf-8")

        if verbose:
            print(f"\nSaved optimized game → {game_path}")
            print(f"Saved optimization trace → {trace_path}")

        return game_path, trace_path, trace

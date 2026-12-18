"""
Ontology Generator - Theme-adaptive relationship types and categories
Generates theme-appropriate ontology for murder mystery games.

This module ensures that relationship types, clue categories, and UI elements
are semantically appropriate for the game's theme (e.g., 'SPIRITUAL' for monastery games
instead of 'ROMANTIC').
"""
import os
from typing import Dict, List, Any, Optional
import dspy
from pydantic import BaseModel, Field, ConfigDict


class GameOntology(BaseModel):
    """Theme-appropriate ontology for a murder mystery game"""

    relationship_types: List[str] = Field(
        ...,
        description="4-5 theme-appropriate relationship types (uppercase, max 2 words)",
        min_length=4,
        max_length=5
    )
    relationship_colors: Dict[str, str] = Field(
        ...,
        description="Hex color codes for each relationship type"
    )
    clue_categories: List[str] = Field(
        ...,
        description="3-4 theme-appropriate clue categories",
        min_length=3,
        max_length=4
    )
    header_title: str = Field(
        ...,
        description="Punchy header title with emoji (max 40 chars)",
        max_length=40
    )
    subtitle: str = Field(
        ...,
        description="One-line subtitle describing the mystery (max 60 chars)",
        max_length=60
    )
    theme: str = Field(..., description="Game theme")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "relationship_types": ["SPIRITUAL", "FORBIDDEN", "RIVAL", "MENTOR"],
                "relationship_colors": {
                    "SPIRITUAL": "#9370db",
                    "FORBIDDEN": "#dc143c",
                    "RIVAL": "#ff8c00",
                    "MENTOR": "#4169e1"
                },
                "clue_categories": ["Religious Texts", "Personal Letters", "Physical Evidence"],
                "header_title": " Murder in the Himalayas",
                "subtitle": "A sacred monastery. A violent death. Hidden truths.",
                "theme": "tibetan_monastery"
            }
        }
    )


class OntologySignature(dspy.Signature):
    """Generate theme-appropriate ontology for a mystery game"""

    theme: str = dspy.InputField(desc="Game theme and setting (e.g., '1920s Gatsby', 'Tibetan Monastery')")
    tone: str = dspy.InputField(desc="Game tone and style (e.g., 'mysterious', 'dramatic', 'comedic')")
    context: str = dspy.InputField(desc="Additional game context (title, setting details)")

    relationship_types: str = dspy.OutputField(
        desc="Exactly 4 relationship types, SHORT single words or two-word max, uppercase, "
             "appropriate for theme (comma-separated, e.g., 'SACRED,FORBIDDEN,RIVAL,MENTOR')"
    )
    relationship_colors: str = dspy.OutputField(
        desc="Color for each type (comma-separated hex codes, e.g., '#ff0000,#0000ff,#32cd32,#ff8c00')"
    )
    clue_categories: str = dspy.OutputField(
        desc="3-4 clue categories for this theme (comma-separated, e.g., 'Religious Texts,Letters,Evidence')"
    )
    header_title: str = dspy.OutputField(
        desc="Short punchy header title (max 40 chars) with ONE emoji at start"
    )
    subtitle: str = dspy.OutputField(
        desc="One-line subtitle (max 60 chars) describing the mystery"
    )


class OntologyGenerator:
    """Generator for theme-appropriate game ontology"""

    # Default fallback ontology for when generation fails
    DEFAULT_ONTOLOGY = {
        'relationship_types': ['ALLY', 'RIVAL', 'SUSPICIOUS', 'CONNECTED'],
        'relationship_colors': {
            'ALLY': '#4169e1',
            'RIVAL': '#dc143c',
            'SUSPICIOUS': '#ff8c00',
            'CONNECTED': '#32cd32'
        },
        'clue_categories': ['Physical Evidence', 'Documents', 'Testimonies'],
        'header_title': ' Murder Mystery',
        'subtitle': 'Uncover the truth behind the crime',
        'theme': 'mystery'
    }

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = "groq/llama-3.3-70b-versatile",
        max_tokens: int = 4000,
        temperature: float = 0.7
    ):
        """
        Initialize ontology generator

        Args:
            api_key: Groq API key (defaults to GROQ_API_KEY env var)
            model: LLM model to use
            max_tokens: Maximum tokens for generation
            temperature: Sampling temperature (0.0-1.0)
        """
        self.api_key = api_key or os.environ.get("GROQ_API_KEY")
        if not self.api_key:
            raise ValueError("GROQ_API_KEY not found in environment or parameters")

        # Configure DSPy
        self.lm = dspy.LM(
            model=model,
            api_key=self.api_key,
            max_tokens=max_tokens,
            temperature=temperature
        )
        dspy.configure(lm=self.lm)

        self.generator = dspy.ChainOfThought(OntologySignature)

    def generate(
        self,
        theme: str,
        tone: str = "mysterious",
        setting: Optional[str] = None,
        title: Optional[str] = None
    ) -> GameOntology:
        """
        Generate theme-appropriate ontology

        Args:
            theme: Game theme (e.g., "1920s Gatsby", "Tibetan Monastery")
            tone: Game tone (e.g., "mysterious", "dramatic", "comedic")
            setting: Optional setting description
            title: Optional game title

        Returns:
            GameOntology object with theme-appropriate types and categories

        Raises:
            ValueError: If generation fails after retries
        """
        # Build context string
        context_parts = []
        if title:
            context_parts.append(f"Title: {title}")
        if setting:
            context_parts.append(f"Setting: {setting}")
        context_parts.append("This is a murder mystery game.")
        context = ". ".join(context_parts)

        # Build theme string
        theme_str = f"{theme}"
        if setting and setting not in theme:
            theme_str = f"{theme} - {setting}"

        try:
            # Generate ontology
            result = self.generator(
                theme=theme_str,
                tone=tone,
                context=context
            )

            # Parse results
            rel_types = [t.strip().upper() for t in result.relationship_types.split(',')]
            rel_colors = [c.strip() for c in result.relationship_colors.split(',')]
            clue_cats = [c.strip() for c in result.clue_categories.split(',')]

            # Ensure we have valid data
            if not rel_types or not clue_cats:
                raise ValueError("Generated empty relationship types or clue categories")

            # Default colors if not enough provided
            default_colors = ['#dc143c', '#4169e1', '#32cd32', '#ff8c00', '#9370db']
            while len(rel_colors) < len(rel_types):
                rel_colors.append(default_colors[len(rel_colors) % len(default_colors)])

            # Limit to max sizes
            rel_types = rel_types[:5]
            rel_colors = rel_colors[:5]
            clue_cats = clue_cats[:4]

            # Build color mapping
            color_mapping = dict(zip(rel_types, rel_colors))

            # Create ontology object
            ontology = GameOntology(
                relationship_types=rel_types,
                relationship_colors=color_mapping,
                clue_categories=clue_cats,
                header_title=result.header_title[:40],  # Enforce max length
                subtitle=result.subtitle[:60],  # Enforce max length
                theme=theme
            )

            return ontology

        except Exception as e:
            # If generation fails, return default ontology
            print(f"Ontology generation failed: {e}")
            print("Using default ontology")

            return GameOntology(**{
                **self.DEFAULT_ONTOLOGY,
                'theme': theme
            })

    def generate_from_game_data(self, game_data: Dict[str, Any]) -> GameOntology:
        """
        Generate ontology from existing game data

        Args:
            game_data: Dictionary with 'theme', 'tone', 'setting', 'title' fields

        Returns:
            GameOntology object
        """
        return self.generate(
            theme=game_data.get('theme', 'mystery'),
            tone=game_data.get('tone', 'mysterious'),
            setting=game_data.get('setting'),
            title=game_data.get('title')
        )


def validate_ontology(ontology: GameOntology) -> tuple[bool, List[str]]:
    """
    Validate ontology for completeness and correctness

    Args:
        ontology: GameOntology to validate

    Returns:
        Tuple of (is_valid, list_of_issues)
    """
    issues = []

    # Check relationship types
    if not ontology.relationship_types:
        issues.append("No relationship types defined")
    elif len(ontology.relationship_types) < 4:
        issues.append(f"Only {len(ontology.relationship_types)} relationship types (minimum 4)")

    # Check that all types have colors
    for rel_type in ontology.relationship_types:
        if rel_type not in ontology.relationship_colors:
            issues.append(f"Relationship type '{rel_type}' has no color defined")

    # Validate hex colors
    for rel_type, color in ontology.relationship_colors.items():
        if not color.startswith('#') or len(color) not in [4, 7]:
            issues.append(f"Invalid hex color for '{rel_type}': {color}")

    # Check clue categories
    if not ontology.clue_categories:
        issues.append("No clue categories defined")
    elif len(ontology.clue_categories) < 3:
        issues.append(f"Only {len(ontology.clue_categories)} clue categories (minimum 3)")

    # Check header/subtitle
    if not ontology.header_title:
        issues.append("No header title")
    if not ontology.subtitle:
        issues.append("No subtitle")

    return (len(issues) == 0, issues)


# TODO: Future enhancements
# - Force diversity in relationship usage (track which types are used most)
# - Validate that generated types actually appear in relationships
# - Support custom ontology templates for specific genres
# - Add semantic validation (do relationship types make sense for theme?)

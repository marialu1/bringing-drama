"""
Core data models for Artefactum Games
Pydantic models for type safety and validation
"""
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field, ConfigDict


class Secret(BaseModel):
    """A character secret with tier and consequences"""
    text: str = Field(..., description="The secret itself")
    tier: str = Field(..., description="Importance level: high, medium, or low")
    consequence: str = Field(..., description="What happens if revealed")


class Relationship(BaseModel):
    """Relationship between two characters"""
    character: str = Field(..., description="Name of the other character")
    relationship: str = Field(..., description="Nature of the relationship")


class PhysicalProp(BaseModel):
    """A physical prop that exists in the game"""
    prop_id: str = Field(..., description="Unique identifier (e.g., 'envelope_5000_rubles')")
    name: str = Field(..., description="Display name (e.g., 'Brown Leather Envelope')")
    description: str = Field(..., description="Visual description for players to recognize it")
    value_or_content: str = Field(..., description="What's inside or what it's worth")
    starting_location: str = Field(..., description="Where it starts the game (which character has it, or where it's hidden)")
    connected_to_objective: Optional[str] = Field(default=None, description="Which objective uses this prop")
    connected_to_clue: Optional[str] = Field(default=None, description="Which clue this is")
    is_stealable: bool = Field(default=True, description="Can this be stolen/taken?")
    required_for_game: bool = Field(default=True, description="Is this essential or optional?")


class ActionableObjective(BaseModel):
    """An actionable objective that creates player interaction"""
    objective: str = Field(..., description="What the player must DO (steal, discover, protect, destroy, convince)")
    target: str = Field(..., description="Who or what is the target (person, object, information)")
    prop_involved: Optional[str] = Field(default=None, description="Specific physical prop involved (e.g., 'envelope_5000_rubles', 'blackmail_letter')")
    location: Optional[str] = Field(default=None, description="Where the prop/target is located (e.g., 'Diana's coat pocket', 'hidden safe in office')")
    deliver_to: Optional[str] = Field(default=None, description="Who to deliver to (if applicable)")
    success_condition: str = Field(..., description="How the player knows they succeeded")
    if_caught_excuse: str = Field(..., description="The lie/excuse if caught attempting this")
    conflicts_with: Optional[str] = Field(default=None, description="Which other character's objective this conflicts with")
    risk_level: str = Field(..., description="low, medium, or high - how risky this is")


class Character(BaseModel):
    """A murder mystery character"""
    character_name: str = Field(..., description="Full character name")
    role: str = Field(..., description="Character role or occupation")
    personal_stakes: str = Field(..., description="What the character wants tonight")
    backstory: str = Field(..., description="Character history and personality")
    secrets: List[Secret] = Field(default_factory=list, description="Character secrets")
    relationships: List[Relationship] = Field(default_factory=list, description="Relationships with other characters")
    spotlight_moments: List[str] = Field(default_factory=list, description="Moments where character can shine")
    goals: List[str] = Field(default_factory=list, description="What they hope to accomplish (legacy field)")
    actionable_objectives: Optional[List[ActionableObjective]] = Field(default=None, description="Concrete objectives that create player interactions")

    # Optional fields for compatibility and drama
    personality_traits: Optional[List[str]] = Field(default=None, description="Dominant personality traits (2-3)")
    archetype: Optional[str] = Field(default=None, description="Character archetype (The Manipulator, The Hothead, etc.)")
    flaws: Optional[List[str]] = Field(default=None, description="Character flaws (pride, jealousy, addiction, etc.)")
    conflicting_loyalties: Optional[str] = Field(default=None, description="Who/what they're torn between")
    moral_dilemma: Optional[str] = Field(default=None, description="Current ethical conflict they face")
    hamartia: Optional[str] = Field(default=None, description="The character's tragic blind spot (what they cannot see about themselves)")
    anagnorisis: Optional[str] = Field(default=None, description="The moment of recognition or discovery (what they finally realize)")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "character_name": "Vivienne Ashworth",
                "role": "The Heiress",
                "personal_stakes": "Tonight I must secure my inheritance while hiding my true feelings.",
                "backstory": "Born into wealth, Vivienne learned early that survival means playing the game.",
                "secrets": [
                    {
                        "text": "She's been embezzling from the family trust",
                        "tier": "high",
                        "consequence": "Criminal prosecution and disinheritance"
                    }
                ],
                "relationships": [
                    {
                        "character": "Alexander Cross",
                        "relationship": "Former lover, still in love"
                    }
                ],
                "spotlight_moments": [
                    "Confrontation with family patriarch",
                    "Secret meeting with former lover"
                ],
                "goals": [
                    "Secure inheritance",
                    "Avoid scandal"
                ]
            }
        }
    )


class MisleadingSuspect(BaseModel):
    """A character who appears guilty but is innocent"""
    character_name: str = Field(..., description="Name of the suspect")
    apparent_motive: str = Field(..., description="Why they seem guilty")
    suspicious_behavior: str = Field(..., description="What makes them look guilty")
    why_innocent: str = Field(..., description="The twist that clears them")


class StoryArc(BaseModel):
    """Story arc structure"""
    act1_setup: str = Field(..., description="Opening situation")
    act2_murder: str = Field(..., description="The crime itself")
    act3_investigation: str = Field(..., description="Investigation phase")
    key_clues: List[str] = Field(..., description="Essential clues (8-12)")
    red_herrings: List[str] = Field(..., description="Misleading clues (4-6)")
    subplots: List[str] = Field(..., description="Character subplots")
    active_roles: List[str] = Field(..., description="Active roles for each player")
    plot_twists: List[str] = Field(default_factory=list, description="Major revelations that change perspective (2-3)")
    peripeteia: Optional[str] = Field(default=None, description="The sudden reversal of fortune or change in circumstances")
    resolution: str = Field(..., description="How the story resolves")


class TimelineEvent(BaseModel):
    """A timeline event"""
    time: str = Field(..., description="When it happened (e.g., '10:00 PM')")
    location: str = Field(..., description="Where it happened")
    participants: List[str] = Field(..., description="Who was involved")
    what_happened: str = Field(..., description="Description of the event")


class Story(BaseModel):
    """Murder mystery story"""
    theme: str = Field(..., description="Game theme")
    tone: str = Field(..., description="Story tone")
    num_players: int = Field(..., description="Number of players")
    complexity: str = Field(..., description="Story complexity level")

    # Crime details
    crime_description: str = Field(..., description="What happened")
    victim_name: str = Field(..., description="Name of the victim")
    victim_background: str = Field(..., description="Victim's background")
    murderer_name: str = Field(..., description="Name of the murderer")
    murder_motive: str = Field(..., description="Why the murderer did it")
    murder_method: str = Field(..., description="How it was committed")

    # Structure
    setting_description: str = Field(..., description="Where it happens")
    timeline: List[TimelineEvent] = Field(default_factory=list, description="Event timeline")
    story_arc: Optional[StoryArc] = Field(default=None, description="Narrative arc")
    misleading_suspects: List[MisleadingSuspect] = Field(default_factory=list, description="Characters who appear guilty but aren't (3-4)")


class Clue(BaseModel):
    """A clue in the murder mystery game"""
    id: str = Field(..., description="Unique clue identifier (e.g., 'physical_001')")
    title: str = Field(..., description="Name of the clue")
    description: str = Field(..., description="What the clue says/shows (2-4 sentences)")
    points_to: str = Field(..., description="What this reveals about the mystery")
    tier: int = Field(..., ge=1, le=3, description="Discovery difficulty (1=easy, 2=medium, 3=hard)")
    connections: List[str] = Field(default_factory=list, description="IDs of connected clues")
    location: str = Field(..., description="Where/how players discover this")

    # Type-specific fields
    clue_type: str = Field(..., description="Type: 'physical', 'testimony', or 'red_herring'")
    physical_form: Optional[str] = Field(default=None, description="For physical clues, what it looks like")

    # Red herring specific
    plausibility_score: Optional[int] = Field(default=None, ge=1, le=10, description="How believable (for red herrings)")
    reveal_hint: Optional[str] = Field(default=None, description="Subtle hint this is a red herring")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "id": "physical_001",
                "title": "Bloodstained Letter",
                "description": "A torn letter found in the victim's pocket, stained with champagne. Written three days ago, it reads 'We need to talk about what you know. This can't continue.'",
                "points_to": "The murderer had a secret relationship with the victim and was being threatened",
                "tier": 1,
                "connections": ["testimony_003", "physical_007"],
                "location": "found in victim's pocket by police",
                "clue_type": "physical",
                "physical_form": "torn letter on cream stationery"
            }
        }
    )


class SolvabilityGraph(BaseModel):
    """Results of solvability validation using NetworkX"""
    paths_to_solution: int = Field(..., description="Number of valid paths from starters to murderer")
    avg_clues_needed: float = Field(..., description="Average clues needed per solution path")
    murderer_clues_count: int = Field(..., description="Number of clues pointing to murderer")
    total_clues: int = Field(..., description="Total number of clues")
    orphan_clues: int = Field(..., description="Clues with no connections")
    is_solvable: bool = Field(..., description="Whether the mystery is solvable")
    graph_stats: Dict[str, Any] = Field(..., description="Graph statistics (nodes, edges, density)")


class TierDistribution(BaseModel):
    """Validation of tier distribution (target: 40/40/20)"""
    valid: bool = Field(..., description="Whether distribution meets 40/40/20 target")
    tier_1: Dict[str, Any] = Field(..., description="Tier 1 count and percentage")
    tier_2: Dict[str, Any] = Field(..., description="Tier 2 count and percentage")
    tier_3: Dict[str, Any] = Field(..., description="Tier 3 count and percentage")
    target: str = Field(default="40% tier 1, 40% tier 2, 20% tier 3", description="Target distribution")


class ClueSystem(BaseModel):
    """Complete clue system for a murder mystery game"""
    physical_clues: List[Clue] = Field(default_factory=list, description="Physical evidence clues")
    testimony_clues: List[Clue] = Field(default_factory=list, description="Testimony and statement clues")
    red_herrings: List[Clue] = Field(default_factory=list, description="Misleading clues")

    # Validation results
    solvability_graph: Optional[SolvabilityGraph] = Field(default=None, description="Solvability validation")
    tier_distribution: Optional[TierDistribution] = Field(default=None, description="Tier distribution validation")

    # Metadata
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Story metadata (victim, murderer, etc.)")

    def get_all_clues(self) -> List[Clue]:
        """Get all clues combined"""
        return self.physical_clues + self.testimony_clues + self.red_herrings


class ValidationIssue(BaseModel):
    """A validation issue (error or warning)"""
    category: str = Field(..., description="Issue category (e.g., 'CHARACTERS', 'RELATIONSHIPS')")
    message: str = Field(..., description="Human-readable issue description")
    severity: str = Field(..., description="Severity: 'error' or 'warning'")
    data: Optional[Dict[str, Any]] = Field(default=None, description="Additional context data")


class ValidationFix(BaseModel):
    """A fix applied during validation"""
    category: str = Field(..., description="Fix category")
    message: str = Field(..., description="What was fixed")
    before: Optional[Any] = Field(default=None, description="Value before fix")
    after: Optional[Any] = Field(default=None, description="Value after fix")


class ValidationReport(BaseModel):
    """Results of game validation"""
    errors: List[ValidationIssue] = Field(default_factory=list, description="Critical errors")
    warnings: List[ValidationIssue] = Field(default_factory=list, description="Non-critical warnings")
    fixes_applied: List[ValidationFix] = Field(default_factory=list, description="Automatic fixes")
    stats: Dict[str, Any] = Field(default_factory=dict, description="Validation statistics")

    def add_error(self, category: str, message: str, data: Optional[Dict[str, Any]] = None):
        """Add an error to the report"""
        self.errors.append(ValidationIssue(category=category, message=message, severity="error", data=data))

    def add_warning(self, category: str, message: str, data: Optional[Dict[str, Any]] = None):
        """Add a warning to the report"""
        self.warnings.append(ValidationIssue(category=category, message=message, severity="warning", data=data))

    def add_fix(self, category: str, message: str, before: Optional[Any] = None, after: Optional[Any] = None):
        """Add a fix to the report"""
        self.fixes_applied.append(ValidationFix(category=category, message=message, before=before, after=after))

    def is_valid(self) -> bool:
        """Check if validation passed (no errors)"""
        return len(self.errors) == 0

    def has_issues(self) -> bool:
        """Check if there are any issues (errors or warnings)"""
        return len(self.errors) > 0 or len(self.warnings) > 0


class GameData(BaseModel):
    """Complete game data"""
    game_id: str = Field(..., description="Unique game identifier")
    theme: str = Field(..., description="Game theme")
    location: str = Field(..., description="Setting location")
    num_characters: int = Field(..., description="Number of characters/players")

    characters: List[Character] = Field(..., description="All characters")
    story: Story = Field(..., description="Murder mystery story")

    # Optional components
    ontology: Optional[Dict[str, Any]] = Field(default=None, description="Game ontology")
    relationships: Optional[List[Dict[str, Any]]] = Field(default=None, description="Character relationships")
    clue_system: Optional[ClueSystem] = Field(default=None, description="Complete clue system")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "game_id": "gatsby_1920s_20260104_120000",
                "theme": "1920s Gatsby",
                "location": "Gatsby Rose Manor",
                "num_characters": 5,
                "characters": [],
                "story": {}
            }
        }
    )


class GamePhase(BaseModel):
    """A phase in the game flow"""
    phase: str = Field(..., description="Phase name (e.g., 'introduction', 'investigation_round_1')")
    start_time: str = Field(..., description="Start time (e.g., '00:00')")
    duration_minutes: int = Field(..., description="Duration in minutes")
    gm_actions: List[str] = Field(..., description="Actions for Game Master")
    player_actions: List[str] = Field(..., description="Expected player actions")
    clues_available: List[int] = Field(default_factory=list, description="Clue tiers available")
    auto_reveal_clues: List[str] = Field(default_factory=list, description="Clues to auto-reveal")


class AccusationMechanics(BaseModel):
    """Rules for making accusations"""
    min_players_to_accuse: int = Field(default=3, description="Minimum players needed")
    evidence_required: int = Field(default=3, description="Minimum evidence pieces required")
    scoring: Dict[str, int] = Field(
        default_factory=lambda: {
            "correct_murderer": 10,
            "correct_method": 5,
            "correct_motive": 5,
            "bonus_all_correct": 10
        },
        description="Point values"
    )


class GameFlow(BaseModel):
    """Complete game flow structure"""
    game_id: str = Field(..., description="Unique game identifier")
    duration_minutes: int = Field(..., description="Total game duration")
    num_players: int = Field(..., description="Number of players")
    phases: List[GamePhase] = Field(..., description="Game phases")
    accusation_mechanics: AccusationMechanics = Field(
        default_factory=AccusationMechanics,
        description="Accusation rules"
    )


class RulesBooklet(BaseModel):
    """Rules booklet content"""
    markdown: str = Field(..., description="Complete rules in markdown format")
    num_pages: Optional[int] = Field(default=None, description="Estimated page count")
    sections: List[str] = Field(
        default_factory=lambda: [
            "Game Overview",
            "Objective",
            "Turn Structure",
            "Investigation Mechanics",
            "Clue Tier System",
            "Accusation Rules",
            "Victory Conditions"
        ],
        description="Required sections"
    )


class GMScript(BaseModel):
    """Game Master script"""
    markdown: str = Field(..., description="Complete GM script in markdown")
    num_pages: Optional[int] = Field(default=None, description="Estimated page count")
    phases: List[str] = Field(default_factory=list, description="Phase names")
    total_duration_minutes: int = Field(..., description="Total game duration")


class GameMaterials(BaseModel):
    """Complete set of game materials"""
    rules_booklet: RulesBooklet = Field(..., description="Rules for players")
    gm_script: GMScript = Field(..., description="Script for Game Master")
    game_flow: GameFlow = Field(..., description="Game flow structure")
    clues_data: List[Clue] = Field(..., description="Clues for printing cards")
    num_players: int = Field(..., description="Number of players (for accusation sheets)")

    def validate_completeness(self) -> ValidationReport:
        """Validate that all materials are complete and consistent"""
        report = ValidationReport()

        # Validate rules booklet has required sections
        required_sections = [
            "objective", "turn structure", "investigation",
            "accusation", "victory", "clue tier"
        ]
        rules_lower = self.rules_booklet.markdown.lower()
        for section in required_sections:
            if section not in rules_lower:
                report.add_warning(
                    "RULES",
                    f"Rules booklet missing '{section}' section"
                )

        # Validate GM script has timeline
        if "00:00" not in self.gm_script.markdown:
            report.add_error(
                "GM_SCRIPT",
                "GM script missing timeline timestamps"
            )

        # Validate game flow phases exist
        if len(self.game_flow.phases) < 3:
            report.add_error(
                "GAME_FLOW",
                f"Game flow has only {len(self.game_flow.phases)} phases (need at least 3)"
            )

        # Validate clue tier distribution
        tier_counts = {1: 0, 2: 0, 3: 0}
        for clue in self.clues_data:
            tier_counts[clue.tier] = tier_counts.get(clue.tier, 0) + 1

        if tier_counts[1] == 0:
            report.add_warning("CLUES", "No Tier 1 clues available (players may struggle to start)")
        if sum(tier_counts.values()) == 0:
            report.add_error("CLUES", "No clues available")

        # Validate duration consistency
        if self.game_flow.duration_minutes != self.gm_script.total_duration_minutes:
            report.add_warning(
                "DURATION",
                f"Duration mismatch: GameFlow={self.game_flow.duration_minutes}min, GMScript={self.gm_script.total_duration_minutes}min"
            )

        report.stats = {
            "num_players": self.num_players,
            "num_clues": len(self.clues_data),
            "num_phases": len(self.game_flow.phases),
            "tier_1_clues": tier_counts[1],
            "tier_2_clues": tier_counts[2],
            "tier_3_clues": tier_counts[3],
            "total_duration_minutes": self.game_flow.duration_minutes
        }

        return report

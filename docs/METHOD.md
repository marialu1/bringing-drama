# Method

How a murder-mystery game goes from an idea to something a host can run, and where a person decides.

## Four phases of production
1. **Manual design.** The structure that makes the game work is written by hand as data: story and motive, who knows which clue, each character's secret objectives, a three-act timeline. This is the creative part. The model has not been involved yet, and the result sets the dramatic identity of the game.
2. **Enrichment (LLM).** A pipeline asks a model to deepen what exists: period detail on clues, motives and contradictions for characters, intensity and type for relationships. It adds depth. It does not invent the structure.
3. **Optimisation.** The game is scored on six dramatic metrics (below). The weakest metric is named, a refiner rewrites only that part, and the game is scored again, for a bounded number of rounds.
4. **Rendering.** Dossiers, invitations, clue cards, a host script and a landing page are generated from the same data.

## Stage gates
For the generation workflow, work is split into stages that must pass in order. Each stage has a gate that is a plain function, so it can be tested without a model.

| Stage | What it settles | Gate (see `src/artefactum/gates.py`) |
|---|---|---|
| world | setting, motive, tone, how the game ends | none of those fields empty |
| structure | acts, arcs, timeline | at least 3 acts, 5 arcs, 9 events |
| cast | the characters | right headcount, unique names, optional gender split, murderer is in the cast |
| gameplay | clues, relationships, objectives | enough clues, every reference points to a real character, everyone has objectives |
| marketing | campaign posts and reusable assets | every post has text and a linked asset that exists |
| final | the host's decision that the game is ready | all earlier stages resolved |

## Approval
A gate says the output is complete. It does not say it is good. A person records a decision on a memo for each stage: `approved`, `acknowledged`, `needs_revision` or `rejected`.

- A later memo cannot be decided while an earlier one is unresolved.
- `needs_revision` and `rejected` must carry a note, so the history explains itself.
- A stage cannot be approved if its gate fails.
- A game is operation-ready only when every stage, final included, is resolved.

`MemoLedger` in `gates.py` implements these rules and keeps the full history.

## The six metrics
`src/artefactum/optimization/drama_scorer.py`. Every metric is in [0, 1].

| Metric | Weight | What is measured | Source idea |
|---|---|---|---|
| relationship_diversity | 0.25 | KL divergence of relationship types (ally, adversarial, suspicious, other) from a target mix | ensemble casts |
| freytag_structure | 0.20 | participants per event in each act: rising from act 1 to 2 and still high in act 3 | Freytag's pyramid |
| information_asymmetry | 0.20 | spread of how many clues each character holds | anagnorisis |
| murderer_centrality | 0.15 | betweenness centrality of the murderer in the relationship graph, best between the 30th and 70th percentile | hamartia |
| ensemble_equity | 0.10 | Gini coefficient of objectives per character, best near 0.35 | ensemble casts |
| polti_motive | 0.10 | an LLM judge classifies the motive into Polti's 36 situations and rates how specific it is | Polti |

The overall score is the weighted sum. Five metrics are deterministic. Only `polti_motive` calls a model, and the judge can be injected, which is how the tests run offline.

## Honest limits
- These metrics are **proxies**. "Participants per event" stands in for information density, and "clues known by each character" stands in for asymmetry. They catch lopsided games, not boring ones.
- The target values (the relationship mix, the 30-70 percentile, a Gini of 0.35) and the rule of thumb that 0.72 is acceptable are design choices made while producing games, not findings from a study.
- With the one-clue-per-player format, `information_asymmetry` has a low ceiling, which caps the overall score.
- A good score is not a good game. Playtests with real people are the test that matters, and nothing here replaces them.

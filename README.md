# Bringing Drama

A method and a toolkit for designing murder-mystery games with an LLM, without letting the model decide everything.

*The Python package keeps its first name, `artefactum`.*

**Stack:** Python, Pydantic, NetworkX, SciPy, Groq and DSPy, pytest.

## The problem
Ask a model for a murder mystery and you get a plausible-sounding one: generic motives, characters who all know the same things, a plot that sags in the middle, and no way to tell why it does not work. A host also needs something they can trust before 13 guests arrive.

## The idea
1. **A person writes the skeleton.** Structure and secrets are data written by hand.
2. **The model adds depth, not structure.**
3. **The game is scored on six dramatic metrics**, five of them deterministic, so a weak game is named and the weakest part is rewritten.
4. **Stages pass in order through gates**, and **a person approves each one** in a ledger that refuses to skip a step.

```mermaid
flowchart LR
  A[Manual design<br/>story, cast, clues, objectives] --> B[LLM enrichment<br/>depth, not structure]
  B --> C[Drama score<br/>6 metrics]
  C --> D{Good enough?}
  D -- no --> E[Name the weakest metric<br/>refine only that part]
  E --> C
  D -- yes --> F[Rendering<br/>dossiers, clues, host script]
  subgraph Workflow
    G[world] --> H[structure] --> I[cast] --> J[gameplay] --> K[marketing] --> L[final]
  end
  M[Gate: plain checks] --> N[Human memo<br/>approved or revise]
  N -->|only when earlier stages are resolved| Workflow
```

## What is in this repository
| | |
|---|---|
| `src/artefactum/optimization/drama_scorer.py` | the six metrics and the weighted score |
| `src/artefactum/optimization/game_optimizer.py` and `refiners/` | generate, score, critique, refine loop |
| `src/artefactum/gates.py` | stage gates and the approval ledger |
| `src/artefactum/core/` | Pydantic models for characters, clues, timeline, story |
| `src/artefactum/validation/` | cross-checks: names, references, clue coverage |
| `examples/lighthouse-letters.json` | a small invented game, used by the tests |
| `docs/METHOD.md` | the method, the metrics and their limits |

## Try it
```bash
pip install -e ".[dev]"
pytest
```
The 29 tests run offline. The language model is only used by the Polti metric, and the tests inject a fake judge. To score a game with the real judge:

```python
import json
from artefactum.optimization import DramaScorer

game = json.load(open("examples/lighthouse-letters.json"))
result = DramaScorer().score(game)      # needs GROQ_API_KEY for the polti metric
print(result["overall"], result["weaknesses"])
```

## Limits
- The metrics are proxies and their targets are design choices, explained in [docs/METHOD.md](docs/METHOD.md). A high score does not make a game fun.
- The enrichment pipeline, the rendering scripts, the database schema and the web portal where stages are approved are not part of this repository. This repository holds the parts that can be tested without a database or a model.
- No complete game and no game content is included, only a short invented example.

## License
MIT, see [LICENSE](LICENSE).

By Maria Luís Martins. More projects: [dominatedbycline.github.io](https://dominatedbycline.github.io) · [GitHub](https://github.com/marialu1) · [LinkedIn](https://www.linkedin.com/in/marialuismartins)

# Contributing

## Run the checks
```bash
pip install -r requirements.txt ruff==0.8.0
ruff check backend tests
python -m unittest discover tests -v
```

## Ground rules
1. **Every number in the README must come from a command in this repo** (`GET /api/benchmark/run`). Never hard-code a result.
2. A new detector or rule needs a test, and a benchmark case that could make it fail. The benchmark deliberately includes
   adversarial and hard-negative archetypes; do not remove a case because the system fails it, document it under *Known Limitations*.
3. Ground-truth labels in `backend/data/generator.py` are fixed at generation time and must not depend on system output.
4. The validator and stress tests are deterministic and must stay free of any model call.

## AI-assisted development
The v1.1 audit (commit `c12e5fe`: honest benchmark, detector and validator fixes, tamper-evident audit trail) was done with
an AI coding assistant (Claude Code) and is credited in the commit trailer. Earlier history may also include AI assistance:
[FILL: confirm which earlier commits, if any, were AI-assisted].

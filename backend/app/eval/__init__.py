"""Evaluator registry. To plug in the real eval:
  1. implement the Evaluator protocol (see base.py) in a new module here,
  2. add it to EVALUATORS below,
  3. set EVALUATOR=<name> in backend/.env,
  4. re-score past benchmarks from History ("Re-run eval") or POST /api/benchmarks/{id}/evaluate.
"""

from .base import EvalResult, Evaluator
from .placeholder import PlaceholderEvaluator

EVALUATORS: dict[str, type] = {
    "placeholder": PlaceholderEvaluator,
}


def get_evaluator(name: str) -> Evaluator:
    try:
        return EVALUATORS[name]()
    except KeyError:
        raise ValueError(f"Unknown EVALUATOR '{name}'. Known: {', '.join(EVALUATORS)}") from None


__all__ = ["EvalResult", "Evaluator", "get_evaluator", "EVALUATORS"]

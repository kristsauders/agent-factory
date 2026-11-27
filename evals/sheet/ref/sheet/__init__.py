"""Reference solution for the `sheet` eval. Never copied into a model's work dir (agentic_eval.py copies template/ only).

Used by scripts/verify_evals.py to prove the hidden tests are right: ref must pass 100%, template must fail most.
"""
from .engine import Sheet, col_to_num, num_to_col  # noqa: F401

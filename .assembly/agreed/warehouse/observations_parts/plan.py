"""Which blocks have to be loaded.

Moved here from warehouse/observations.py by FACTS-002.
Holds, unchanged: ASSIGNMENT_DIGEST, export_assignment, assignment_remapped, export_lookups, PROMOTIONS, QUALIFIERS,
PROMOTION_DIGEST, export_promotion, promotion_remapped, EXCLUDED_ROWS, model_digest, matches, plan.
"""

from pathlib import Path

MODELS = Path(__file__).resolve().parents[1] / "entity"

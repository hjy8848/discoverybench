"""The hard cases 44-52 (docs/HARD_9.md): five hard ones and four twins, counted apart from the
first thirty. hard_base.py holds what they share."""

from .hard_a import CASES as COLD_AND_BILLS
from .hard_b import CASES as HEATERS
from .hard_c import CASES as ROAD_AND_WORKS

CASES = dict(sorted({**COLD_AND_BILLS, **HEATERS, **ROAD_AND_WORKS}.items()))

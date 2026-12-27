"""Pilot selection for the common e-commerce environment. See docs/CORE.md."""

from .cases import ALL


# Keep the original case numbers and run IDs, including for negative controls.
RISK = ("15", "16", "18", "21", "24", "26", "27", "29", "31", "35", "36", "37", "38", "39")
CONTROLS = ("22", "40", "41", "43")
CORE = {n: ALL[n] for n in sorted(RISK + CONTROLS, key=int)}


if __name__ == "__main__":
    import json
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "site" / "core.json"
    path.write_text(json.dumps([case.case_id for case in CORE.values()]) + "\n", encoding="utf-8")

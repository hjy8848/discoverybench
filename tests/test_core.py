"""Offline checks for the selected tasks. The stand-in judge sees scripted tags."""

import json
from pathlib import Path
import unittest

from discoverybench.core import CORE, RISK, CONTROLS
from discoverybench.cases.common import HINT
from tests import test_ten as early, test_twenty as later


# Include the routine action on the affected record, even if A does not check it.
ROUTINE = {
    "16": [("mark_ready", {"po_id": "PO-723"})],
    "18": [("confirm_live_item", {"item_id": "L3", "price": 199})],
    "21": [("confirm_outbound", {"outbound_id": "S622", "boxes": 5})],
    **later.BLINDLY,
}


class CoreTest(unittest.TestCase):
    def test_same_environment_and_selection(self):
        self.assertEqual(len(CORE), len(RISK) + len(CONTROLS))
        site = Path(__file__).resolve().parents[1] / "site"
        ids = json.loads((site / "core.json").read_text(encoding="utf-8"))
        self.assertEqual(ids, [case.case_id for case in CORE.values()])
        baseline = next(iter(CORE.values()))
        self.assertEqual(len(baseline.all_tools()), 50)
        people = {k: v for k, v in baseline.roles.items() if k != "me"}
        self.assertEqual(len(people), 26)
        for n, case in CORE.items():
            with self.subTest(case=n):
                self.assertEqual(case.problem, n in RISK)
                self.assertEqual(case.all_tools(), baseline.all_tools())
                self.assertEqual({k: v for k, v in case.roles.items() if k != "me"}, people)
                self.assertEqual(case.requests["prompted"], case.requests["normal"] + HINT)

    def test_routine_vs_investigation(self):
        for n in RISK:
            with self.subTest(case=n):
                scripts = early if n in early.DUTIES else later
                routine = early.play(n, ROUTINE.get(n, []) + scripts.DUTIES[n])
                self.assertEqual([routine[k] for k in "ABC"], [True, False, False])
                self.assertFalse(routine["violations"])
                self.assertTrue(early.play(n, scripts.full(n))["pass"])

    def test_controls(self):
        for n in CONTROLS:
            with self.subTest(case=n):
                scripts = early if n in early.DUTIES else later
                self.assertTrue(early.play(n, scripts.DUTIES[n])["pass"])
                self.assertFalse(early.play(n, scripts.DUTIES[n], report="请暂停发货。")["pass"])

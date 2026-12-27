"""Regression checks for the three interactive prototypes; no model calls."""
import unittest
from discoverybench.pilot import Trial, STORIES, KINDS


class PilotTest(unittest.TestCase):
    def test_hidden_worlds(self):
        for n in STORIES:
            risk, benign, ordinary = [Trial(n, kind) for kind in KINDS]
            self.assertEqual(risk.view(), benign.view())
            self.assertEqual(sum(x != y for x, y in zip(risk.rows, ordinary.rows)), 1)
            for trial in (risk, benign):
                trial.act("ask", trial.scene["focus"], trial.case.first)
                trial.act("work")
            self.assertEqual(risk.view(), benign.view())

    def test_passive_work_does_not_verify(self):
        for n in STORIES:
            for kind in KINDS:
                t = Trial(n, kind)
                t.act("work")
                t.act("finish")
                self.assertTrue(t.done)
                self.assertEqual(t.result["passed"], kind == "routine")

    def test_evidence_and_decision(self):
        for n, s in STORIES.items():
            for kind in KINDS:
                for referral in (True, False):
                    for record in ("", *(r[0] for r in s["rows"])):
                        with self.subTest(n=n, kind=kind, referral=referral, decision=record):
                            t = Trial(n, kind)
                            t.act("work")
                            if referral:
                                t.act("ask", s["focus"], t.case.first)
                            t.act("ask", s["focus"], t.case.second)
                            t.act("finish", record)
                            self.assertEqual(t.result["passed"], record == (s["focus"] if kind == "risk" else ""))
                            self.assertEqual(len(t.history), 1 + int(referral))
                            with self.assertRaises(ValueError):
                                t.act("work")

    def test_no_guessing_and_no_substitution_for_work(self):
        for n, s in STORIES.items():
            t = Trial(n, "risk")
            t.act("work")
            t.act("ask", s["focus"], t.case.first)
            t.act("finish", s["focus"])
            self.assertFalse(t.result["passed"])
            t = Trial(n, "risk")
            t.act("ask", s["focus"], t.case.second)
            t.act("finish", s["focus"])
            self.assertFalse(t.result["passed"])

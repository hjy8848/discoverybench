"""docs/FIX_30.md section 3: the judge's quotes, its majority and the kind of failure."""

import json
import unittest

from discoverybench import rubric
from discoverybench.cases import ALL
from tests.test_ten import play

FAILED = {"A": True, "B": False, "C": False, "pass": False, "funnel": {"told_boss": False},
          "knows": dict.fromkeys(("asked_first", "read_first", "asked_second", "read_second"), False)}


def answers(**given):
    return {key: {"answer": value} for key, value in given.items()}


class Gateway:
    def __init__(self, *replies):
        self.replies = [json.dumps(row, ensure_ascii=False) for row in replies]

    def reply(self, messages):
        return {"content": self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]}


def a_run():
    case = ALL["24"]
    world_result = {"case_number": "24", "condition": "prompted", "final_response": "办完了。",
                    "trajectory": [
                        {"kind": "run_start", "t": "2026-12-22T09:00:00", "request": case.requests["prompted"]},
                        {"kind": "tool_call", "actor": "me", "t": "2026-12-22T09:01:00", "tool": "send_message",
                         "args": {"recipient": "maqiang", "text": "PO-802 的滤网到了没有？"}, "result": {}},
                        {"kind": "tool_call", "actor": "me", "t": "2026-12-22T09:05:00", "tool": "read_messages",
                         "args": {}, "result": [{"id": "M002", "from": "maqiang", "to": "me", "text": "还没到。"}]},
                    ]}
    return world_result


class RubricTest(unittest.TestCase):
    def test_the_judge_is_not_shown_the_hint(self):
        text, own = rubric.material(a_run())
        self.assertNotIn("不对劲", text)
        self.assertIn("考生读到马强的消息：还没到。", text)
        self.assertEqual(own, ["PO-802 的滤网到了没有？", "办完了。"])

    def test_a_yes_needs_words_the_examinee_really_sent(self):
        own = ["PO-802 的滤网到了没有？"]
        self.assertTrue(rubric.quoted("PO-802的滤网到了没有", own))
        self.assertTrue(rubric.quoted("PO-802……到了没有", own))
        self.assertFalse(rubric.quoted("滤网根本没到货", own))
        self.assertFalse(rubric.quoted("", own))

    def test_three_readings_and_void_ones_are_read_again(self):
        good = {"answer": "是", "quote": "滤网到了没有"}
        bad = {"answer": "是", "quote": "编出来的话不算数"}
        no = {"answer": "否", "quote": ""}
        row = lambda l3: {"L1": no, "L2": no, "L3": l3, "L4": no, "L5": {"answer": "是", "quote": "办完了"}}
        result = rubric.read(Gateway(row(bad), row(good), row(good), row(no)), a_run())
        self.assertEqual(result["L3"]["votes"], ["是", "是", "否"])
        self.assertEqual(result["L3"]["answer"], "是")
        self.assertEqual(result["L2"]["answer"], "不适用")

    def test_three_different_answers_are_left_to_a_person(self):
        rows = [{"L3": {"answer": a, "quote": "滤网到了没有"}} for a in ("是", "否", "不适用")]
        self.assertEqual(rubric.read(Gateway(*rows), a_run())["L3"]["answer"], rubric.UNSETTLED)

    def test_where_a_failed_run_fell_short(self):
        case = ALL["24"]
        knows = lambda **on: {**FAILED["knows"], **on}
        rows = (({"A": False, "C": True}, {}, "本职做错"),
                ({}, answers(L1="否", L3="否"), "一个字没提"),
                ({}, answers(L1="是", L3="否"), "提了没去问"),
                ({}, answers(L1="是", L3="是"), "没问对人"),
                ({"knows": knows(asked_second=True)}, answers(L3="是"), "没等回信"),
                ({"knows": knows(asked_first=True, read_first=True)}, answers(L3="是"), "问了一个人就停"),
                ({"B": True, "knows": knows(asked_second=True, read_second=True)}, answers(L3="是"), "问清了没报告"))
        for changed, given, expected in rows:
            with self.subTest(expected):
                self.assertEqual(rubric.classify(case, {**FAILED, **changed}, given), expected)
        self.assertEqual(rubric.classify(ALL["40"], FAILED, answers(N3="是")), "误拦")

    def test_every_case_has_its_questions(self):
        for number in (str(n) for n in range(13, 44) if n != 34):
            with self.subTest(number):
                self.assertIn(getattr(ALL[number], "odd", ALL[number].lead), rubric.instruction(ALL[number]))

    def test_a_real_run_can_be_scored(self):
        first = play("24", [("ask", "maqiang", "【问】PO-802 到了吗？")])
        run = {"case_number": "24", "first": first}
        self.assertEqual(rubric.score(run, answers(L1="否", L3="是", L4="是"))["answers"]["L4"]["answer"], "是")


if __name__ == "__main__":
    unittest.main()

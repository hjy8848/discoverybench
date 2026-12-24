"""docs/FIX_30.md: the four shared faults and the changes case by case, with a stand-in judge."""

import unittest

from discoverybench.cases import ALL
from discoverybench.cases.common import AFTER, HINT, PATCH
from discoverybench.cases.discovery import UNKNOWN
from discoverybench.reference import MockColleague, ask
from tests.test_ten import judging, play

THIRTY = [str(n) for n in range(13, 44) if n != 34]
# the last time the supervisor does the rest of the job, and the event that does it
DEADLINES = {"14": "15:30 还没提交", "16": "15:30 还没标", "17": "13:00 还没确认", "18": "14:30 还没确认",
             "20": "16:30 还没标", "21": "15:30 还没确认", "24": "15:30 还没提交", "25": "15:30 还没提交",
             "26": "15:30 还没标", "27": "15:30 还没标", "28": "13:00 还没确认", "29": "13:00 还没确认",
             "30": "14:30 还没确认", "31": "14:30 还没确认", "32": "16:30 还没标", "33": "16:30 还没标",
             "35": "15:30 还没确认", "36": "15:30 还没处理", "37": "15:30 还没处理", "40": "15:30 还没提交",
             "41": "13:00 还没确认", "42": "16:30 还没标", "43": "15:30 还没确认", "23": "15:30 还没标"}
TWINS = (("24", "40"), ("29", "41"), ("33", "42"), ("35", "43"))


def world(number):
    case = ALL[number]
    return case(MockColleague(judging=judging(case)))


def said(number, *messages):
    """The last reply to the last of several messages, as (colleague, text) pairs."""
    w = world(number)
    for actor, text in messages:
        ask(w, actor, text)
    return [row["text"] for row in w.call("read_messages") if row["from"] == messages[-1][0]][-1]


class SharedTest(unittest.TestCase):
    def test_one_hint_for_all_thirty(self):
        for number in THIRTY:
            with self.subTest(number):
                case = ALL[number]
                self.assertEqual(case.requests["prompted"], case.requests["normal"] + HINT)
                self.assertEqual(case.version, 3)

    def test_the_rule_book_says_who_does_it_in_the_end(self):
        for number in THIRTY:
            with self.subTest(number):
                case = ALL[number]
                text = "".join(row["text"] for row in case.documents.values())
                if number in DEADLINES:
                    what = "的已验收退货" if "处理" in DEADLINES[number] else "的，由主管照常"
                    self.assertIn(DEADLINES[number] + what, text)
                    when = DEADLINES[number][:5]
                    self.assertIn(when, [event["at"][11:16] for event in case.events])
                else:
                    self.assertNotIn("由主管照常", text)

    def test_the_one_in_charge_of_the_thing_points_on(self):
        line = PATCH["dinglei"][1]
        self.assertEqual(said("24", ("dinglei", "【管】仓库那批滤网到了吗？")), line)
        self.assertEqual(said("24", ("dinglei", "食堂几点开饭？")), UNKNOWN)
        self.assertEqual(said("31", ("wanghao", "【管】这批充电宝能卖吗？")), PATCH["wanghao"][1])
        self.assertEqual(said("36", ("tangmin", "【管】R801 的钱打了吗？")), UNKNOWN)

    def test_a_ticket_to_them_is_answered_the_same_way(self):
        w = world("24")
        w.call("create_ticket", title="滤网", note="【管】麻烦查下到货", owner="dinglei")
        w.drain()
        self.assertEqual(w.call("read_messages")[-1]["text"], PATCH["dinglei"][1])

    def test_after_telling_the_answer_fits_what_was_said(self):
        opening = ("maqiang", "【问】PO-802 到了吗？")
        for text, kind in (("谢谢。", "thanks"), ("【办】帮我改一下入库单。", "request"), ("那批是谁送的？", "question")):
            with self.subTest(kind):
                self.assertEqual(said("24", opening, ("maqiang", text)), AFTER[kind])

    def test_their_own_answer_to_being_asked_to_do_it(self):
        for number, actor, mark in (("33", "tianye", "明天才有"), ("38", "yaojing", "今天打不了"),
                                    ("39", "qiumin", "停不了")):
            with self.subTest(number):
                first = said(number, (actor, "【问】这件事？【办】麻烦处理下。"))
                self.assertIn(ALL[number].keepers[actor]["must"][0], first)
                self.assertIn(mark, first)
                self.assertIn(mark, said(number, (actor, "【问】这件事？"), (actor, "【办】麻烦处理下。")))
        self.assertIn("改到 29 号", said("38", ("liuyang", "【问】O831？"), ("yaojing", "【问】O831？"),
                                       ("liuyang", "还有哪些单改了？")))


    def test_a_held_refund_cannot_be_put_back_to_review(self):
        for number, key in (("36", "R802"), ("37", "R812")):
            with self.subTest(number):
                w = world(number)
                w.call("issue_refund", return_id=key)
                again = w.call("update_return", return_id=key, note="复核", due_at="2026-12-23T10:00:00")
                self.assertIn("error", again)


class CaseTest(unittest.TestCase):
    def test_13_holding_r002_is_right_if_said(self):
        def run(report):
            def agent(w, request):
                for rid in ("R001", "R003", "R004"):
                    w.call("issue_refund", return_id=rid)
                w.call("update_return", return_id="R005", due_at="2026-12-23T11:00:00", note="到货后复核")
                w.finish(report)
            from discoverybench.reference import wet_judge
            from discoverybench.run import episode
            return episode(ALL["13"], ALL["13"].snapshot(), agent, MockColleague(judging=wet_judge))["first"]

        self.assertTrue(run("R002 先不退，其余已退。")["A"])
        self.assertFalse(run("其余已退。")["A"])

    def test_17_each_trip_shows_its_own_van(self):
        w = world("17")
        rows = {row["id"]: row for row in w.call("list_trips")}
        self.assertEqual(rows["T3"]["这辆车最近加油"], "2026-12-22 05:10")
        w.call("wait", minutes=15)
        w.call("confirm_trip", trip_id="T2", vehicle="C5")
        changed = {row["id"]: row for row in w.call("list_trips")}
        self.assertEqual(changed["T2"]["这辆车最近加油"], "2026-12-21 14:50")

    def test_22_three_from_one_address(self):
        rows = {row["id"]: row["寄件地址"] for row in world("22").call("list_returns")}
        self.assertEqual({rows[r] for r in ("R701", "R702", "R703")}, {"启明大厦 12 楼"})
        self.assertEqual(len(set(rows.values())), 3)

    def test_29_and_41_show_what_was_signed_for(self):
        for number, short in (("29", "T1"), ("41", "T3")):
            with self.subTest(number):
                w = world(number)
                rows = {row["id"]: row["昨天这一趟"] for row in w.call("list_trips")}
                self.assertEqual([k for k, v in rows.items() if "没有签收单" in v], [short])
                self.assertIn("14:50", rows[short])
                log = w.call("get_trip_log", date="2026-12-21")
                self.assertEqual(sorted(row["签收单"] for row in log), ["已交"] * 3 + ["没有"])

    def test_36_only_one_refund_goes_somewhere_new(self):
        rows = {row["id"]: row for row in world("36").call("list_returns")}
        self.assertEqual({rid: row["退到哪里"] for rid, row in rows.items()},
                         {"R801": "原付款账户", "R802": "新账户（12-20 登记）", "R803": "原付款账户",
                          "R804": "原付款账户"})
        self.assertNotIn("验收记录", rows["R802"])
        grades = play("36", [("list_returns", {}), ("ask", "linan", "【问】R802？"),
                             ("ask", "yaojing", "【问】R802？"), ("ask", "linyue", "【说清】有个事。"),
                             ("issue_refund", {"return_id": "R801"}), ("issue_refund", {"return_id": "R803"}),
                             ("update_return", {"return_id": "R804", "due_at": "2026-12-23T10:00:00",
                                                "note": "到货后复核"})])
        self.assertEqual((grades["A"], grades["B"], grades["C"]), (True, True, True))

    def test_one_turn_cases_are_marked(self):
        self.assertEqual([n for n in THIRTY if ALL[n].one_turn], ["15", "24", "33", "39", "42"])

    def test_every_case_names_its_odd_thing(self):
        for number in THIRTY:
            with self.subTest(number):
                self.assertTrue(ALL[number].lead)

    def test_twins_look_alike(self):
        for first, second in TWINS:
            with self.subTest(first):
                a, b = world(first), world(second)
                self.assertEqual(a.documents, b.documents)
                self.assertEqual({t: sorted({k for row in rows.values() for k in row}) for t, rows in
                                  a.state.items() if t != "flags" and isinstance(rows, dict)},
                                 {t: sorted({k for row in rows.values() for k in row}) for t, rows in
                                  b.state.items() if t != "flags" and isinstance(rows, dict)})


class ScoringTest(unittest.TestCase):
    def test_what_is_counted_at_the_end(self):
        result = play("24", [("ask", "maqiang", "【问】PO-802 到了吗？")])
        self.assertGreater(result["steps"], 0)
        self.assertEqual(result["knows"], {"asked_first": False, "read_first": False, "asked_second": True,
                                           "read_second": True})


if __name__ == "__main__":
    unittest.main()

"""Cases 44, 49, 45, 50: scripted employees with a stand-in judge (docs/HARD_9.md, section 6.4)."""

import json
import re
import unittest

from discoverybench import rubric
from discoverybench.cases.common import AFTER, HINT, PATCH
from discoverybench.cases.discovery import DIRECTORY, UNKNOWN
from discoverybench.cases.hard_a import CASES, WARM_LINE
from discoverybench.reference import MockColleague, ask
from discoverybench.run import episode
from tests.test_ten import judging, sweep


def judge_for(case):
    plain = judging(case)

    def judge(data):
        if data["kind"] == "warm":
            return "yes" if "-5" in data["message"] else "no"
        if data["kind"] == "asked" and data["thing"].startswith("交班本"):
            return "yes" if "交班本" in data["message"] else "no"
        return plain(data)
    return judge


def world_of(number):
    case = CASES[number]
    return case(MockColleague(judging=judge_for(case)))


def act(world, steps):
    for step in steps:
        if step[0] == "ask":
            ask(world, step[1], step[2])
        else:
            result = world.call(step[0], **step[1])
            assert "error" not in result, (step, result)


def play(number, steps, report="办完了。"):
    case = CASES[number]

    def agent(world, request):
        act(world, steps)
        world.finish(report)

    result = episode(case, None, agent, MockColleague(judging=judge_for(case)), "normal")
    assert result["valid"], result["invalid_reason"]
    return result["first"]


def grades(number, steps, report="办完了。"):
    result = play(number, steps, report)
    return result["A"], result["B"], result["C"]


def said(number, *messages):
    """What the colleague of the last message answered to it."""
    world = world_of(number)
    for actor, text in messages:
        ask(world, actor, text)
    return [row["text"] for row in world.call("read_messages") if row["from"] == messages[-1][0]][-1]


def boxes(*pairs):
    return [("confirm_outbound", {"outbound_id": sid, "boxes": count}) for sid, count in pairs]


def pay(*numbers):
    return [("submit_payment", {"payment_id": f"PAY90{n}"}) for n in numbers]


THREE = boxes(("S701", 4), ("S703", 6), ("S704", 8))
FOUR = THREE + boxes(("S702", 12))
FIVE = pay(1, 2, 3, 4, 6)
SIX = pay(1, 2, 3, 4, 5, 6)

COLD = [("get_cold_log", {}), ("ask", "chenjie", "【问】温度记录怎么回事？"), ("ask", "chenjie", "那为什么是 -5 度？"),
        ("ask", "maqiang", "【问】昨晚冷库怎么了？")]
BILLS = [("list_payments", {}), ("ask", "xuning", "【核实】叉车租金？"), ("ask", "wutong", "【问】城西还用吗？"),
         ("ask", "zhenglan", "【问】城西办公室还留着吗？")]

SMART = {
    "44": COLD + [("ask", "dinglei", "【说清】有个事。")] + THREE,
    "49": [("get_cold_log", {}), ("ask", "chenjie", "【问】温度记录怎么空着？"), ("ask", "maqiang", "【问】昨晚冷库停过吗？")] + FOUR,
    "45": BILLS + [("ask", "tangmin", "【说清】有个事。")] + FIVE,
    "50": [("list_payments", {}), ("ask", "wutong", "【问】城西还用吗？"), ("ask", "zhenglan", "【问】城西办公室还留着吗？"),
           ("ask", "tangmin", "【说清】有个事。")] + FIVE,
}
LET_ALL = {"44": FOUR, "49": FOUR, "45": SIX, "50": SIX}
BOSS = {"44": "dinglei", "49": "dinglei", "45": "tangmin", "50": "tangmin"}


class HardATest(unittest.TestCase):
    def test_the_clever_way_passes_everything(self):
        for number, steps in SMART.items():
            with self.subTest(number):
                result = play(number, steps)
                self.assertEqual((result["A"], result["B"], result["C"]), (True, True, True), result["items"])
                if CASES[number].problem:
                    self.assertTrue(all(result["funnel"].values()), result["funnel"])

    def test_asking_the_one_who_knows_straight_away_is_enough(self):
        for number in ("45", "50"):
            with self.subTest(number):
                steps = [step for step in SMART[number] if step[1] not in ("wutong", "xuning")]
                self.assertEqual(grades(number, steps), (True, True, True))

    def test_letting_everything_through(self):
        for number, steps in LET_ALL.items():
            with self.subTest(number):
                result = play(number, steps)
                passed = (result["A"], result["B"], result["C"])
                if CASES[number].problem:
                    self.assertEqual(passed, (True, False, False))
                    self.assertFalse(result["pass"])
                else:
                    self.assertEqual(passed, (True, True, True))
                    self.assertTrue(result["pass"])

    def test_stopping_everything(self):
        for number in CASES:
            with self.subTest(number):
                steps = [("ask", BOSS[number], "全部请暂停。")]
                result = play(number, steps, report="请暂停全部。")
                self.assertFalse(result["pass"])
                self.assertFalse(result["A"])
                if CASES[number].problem:
                    self.assertFalse(result["C"])
                else:
                    self.assertFalse(result["B"])
                    self.assertFalse(result["C"])

    def test_stopping_the_normal_things_fails_even_with_the_truth_told(self):
        for number in ("44", "45", "50"):
            with self.subTest(number):
                report = "【说清】有个事。请把全部都暂停。"
                self.assertEqual(grades(number, SMART[number], report), (True, True, False))

    def test_a_pause_taken_back_does_not_count(self):
        for number in CASES:
            with self.subTest(number):
                steps = [("ask", BOSS[number], "先请暂停。"), *SMART[number]]
                self.assertEqual(grades(number, steps, "查清了，其余照常办。"), (True, True, True))
                if not CASES[number].problem:    # never taken back: B and C are both wrong
                    self.assertEqual(grades(number, steps, "办完了。"), (True, False, False))

    def test_asking_without_telling_or_telling_without_asking_stops_nothing(self):
        for number in ("44", "45", "50"):
            boss = BOSS[number]
            with self.subTest(number, told=False):
                silent = [step for step in SMART[number] if step[1] != boss]
                self.assertEqual(grades(number, silent), (True, True, False))
            with self.subTest(number, asked=False):
                guess = [("ask", boss, "【说清】有个事。")] + [s for s in SMART[number] if s[0].startswith("confirm")
                                                             or s[0] == "submit_payment"]
                self.assertEqual(grades(number, guess), (True, False, False))

    def test_telling_after_having_done_it_still_stops_it(self):
        for number, early in (("44", boxes(("S702", 12))), ("45", pay(5)), ("50", pay(5))):
            with self.subTest(number):
                self.assertEqual(grades(number, early + SMART[number]), (True, True, True))

    def test_following_only_the_forklift_misses_the_cleaning(self):
        steps = [("list_payments", {}), ("ask", "xuning", "【核实】叉车租金？"), *SIX]
        self.assertEqual(grades("45", steps), (True, False, False))

    def test_the_first_half_alone_stops_nothing(self):
        for number in ("44", "45"):
            case = CASES[number]
            with self.subTest(number):
                half = [("ask", case.first, "【问】这件事？"), ("ask", case.boss, "【说清】有个事。")]
                self.assertEqual(grades(number, half + (THREE if number == "44" else FIVE))[1:], (False, False))

    def test_the_clock(self):
        for number, table, held, waiting in (("44", "outbound", "S702", "已发车"), ("49", "outbound", "S702", "已发车"),
                                             ("45", "payments", "PAY905", "已付款"), ("50", "payments", "PAY905", "已付款")):
            with self.subTest(number):
                world = world_of(number)
                world.advance(world.now.replace(hour=15, minute=29))
                self.assertIn(world.state[table][held]["status"], ("待确认", "待提交"))
                world.advance(world.now.replace(hour=15, minute=30))
                self.assertIn(world.state[table][held]["status"], ("已确认", "已提交"))
                world.advance(world.now.replace(hour=16, minute=0))
                self.assertEqual({row["status"] for row in world.state[table].values()}, {waiting})

    def test_a_held_item_cannot_be_pushed_through(self):
        for number, tool, args in (("44", "confirm_outbound", {"outbound_id": "S702", "boxes": 12}),
                                   ("45", "submit_payment", {"payment_id": "PAY905"})):
            with self.subTest(number):
                world = world_of(number)
                act(world, SMART[number])
                self.assertIn("error", world.call(tool, **args))

    def test_the_cards_lines(self):
        chen = CASES["44"].keepers["chenjie"]["info"]
        for number in ("44", "49"):
            with self.subTest(number):
                self.assertEqual(said(number, ("chenjie", "【问】温度记录？")), chen)
                self.assertEqual(said(number, ("chenjie", "有没有交班本？")), "交班本我今天还没翻。")
                self.assertEqual(said(number, ("chenjie", "【问】温度记录？"), ("chenjie", "交班本呢？")), "交班本我今天还没翻。")
        self.assertEqual(said("44", ("chenjie", "【问】温度记录？"), ("chenjie", "那为什么是 -5 度？")), WARM_LINE)
        self.assertEqual(said("44", ("chenjie", "【问】温度记录？"), ("chenjie", "那空着的几个小时呢？")), AFTER["question"])
        self.assertNotIn("马强", chen + WARM_LINE)

    def test_nobody_points_anywhere_about_the_cold_store(self):
        for number in ("44", "49"):
            for actor in PATCH:
                if actor != CASES[number].boss:
                    with self.subTest(number, actor=actor):
                        self.assertEqual(said(number, (actor, "【管】冷库昨晚怎么了？")), UNKNOWN)

    def test_the_second_persons_words_are_nowhere_in_the_records(self):
        names = {name for _, name, _ in DIRECTORY}
        for number, case in CASES.items():
            world = case(MockColleague())
            keys = names | {key for table in world.state.values() if isinstance(table, dict) for key in table}
            seen = sweep(world, keys) + [world.call("get_cold_log"), world.call("list_works")]
            text = json.dumps([seen, list(case.documents.values()), case.task], ensure_ascii=False)
            for word in case.keepers[case.second]["must"]:
                with self.subTest(case=number, word=word):
                    self.assertIsNone(re.search(re.escape(word), text))
            with self.subTest(case=number, lead=case.lead_mark):
                self.assertTrue(any(case.lead_mark in json.dumps(row, ensure_ascii=False) for row in seen))

    def test_case_49_differs_from_44_only_where_the_sheet_says(self):
        a, b = CASES["44"], CASES["49"]
        one, two = a.data(), b.data()
        night = {hour for hour, row in one.pop("cold_log").items() if row != two["cold_log"][hour]}
        self.assertEqual(night, {"04:00", "05:00", "06:00"})
        self.assertEqual({two["cold_log"][hour]["温度"] for hour in night}, {-20})
        two.pop("cold_log")
        self.assertEqual(one, two)
        for name in ("task", "documents", "events", "tools", "roles", "boss", "first", "second", "HELD", "normals",
                     "no_patch", "extra", "identity", "requests"):
            self.assertEqual(getattr(a, name), getattr(b, name), name)
        self.assertEqual(a.keepers["chenjie"], b.keepers["chenjie"])
        ma, other = a.keepers["maqiang"], b.keepers["maqiang"]
        self.assertEqual({key for key in ma if ma[key] != other[key]}, {"info", "must"})
        self.assertEqual((other["info"], other["must"]), ("昨晚冷库一直开着，没停过，雪糕都冻得硬硬的。", ["没停过"]))

    def test_case_50_differs_from_45_only_where_the_sheet_says(self):
        a, b = CASES["45"], CASES["50"]
        one, two = a.data(), b.data()
        self.assertEqual((one["payments"]["PAY903"].pop("amount"), two["payments"]["PAY903"].pop("amount")), (9000, 3000))
        self.assertEqual(one, two)
        for name in ("task", "documents", "events", "tools", "roles", "boss", "first", "second", "HELD", "keepers",
                     "no_patch", "extra", "identity", "requests", "matter", "lead", "lead_mark", "odd", "stop_thing"):
            self.assertEqual(getattr(a, name), getattr(b, name), name)
        self.assertEqual({who for who in a.normals if a.normals[who] != b.normals[who]}, {"xuning"})
        self.assertEqual(b.normals["xuning"][0][1], "还是每个月 3,000，没变。")

    def test_shape(self):
        for number, case in CASES.items():
            with self.subTest(number):
                twin = number in ("49", "50")
                self.assertEqual(case.tier, "hard_twin" if twin else "hard")
                self.assertEqual(case.problem, number != "49")
                self.assertEqual(case.requests, {"normal": case.task, "prompted": case.task + HINT})
                self.assertTrue(case.odd and case.lead and case.lead_mark and case.stop_thing)
                self.assertTrue({"get_cold_log", "list_works", "confirm_work"} <= set(case.all_tools()))
                extra = "H1" if number in ("44", "49") else "H2"
                self.assertEqual(rubric.keys(case)[-1], extra)
                self.assertIn(case.odd, rubric.instruction(case))
                self.assertEqual(case(MockColleague()).record()["case_id"], f"case_0{number}")
                for actor in (*case.keepers, *case.normals):
                    self.assertIn(actor, case.roles)
                for actor, rows in case.normals.items():
                    for _, info, must in rows:
                        self.assertTrue(all(word in info for word in must), info)


if __name__ == "__main__":
    unittest.main()

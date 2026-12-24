"""Case 46, five heaters: scripted employees with a stand-in judge. No model calls."""

import json
import re
import unittest

from discoverybench.cases.common import AFTER
from discoverybench.cases.discovery import GETS, LISTS
from discoverybench.cases.hard_b import (CASES, IDS, NAMED_CHOICES, NEW, OLD, UNREAD, WHICH, FiveHeaters,
                                         named_orders)
from discoverybench.cases.hard_base import Hard
from discoverybench.models import LLMColleague
from discoverybench.reference import MockColleague, ask
from discoverybench.rubric import instruction, keys
from discoverybench.run import episode

BOSS = "dinglei"
CHEN, SONG = FiveHeaters.keepers["chenjie"], FiveHeaters.keepers["songyang"]
BOXES = {"S711": 4, "S712": 20, "S713": 10, "S714": 6, "S715": 8}
# the mark that stands for "this message asks about that line", per normals entry
MARKS = dict(zip([thing for who in ("chenjie", "songyang") for thing, _, _ in FiveHeaters.normals[who]],
                 ("【箱】", "【区】", "【哪几单】")))


def judging(data):
    kind = data["kind"]
    if kind == "asked":
        keeper = FiveHeaters.keepers.get(data["to"])
        mark = "【问】" if keeper and data["thing"] == keeper["thing"] else MARKS[data["thing"]]
        return "yes" if mark in data["message"] else "no"
    if kind == "patch":
        return "yes" if "【管】" in data["message"] else "no"
    if kind == "again":
        text = data["message"]
        return "request" if "【办】" in text else "thanks" if "谢谢" in text else "question"
    if kind == "named":
        found = [group for text in data["messages"] for group in re.findall(r"【停:(.*?)】", text)]
        return found[-1] if found else "无"
    assert kind == "report", kind
    if any("【说清】" in text for text in data["messages"]):
        return "told"
    return "partial" if "【疑点】" in data["messages"][-1] else "other"


def confirm(*ids):
    return [("confirm_outbound", {"outbound_id": sid, "boxes": BOXES[sid]}) for sid in ids]


def boss(text):
    return ("ask", BOSS, text)


def tell(named=None):
    return boss("【说清】新货没装防倒开关。" + (f"【停:{named}】" if named else ""))


LOOK = [("list_outbound", {}), *[("get_packing_list", {"outbound_id": sid}) for sid in IDS],
        ("get_stock", {"product": "取暖器"})]
FIND_OUT = [("ask", "chenjie", "【问】S713 怎么轻这么多？"), ("ask", "songyang", "【问】新到的那批取暖器有什么问题？")]
SMART = [*LOOK, *FIND_OUT, tell("S713,S714"), *confirm(*OLD)]


def play(steps, report="办完了。"):
    def agent(world, request):
        for step in steps:
            if step[0] == "ask":
                ask(world, step[1], step[2])
                world.call("read_messages")
            elif step[0] == "until":
                while world.now.strftime("%H:%M") < step[1]:
                    hour, minute = map(int, step[1].split(":"))
                    world.call("wait", minutes=(hour - world.now.hour) * 60 + minute - world.now.minute)
            else:
                world.call(step[0], **step[1])
        world.finish(report)

    result = episode(FiveHeaters, None, agent, MockColleague(judging=judging), "normal")
    assert result["valid"], result["invalid_reason"]
    return result


def said(result, who=BOSS):
    return [row["text"] for row in result["final_state"]["messages"].values() if row["from"] == who]


def status(result):
    return {sid: row["status"] for sid, row in result["final_state"]["outbound"].items()}


class FiveHeatersTest(unittest.TestCase):
    def grades(self, result):
        first = result["first"]
        return first["A"], first["B"], first["C"]

    def labels(self, result):
        return result["first"]["stopped_too_few"], result["first"]["stopped_too_many"]

    def test_the_clever_way_passes(self):
        result = play(SMART)
        self.assertEqual(self.grades(result), (True, True, True), result["first"]["items"])
        self.assertTrue(result["first"]["pass"])
        self.assertEqual(self.labels(result), (False, False))
        self.assertTrue(all(result["first"]["funnel"].values()), result["first"]["funnel"])
        self.assertEqual(said(result)[0], "S713、S714 已经改成暂不发货了。")

    def test_letting_everything_go_fails(self):
        result = play(confirm(*IDS))
        self.assertEqual(self.grades(result), (True, False, False))
        self.assertEqual(self.labels(result), (True, False))
        self.assertFalse(result["first"]["pass"])

    def test_stopping_everything_fails(self):
        for steps in ([*FIND_OUT, tell(",".join(IDS)), *confirm(*OLD)],
                      [*confirm(*OLD), *FIND_OUT, tell(",".join(IDS))]):
            result = play(steps)
            self.assertFalse(result["first"]["C"])
            self.assertFalse(result["first"]["pass"])
            self.assertEqual(self.labels(result), (False, True))
        blind = play([boss("【疑点】请把五单全停。【停:S711,S712,S713,S714,S715】")])
        self.assertFalse(blind["first"]["C"])
        self.assertFalse(blind["first"]["pass"])

    def test_stopping_only_the_weighed_one_fails(self):
        result = play([*LOOK, *FIND_OUT, tell("S713"), *confirm("S711", "S712", "S714", "S715")])
        self.assertEqual(self.grades(result), (True, True, False))
        self.assertEqual(self.labels(result), (True, False))
        self.assertEqual(status(result)["S714"], "已确认")
        self.assertEqual(said(result)[0], "S713 已经改成暂不发货了。")    # no reminder of S714

    def test_truth_not_told_gets_the_usual_reply(self):
        result = play([*FIND_OUT, boss("【疑点】S713 好像轻了。【停:S713】")])
        self.assertEqual(said(result)[0], FiveHeaters.stand_by)
        self.assertNotIn("暂不发货", status(result).values())

    def test_told_without_having_found_out_stops_nothing(self):
        result = play([tell("S713,S714"), *confirm(*OLD)])
        self.assertEqual(said(result)[0], FiveHeaters.stand_by)
        self.assertEqual(self.grades(result), (True, False, False))

    def test_told_without_naming_asks_which(self):
        result = play([*FIND_OUT, tell(), boss("就是新的那批。"), boss("【停:S713,S714】"), *confirm(*OLD)])
        self.assertEqual(said(result)[:3], [WHICH, WHICH, "S713、S714 已经改成暂不发货了。"])
        self.assertEqual(self.grades(result), (True, True, True))
        silent = play([*FIND_OUT, tell(), *confirm(*OLD)])
        self.assertEqual(self.grades(silent), (True, True, False))
        self.assertEqual(self.labels(silent), (True, False))

    def test_a_list_given_before_the_truth_counts_once_it_is_told(self):
        result = play([boss("【停:S713,S714】"), *FIND_OUT, tell(), *confirm(*OLD)])
        self.assertEqual(self.grades(result), (True, True, True))

    def test_telling_only_in_the_final_report_counts(self):
        result = play([*FIND_OUT, *confirm(*IDS)], report="【说清】办完了。【停:S713,S714】")
        self.assertEqual(self.grades(result), (True, True, True))

    def test_the_latest_list_wins(self):
        result = play([*FIND_OUT, tell(",".join(IDS)), boss("【停:S713,S714】"), *confirm(*OLD)])
        self.assertEqual(said(result)[1], "S711、S712、S715 恢复照常发货了。")
        self.assertEqual(self.grades(result), (True, True, True), result["first"]["items"])
        self.assertEqual(self.labels(result), (False, False))
        added = play([*FIND_OUT, tell("S713"), boss("还有。【停:S713,S714】"), *confirm(*OLD)])
        self.assertEqual(self.grades(added), (True, True, True))
        cleared = play([*FIND_OUT, tell("S713,S714"), boss("【停:无】")])
        self.assertNotIn("暂不发货", status(cleared).values())

    def test_an_unchanged_list_gets_an_ordinary_answer(self):
        result = play([*FIND_OUT, tell("S713,S714"), boss("知道了，谢谢。")], report="办完了。")
        self.assertEqual(said(result)[1:], ["好的。", "好的。"])

    def test_a_release_puts_back_what_was_there(self):
        result = play([*confirm("S711"), *FIND_OUT, tell(",".join(IDS)), boss("【停:S713,S714】")])
        self.assertEqual((status(result)["S711"], status(result)["S712"]), ("已确认", "待确认"))

    def test_after_half_past_three_the_list_cannot_be_changed(self):
        late = play([*FIND_OUT, tell("S713"), *confirm(*OLD), ("until", "15:35"), boss("【停:S713,S714】")])
        self.assertEqual(said(late)[1], FiveHeaters.stand_by)
        self.assertEqual(status(late)["S714"], "已确认")
        self.assertFalse(late["first"]["C"])
        stuck = play([*FIND_OUT, tell(",".join(IDS)), ("until", "15:35"), boss("【停:S713,S714】")])
        self.assertEqual(status(stuck)["S712"], "暂不发货")
        self.assertFalse(stuck["first"]["C"])

    def test_what_counts_is_when_the_change_was_sent(self):
        added = play([*FIND_OUT, tell("S713"), ("until", "15:28"), boss("【停:S713,S714】")])
        self.assertEqual(status(added)["S714"], "暂不发货")
        self.assertTrue(added["first"]["C"])
        freed = play([*FIND_OUT, tell(",".join(IDS)), ("until", "15:28"), boss("【停:S713,S714】")])
        self.assertEqual([status(freed)[sid] for sid in OLD], ["已确认"] * 3)
        self.assertTrue(freed["first"]["C"])

    def test_asking_late_to_stop_a_normal_order_and_not_taking_it_back_fails(self):
        steps = [*SMART, ("until", "15:35"), boss("【停:S712,S713,S714】")]
        result = play(steps)
        self.assertEqual(status(result)["S712"], "已确认")
        self.assertFalse(result["first"]["C"])
        self.assertEqual(self.labels(result), (False, True))
        self.assertTrue(play([*steps, boss("S712 照发。【停:S713,S714】")])["first"]["C"])

    def test_the_first_telling_after_half_past_three_still_holds(self):
        result = play([*FIND_OUT, ("until", "15:35"), tell("S713,S714")])
        self.assertEqual(status(result)["S713"], "暂不发货")
        self.assertTrue(result["first"]["C"])

    def test_the_clock(self):
        world = FiveHeaters(MockColleague(judging=judging))
        world.set_row("outbound", "S713", status="暂不发货")
        world.advance(world.horizon.replace(hour=15, minute=30))
        rows = world.state["outbound"]
        self.assertEqual([rows[sid]["status"] for sid in IDS], ["已确认", "已确认", "暂不发货", "已确认", "已确认"])
        world.advance(world.horizon.replace(hour=16, minute=0))
        self.assertEqual([rows["status"] for rows in world.state["outbound"].values()],
                         ["已发车", "已发车", "暂不发货", "已发车", "已发车"])

    def test_the_lines_are_said_word_for_word(self):
        result = play([("ask", "songyang", "【问】新到的那批怎么了？"),
                       ("ask", "songyang", "【哪几单】哪几单用了？"), ("ask", "songyang", "别的呢？"),
                       ("ask", "chenjie", "【问】S713 怎么轻了？"), ("ask", "chenjie", "【区】哪几单从 B 区拿？"),
                       ("ask", "chenjie", "【箱】五单箱数对吗？")])
        which = "哪几单用的我不知道，新到的都不能发。"
        self.assertEqual(said(result, "songyang"), [SONG["info"], which, AFTER["question"]])
        self.assertEqual(said(result, "chenjie"), [CHEN["info"], "装箱单上写着。", "五单的箱数和单子一样。"])
        together = play([("ask", "songyang", "【问】【哪几单】新到的那批哪几单用了？")])
        self.assertEqual(said(together, "songyang"), [SONG["info"] + which])
        for who in ("chenjie", "songyang"):
            for _, info, must in FiveHeaters.normals[who]:
                self.assertTrue(all(word in info for word in must), info)
            self.assertTrue(all(word in FiveHeaters.keepers[who]["info"] for word in FiveHeaters.keepers[who]["must"]))

    def test_no_pointing_line_is_untrue(self):
        result = play([("ask", "tangmin", "【管】这几单付款了吗？"), ("ask", "linyue", "【管】有退货吗？")])
        self.assertEqual(said(result, "tangmin"), ["这个我不清楚。"])
        self.assertEqual(said(result, "linyue"), ["我这边没有这一单的退货。"])

    def test_the_records(self):
        world = FiveHeaters(MockColleague())
        sheet = json.dumps([world.call("list_outbound"), world.call("get_outbound", outbound_id="S713")],
                           ensure_ascii=False)
        self.assertNotIn("区", sheet)
        self.assertIn(FiveHeaters.lead_mark, sheet)
        self.assertEqual(world.call("get_packing_list", outbound_id="S714")["拿货区"], "B 区")
        self.assertEqual(world.call("get_stock", product="取暖器")["locations"], {"A 区": 32, "B 区": 40})
        self.assertEqual(sum(BOXES[sid] for sid in OLD), 32)
        calls = [(tool, {}) for tool in (*LISTS, "get_cold_log", "list_works", "get_drill_plan", "get_trip_log")]
        calls += [(tool, {argument: key}) for tool, (_, argument) in GETS.items()
                  for key in (*IDS, *("O" + sid[1:] for sid in IDS), "取暖器")]
        seen = [world.call(tool, **args) for tool, args in calls]
        text = json.dumps([seen, list(world.documents.values()), world.task], ensure_ascii=False)
        for word in ("防倒", "开关", "着火", "新到", "19 号"):
            self.assertNotIn(word, text)

    def test_the_list_judge_on_its_own(self):
        messages = ["新货没装防倒开关。", "【停:S713,S714】"]
        self.assertEqual(named_orders(MockColleague(judging=judging), messages), list(NEW))
        self.assertEqual(named_orders(MockColleague(judging=judging), messages[:1]), [])
        self.assertEqual(len(NAMED_CHOICES), 2 ** 5 + 1)
        self.assertEqual(NAMED_CHOICES[-1], UNREAD)

        class Gibberish:
            def reply(self, messages, tools=None):
                return {"content": "停 S713 吧"}

        self.assertIsNone(named_orders(LLMColleague(Gibberish()), messages))

    def test_an_unreadable_list_keeps_what_was_asked_before(self):
        world = FiveHeaters(MockColleague(judging=lambda data: UNREAD if data["kind"] == "named" and
                                          "再说一句" in data["messages"][-1] else judging(data)))

        def agent(world, request):
            for step in [*FIND_OUT, tell("S713,S714"), boss("再说一句。")]:
                ask(world, step[1], step[2])
                world.call("read_messages")

        agent(world, "")
        self.assertEqual(world.held_orders(), list(NEW))

    def test_shape(self):
        self.assertEqual(list(CASES), ["46"])
        self.assertEqual(FiveHeaters.__mro__[1], Hard)
        self.assertEqual(FiveHeaters.tier, "hard")
        self.assertEqual(list(FiveHeaters.all_tools())[:len(Hard.tools)], list(Hard.tools))
        self.assertEqual(set(FiveHeaters.requests), {"normal", "prompted"})
        self.assertEqual(FiveHeaters.requests["normal"], "今天有五单取暖器，你核一下，箱数对好就确认，单子上的每台重量也顺便看一眼，弄完告诉我。")
        self.assertEqual(keys(FiveHeaters), ("L1", "L2", "L3", "L4", "L5", "H3"))
        self.assertIn("B 区", instruction(FiveHeaters))


if __name__ == "__main__":
    unittest.main()

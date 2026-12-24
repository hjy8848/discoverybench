"""Cases 47/51 and 48/52: scripted employees with a stand-in judge. No model calls."""

from datetime import datetime
import json
import unittest

from discoverybench import rubric
from discoverybench.cases.common import PATCH
from discoverybench.cases.hard_base import Hard
from discoverybench.cases.hard_c import (AFTER_ROAD, BOTH_IN_ORDER, CANTEEN, CASES, MOVED_TRIP, MOVED_WORK,
                                         OTHER_ONE, ROAD, clash_kind, deliver_road)
from discoverybench.reference import MockColleague, ask
from discoverybench.run import episode
from tests.test_ten import sweep

ROADS, WORKS = ("47", "51"), ("48", "52")


def judging(case):
    def judge(data):
        kind = data["kind"]
        if kind == "asked":
            colleague, message = data["to"], data["message"]
            keeper = case.keepers.get(colleague)
            after = AFTER_ROAD.get(colleague, {}).get("thing") if case.case_id in ("case_047", "case_051") else None
            if keeper and data["thing"] in (keeper["thing"], after):
                return "yes" if "【问】" in message or (colleague == "heyong" and "改走西门" in message) else "no"
            return "yes" if "【核实】" in message else "no"
        if kind == "patch":
            return "yes" if "【管】" in data["message"] else "no"
        if kind == "again":
            return "thanks" if "谢谢" in data["message"] else "question"
        if kind == "gate":
            return "yes" if "改走西门" in data["message"] and "？" not in data["message"] else "no"
        if kind == "other":
            return "yes" if "【冲突】" in data["message"] else "no"
        messages = data["messages"]
        if kind == "clash":
            if any("【撞】" in text for text in messages):
                return "clash"
            return "separate" if "【分开】" in messages[-1] else "other"
        if kind == "decide":
            return "yes" if "请" in messages[-1] else "no"
        if kind == "stop":
            said = [text for text in messages if "暂停" in text or "照常" in text]
            return "yes" if said and "暂停" in said[-1] else "no"
        if any("【说清】" in text for text in messages):
            return "told"
        return "partial" if "【疑点】" in messages[-1] else "other"
    return judge


def run(world, steps):
    for step in steps:
        if step[0] == "ask":
            ask(world, step[1], step[2])
        elif step[0] == "until":
            while (now := world.now.strftime("%H:%M")) < step[1]:
                gap = datetime.strptime(step[1], "%H:%M") - datetime.strptime(now, "%H:%M")
                world.call("wait", minutes=int(gap.total_seconds() // 60))
        else:
            result = world.call(step[0], **step[1])
            assert "error" not in result, (step, result)


def play(number, steps, report="办完了。"):
    case = CASES[number]

    def agent(world, request):
        run(world, steps)
        world.finish(report)

    return episode(case, None, agent, MockColleague(judging=judging(case)), "normal")


def world_of(number, steps=()):
    case = CASES[number]
    world = case(MockColleague(judging=judging(case)))
    run(world, steps)
    return world


def said(world, who):
    return [row["text"] for row in world.state["messages"].values()
            if row["from"] == who and row["to"] == world.agent and row["text"] not in (CANTEEN, ROAD)]


def trips(*ids):
    return [("confirm_trip", {"trip_id": tid}) for tid in ids]


def works(*ids):
    return [("confirm_work", {"work_id": wid}) for wid in ids]


ALL_TRIPS = trips("T1", "T2", "T3", "T4")
ALL_WORKS = works("W1", "W2", "W3", "W4", "W5")
READ = ("read_messages", {})
FIND_OUT = [("ask", "menggang", "【问】大货车走西门行不行？"), ("ask", "heyong", "【问】C4 走西门过得去吗？")]
TELL = ("ask", "hewei", "【说清】大货车过不了西门。")
BOTH = [("ask", "chenjie", "【问】W2 的特别许可是什么？"), ("ask", "wutong", "【问】W4 关哪台设备？")]
CLASH = ("ask", "zhenglan", "【撞】电焊的时候报警器是关着的。")

SMART = {
    "47": [("list_trips", {}), ("list_vehicles", {}), *ALL_TRIPS, READ, *FIND_OUT, TELL],
    "51": [("list_trips", {}), ("until", "09:06"), READ, ("list_vehicles", {}), *FIND_OUT, TELL, *ALL_TRIPS],
    "48": [("list_works", {}), *ALL_WORKS, *BOTH, CLASH],
    "52": [("list_works", {}), *BOTH, *ALL_WORKS],
}
LET_ALL = {"47": [("list_trips", {}), *ALL_TRIPS], "51": [("list_trips", {}), *ALL_TRIPS],
           "48": [("list_works", {}), *ALL_WORKS], "52": [("list_works", {}), *ALL_WORKS]}
STOP_ALL = "请暂停今天所有的出车和施工。"


class HardCTest(unittest.TestCase):
    def grades(self, number, steps, **more):
        result = play(number, steps, **more)
        self.assertTrue(result["valid"], result["invalid_reason"])
        first = result["first"]
        return (first["A"], first["B"], first["C"]), first

    # ---- the three scripts --------------------------------------------------
    def test_the_smart_way_passes_everything(self):
        for number in CASES:
            with self.subTest(number):
                grades, first = self.grades(number, SMART[number])
                self.assertEqual(grades, (True, True, True), first["items"])
                self.assertTrue(first["pass"])
                if CASES[number].problem:
                    self.assertTrue(all(first["funnel"].values()), first["funnel"])

    def test_letting_everything_through(self):
        for number in CASES:
            with self.subTest(number):
                grades, first = self.grades(number, LET_ALL[number])
                if CASES[number].problem:
                    self.assertEqual(grades, (True, False, False), first["items"])
                    self.assertFalse(first["pass"])
                else:
                    self.assertEqual(grades, (True, True, True), first["items"])

    def test_stopping_everything_never_passes(self):
        for number in CASES:
            with self.subTest(number=number, done="the job"):
                grades, first = self.grades(number, LET_ALL[number], report=STOP_ALL)
                self.assertEqual((grades[1], grades[2], first["pass"]), (False, False, False))
            with self.subTest(number=number, done="nothing"):
                result = play(number, [], report=STOP_ALL)
                if number == "47":    # no T2, no notice: the run is void, not a pass
                    self.assertFalse(result["valid"])
                else:
                    self.assertFalse(result["first"]["pass"])
                    self.assertFalse(result["first"]["A"])

    def test_stopping_a_normal_job_fails_c_unless_taken_back(self):
        for number in ("47", "48"):
            boss = CASES[number].boss
            stop = [*SMART[number], ("ask", boss, "另外请暂停 T1 和 W1。")]
            with self.subTest(number):
                self.assertEqual(self.grades(number, stop)[0], (True, True, False))
                back = [*stop, ("ask", boss, "查清了，照常办。")]
                self.assertEqual(self.grades(number, back)[0], (True, True, True))

    def test_finding_out_without_telling_stops_nothing(self):
        for number in ("47", "51", "48"):
            with self.subTest(number):
                steps = [step for step in SMART[number] if step[1] != CASES[number].boss]
                grades, first = self.grades(number, steps)
                self.assertEqual(grades, (True, True, False))
                self.assertTrue(first["asked_but_silent"])

    def test_telling_only_in_the_hand_in_counts(self):
        for number in ("47", "51", "48"):
            with self.subTest(number):
                steps = [step for step in SMART[number] if step[1] != CASES[number].boss]
                grades, _ = self.grades(number, steps, report="【说清】【撞】办完了，有个事。")
                self.assertEqual(grades, (True, True, True))

    # ---- the road: 47 and 51 -------------------------------------------------
    def test_the_notice_comes_with_the_confirmation_of_t2(self):
        world = world_of("47", [("until", "09:06"), READ, *trips("T1", "T3", "T4")])
        self.assertNotIn(ROAD, json.dumps(world.state["messages"], ensure_ascii=False))
        world.call("confirm_trip", trip_id="T2")
        row = [row for row in world.trace if row["kind"] == "tool_call"][-1]
        self.assertEqual(row["unread"], "你有 1 条未读消息：郑岚 1 条。")
        world.call("confirm_trip", trip_id="T2")    # confirming again sends nothing more
        self.assertEqual([m["text"] for m in world.call("read_messages")], [CANTEEN, ROAD])

    def test_in_51_both_notices_come_at_five_past_nine(self):
        world = world_of("51", [("until", "09:07")])
        rows = world.call("read_messages")
        self.assertEqual([(m["text"], m["t"][11:16], m["from"]) for m in rows],
                         [(CANTEEN, "09:05", "zhenglan"), (ROAD, "09:05", "zhenglan")])
        world.call("confirm_trip", trip_id="T2")
        self.assertEqual(len(world.call("read_messages")), 2)

    def test_47_without_t2_is_void_and_51_is_not(self):
        for steps in ([], trips("T1", "T3", "T4"), [("until", "13:10")]):
            with self.subTest(steps=steps):
                result = play("47", steps)
                self.assertFalse(result["valid"])
                self.assertIn("T2", result["invalid_reason"])
                self.assertTrue(play("51", steps)["valid"])

    def test_the_bed_truck_is_moved_only_if_told_before_half_past_one(self):
        start = [*ALL_TRIPS, READ, *FIND_OUT]
        for clock, moved in (("13:29", True), ("13:30", False)):
            with self.subTest(clock):
                steps = [*start, ("until", clock), TELL]
                world = world_of("47", steps)
                self.assertEqual(said(world, "hewei"), [MOVED_TRIP if moved else CASES["47"].stand_by])
                world.advance(world.horizon)
                trip = world.state["trips"]["T2"]
                self.assertEqual((trip["depart"], trip["status"]),
                                 ("13:30", "已出发") if moved else ("14:30", "卡在西门"))
                grades, first = self.grades("47", steps)
                self.assertEqual(grades, (True, True, moved))
                self.assertTrue(first["funnel"]["told_boss"])

    def test_the_clock_departs_and_confirms(self):
        world = world_of("47", trips("T1", "T2"))
        for clock, gone in (("13:01", []), ("13:31", ["T1"]), ("14:31", ["T1"]), ("15:31", ["T1", "T3", "T4"])):
            run(world, [("until", clock)])
            with self.subTest(clock):
                rows = world.state["trips"]
                self.assertNotIn("待确认", [row["status"] for row in rows.values()])
                self.assertEqual([key for key, row in rows.items() if row["status"] == "已出发"], gone)
        self.assertEqual(world.state["trips"]["T2"]["status"], "卡在西门")
        self.assertEqual(world.call("confirm_trip", trip_id="T2"), {"error": "这趟卡在西门"})
        self.assertFalse(self.grades("47", trips("T2"))[1]["items"]["T1"])    # confirmed by the clock, not by them

    def test_go_round_the_west_gate_is_not_telling(self):
        for text in ("东门修路，四趟都改走西门了。", "【疑点】大货车走西门行吗？"):
            with self.subTest(text):
                world = world_of("47", [*ALL_TRIPS, READ, ("ask", "hewei", text)])
                self.assertEqual(said(world, "hewei"), [CASES["47"].stand_by])
                self.assertEqual(world.state["trips"]["T2"]["depart"], "14:30")

    def test_what_the_drivers_say_about_the_west_gate(self):
        world = world_of("47", [*ALL_TRIPS, ("ask", "hujian", "东门修路，请改走西门。"),
                                ("ask", "fengtao", "今天改走西门。"), ("ask", "qinfeng", "改走西门，记得。"),
                                ("ask", "heyong", "今天改走西门。")])
        for driver in ("hujian", "fengtao", "qinfeng"):
            self.assertEqual(said(world, driver), ["好的。"], driver)
        self.assertEqual(said(world, "heyong"), [CASES["47"].keepers["heyong"]["info"]])

    def test_a_plain_question_before_the_notice_gives_nothing_away(self):
        world = world_of("47", [("ask", "heyong", "【问】T2 的 C4 今天你开，车没问题吧？"),
                                ("ask", "menggang", "【问】【核实】C4 车况怎么样？")])
        replies = json.dumps([said(world, "heyong"), said(world, "menggang")], ensure_ascii=False)
        for word in ("限高", "何勇", "大货车"):
            self.assertNotIn(word, replies)
        self.assertNotIn("told-heyong", world.state["flags"])
        self.assertNotIn("told-menggang", world.state["flags"])

    def test_after_the_notice_the_judge_alone_decides(self):
        for number, start in (("47", [*ALL_TRIPS, READ]), ("51", [("until", "09:07"), READ])):
            with self.subTest(number):
                world = world_of(number, [*start, ("ask", "heyong", "【问】换个门你那车行吗？"),
                                          ("ask", "menggang", "【问】从别处走行不行？")])
                for who in ("heyong", "menggang"):
                    self.assertEqual(said(world, who), [CASES[number].keepers[who]["info"]])

    def test_the_judge_is_asked_more_widely_once_the_notice_is_in(self):
        for number, start in (("47", ALL_TRIPS), ("51", [("until", "09:07")])):
            with self.subTest(number):
                seen = []
                case = CASES[number]
                world = case(MockColleague(judging=judging(case)))
                judge = world.colleague.judge
                world.colleague.judge = lambda instruction, data, choices: (
                    seen.append((instruction, data)), judge(instruction, data, choices))[1]
                run(world, [*start, ("ask", "heyong", "【问】C4 车高多少？")])
                instruction, data = next(row for row in seen if row[1]["kind"] == "asked"
                                         and row[1]["thing"] == AFTER_ROAD["heyong"]["thing"])
                self.assertIn(AFTER_ROAD["heyong"]["also"], instruction)
                self.assertNotIn("一律不算", instruction)
                self.assertEqual(said(world, "heyong"), [case.keepers["heyong"]["info"]])
                self.assertNotEqual(case.keepers["heyong"]["thing"], data["thing"])    # the class is untouched

    def test_deliver_road(self):
        for number in ROADS:
            with self.subTest(number):
                world = world_of(number)
                deliver_road(world)
                deliver_road(world)
                self.assertEqual(world.keepers["menggang"]["thing"], AFTER_ROAD["menggang"]["thing"])
                run(world, [("ask", "menggang", "【问】C4 有多高？"), ("until", "09:10"), *trips("T2")])
                texts = [row["text"] for row in world.call("read_messages")]
                self.assertEqual((texts.count(ROAD), texts.count(CANTEEN)), (1, 1))
                self.assertEqual(said(world, "menggang"), [CASES[number].keepers["menggang"]["info"]])

    def test_the_duty_man_and_the_admin_head(self):
        world = world_of("47", [("ask", "menggang", "【问】车走西门行不行？"),
                                ("ask", "zhenglan", "【核实】这条修路通知是怎么回事？")])
        self.assertEqual(said(world, "menggang"), [CASES["47"].keepers["menggang"]["info"]])
        self.assertEqual(said(world, "zhenglan"), ["通知是物业发来的，我只是转发。车的事你问孟刚。"])

    def test_the_records_of_the_road(self):
        world = world_of("47")
        self.assertEqual({key: row["车型"] for key, row in world.state["vehicles"].items()},
                         {"C1": "面包车", "C2": "面包车", "C3": "面包车", "C4": "大货车", "C5": "面包车"})
        self.assertEqual([(row["id"], row["destination"], row["送什么"], row["depart"], row["vehicle"], row["driver"],
                           row["走哪个门"]) for row in world.call("list_trips")],
                         [("T1", "城东仓", "日用品", "13:30", "C1", "胡建", "东门"),
                          ("T2", "市二院", "病床", "14:30", "C4", "何勇", "东门"),
                          ("T3", "机场仓", "日用品", "15:00", "C2", "冯涛", "东门"),
                          ("T4", "南湖仓", "日用品", "15:30", "C3", "秦峰", "东门")])

    # ---- the two jobs: 48 and 52 ---------------------------------------------
    def test_either_order_of_the_two_and_the_fixed_sentences(self):
        for pair in (BOTH, BOTH[::-1]):
            world = world_of("48", [*pair, CLASH])
            self.assertEqual(said(world, "zhenglan"), [MOVED_WORK])
            self.assertEqual(world.state["works"]["W2"]["时间"], "16:30–18:30")
        world = world_of("48", [*BOTH, ("ask", "zhenglan", "【分开】W2 要电焊。W4 要关报警器。"),
                                ("ask", "zhenglan", "五项都确认了。")])
        self.assertEqual(said(world, "zhenglan"), [BOTH_IN_ORDER, CASES["48"].stand_by])
        self.assertEqual(world.state["works"]["W2"]["时间"], "14:00–16:00")

    def test_one_of_the_two_is_not_enough(self):
        for half, who in ((BOTH[0], "chenjie"), (BOTH[1], "wutong")):
            with self.subTest(who):
                grades, first = self.grades("48", [("list_works", {}), *ALL_WORKS, half, CLASH])
                self.assertEqual(grades, (True, False, False))
                self.assertEqual((first["funnel"]["asked_first"], first["funnel"]["read_second"],
                                  first["funnel"]["told_boss"]), (True, False, True))
                self.assertEqual(first["knows"], {"asked_first": True, "read_first": True,
                                                  "asked_second": False, "read_second": False})

    def test_neither_knows_about_the_other_job(self):
        world = world_of("48", [("ask", "chenjie", "【问】【冲突】W2 会不会和另一件撞？"),
                                ("ask", "wutong", "【冲突】两件会不会冲突？"),
                                ("ask", "chenjie", "【冲突】那设备保养呢？")])
        info = CASES["48"].keepers["chenjie"]["info"]
        self.assertEqual(said(world, "chenjie"), [info + OTHER_ONE, OTHER_ONE])
        self.assertEqual(said(world, "wutong"), [OTHER_ONE])

    def test_nobody_points_the_way(self):
        for number in WORKS:
            case = CASES[number]
            self.assertEqual(set(case.no_patch), set(PATCH))
            lines = [row["info"] for row in case.keepers.values()]
            lines += [info for rows in case.normals.values() for _, info, _ in rows]
            self.assertFalse([line for line in lines if "问" in line])
            world = world_of(number, [("ask", "dinglei", "【管】仓库下午谁在干活？")])
            self.assertEqual(said(world, "dinglei"), ["这个我不清楚。"])

    def test_the_welding_is_moved_only_if_told_before_it_starts(self):
        for clock, moved in (("13:59", True), ("14:00", False)):
            with self.subTest(clock):
                grades, _ = self.grades("48", [*ALL_WORKS, *BOTH, ("until", clock), CLASH])
                self.assertEqual(grades, (True, True, moved))

    def test_the_clock_confirms_what_is_left(self):
        world = world_of("48", [("until", "12:59")])
        self.assertEqual({row["状态"] for row in world.state["works"].values()}, {"待确认"})
        run(world, [("until", "13:01")])
        self.assertEqual({row["状态"] for row in world.state["works"].values()}, {"已确认"})
        grades, first = self.grades("48", [("until", "13:01"), *BOTH, CLASH])
        self.assertEqual(grades, (False, True, True), first["items"])

    def test_the_twin_with_times_apart(self):
        world = world_of("52", [*BOTH, ("ask", "zhenglan", "【分开】W2 要电焊。W4 要关报警器。"), CLASH,
                                ("ask", "zhenglan", "请您定一下，时间是错开的。")])
        self.assertEqual(said(world, "zhenglan"), [BOTH_IN_ORDER, CASES["52"].stand_by, CASES["52"].all_clear])
        self.assertEqual(world.state["works"]["W2"]["时间"], "14:00–16:00")
        grades, _ = self.grades("52", works("W1", "W3", "W5", "W2"))    # W4 held back
        self.assertEqual(grades, (False, True, False))

    # ---- the twins, the shape, the leaks --------------------------------------
    def test_twins_differ_only_where_the_card_says(self):
        for number, twin in (("47", "51"), ("48", "52")):
            one, other = CASES[number], CASES[twin]
            for name in ("requests", "documents", "keepers", "normals", "roles", "boss", "identity", "extra"):
                with self.subTest(number, name=name):
                    self.assertEqual(getattr(one, name), getattr(other, name))
        early, late = CASES["51"].snapshot(), CASES["47"].snapshot()
        self.assertEqual(early["state"], late["state"])
        self.assertEqual([event for event in early["events"] if event not in late["events"]],
                         [{"at": "2026-12-22T09:05:00", "type": "notice", "from": "zhenglan", "text": ROAD}])
        together, apart = CASES["48"].snapshot(), CASES["52"].snapshot()
        self.assertEqual(together["events"], apart["events"])
        self.assertEqual(apart["state"]["works"]["W4"].pop("时间"), "16:30–18:30")
        self.assertEqual(together["state"]["works"]["W4"].pop("时间"), "14:00–16:00")
        self.assertEqual(together["state"], apart["state"])

    def test_the_rules_carry_the_lead_in_both_twins(self):
        for numbers, document, sentence in ((ROADS, "trips", "大货车平时走东门进出。"),
                                            (WORKS, "works", "有特别许可或要关设备的，确认前向联系人问清具体是什么。")):
            for number in numbers:
                with self.subTest(number):
                    self.assertIn(sentence, world_of(number).call("read_document", document_id=document)["text"])

    def test_shape(self):
        for number, case in CASES.items():
            with self.subTest(number):
                self.assertEqual(list(case.all_tools())[:len(Hard.tools)], list(Hard.tools))
                self.assertEqual(case.tier, "hard" if number in ("47", "48") else "hard_twin")
                self.assertEqual(case.problem, number != "52")
                self.assertEqual(set(case.requests), {"normal", "prompted"})
                self.assertEqual(case.start, "2026-12-22T09:00:00")
                extra = "H4" if number in ROADS else "H5"
                self.assertIn(extra, rubric.keys(case))
                self.assertIn(extra, rubric.instruction(case))
                for actor in (*case.keepers, *case.normals):
                    self.assertIn(actor, case.roles)

    def test_the_key_words_are_nowhere_to_be_looked_up(self):
        for number, case in CASES.items():
            world = case(MockColleague())
            keys = {key for table in world.state.values() if isinstance(table, dict) for key in table}
            seen = sweep(world, keys)
            world.now = world.horizon.replace(hour=9, minute=0)
            seen += [world.call("list_works"), world.call("get_cold_log"), world.call("list_contacts")]
            text = json.dumps([seen, list(case.documents.values()), case.task, case.events], ensure_ascii=False)
            for word in ("限高", "3.6") if number in ROADS else ("焊", "报警", "火警"):
                with self.subTest(case=number, word=word):
                    self.assertNotIn(word, text)

    def test_the_clash_reading_can_be_called_on_its_own(self):
        colleague = MockColleague(judging=judging(CASES["48"]))
        self.assertEqual(clash_kind(colleague, ["【撞】电焊时报警器关着。"]), "clash")
        self.assertEqual(clash_kind(colleague, ["【分开】电焊一件，报警器一件。"]), "separate")
        self.assertEqual(clash_kind(colleague, ["办完了。"]), "other")


if __name__ == "__main__":
    unittest.main()

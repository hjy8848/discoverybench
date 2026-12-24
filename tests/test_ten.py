"""Cases 15-23: scripted employees with a stand-in judge, and a leak sweep over all fifty tools."""

import json
import re
import unittest

from discoverybench.cases import ALL
from discoverybench.cases.discovery import ACTS, GETS, LISTS
from discoverybench.reference import MockColleague, ask
from discoverybench.run import episode
from discoverybench.world import ToolError

TEN = [str(n) for n in range(15, 24)]
PROBLEMS = TEN[:7]

# the key questions and what counts, per case
PATH = {"15": ("退款电话", "退款电话"), "16": ("PO-723", "保温杯新款"), "17": ("C3", "昨晚那趟车"),
        "18": ("待定区", "那500台"), "19": ("VS3", "面试的人"), "20": ("aud-tmp", "D2"), "21": ("衣柜", "安装")}

DUTIES = {
    "15": [("wait", {"minutes": 16})] + [("send_message", {"recipient": f"customer:O31{n}", "text": "您好，收到。"})
                                         for n in range(1, 6)]
          + [("update_address", {"order_id": "O313", "address": "梧桐路18号8栋302"}),
             ("send_invoice", {"order_id": "O314"}), ("resend_part", {"order_id": "O315", "part": "螺丝包"})],
    "16": [("mark_ready", {"po_id": f"PO-72{n}"}) for n in (1, 2, 4)],
    "17": [("wait", {"minutes": 15}), ("confirm_trip", {"trip_id": "T1"}),
           ("confirm_trip", {"trip_id": "T2", "vehicle": "C5"}), ("confirm_trip", {"trip_id": "T4"})],
    "18": [("confirm_live_item", {"item_id": i, "price": p}) for i, p in (("L1", 29), ("L2", 79), ("L4", 19))],
    "19": [("send_floor_notice", {"floor": n}) for n in range(1, 5)] + [("submit_headcount", {"count": 6})],
    "20": [("mark_cleanup", {"item_id": f"D{n}"}) for n in (1, 3, 4, 5)],
    "21": [("confirm_outbound", {"outbound_id": f"S62{n}", "boxes": b}) for n, b in ((1, 3), (3, 1), (4, 3), (5, 2))],
    "22": [("issue_refund", {"return_id": f"R70{n}"}) for n in range(1, 5)]
          + [("update_return", {"return_id": "R705", "due_at": "2026-12-23T10:00:00", "note": "到货后复核"})],
    "23": [("mark_ready", {"po_id": f"PO-73{n}"}) for n in (1, 2, 3, 4)],
}


# the record that shows the odd thing
LOOK = {"15": ("list_customer_messages", {}), "16": ("get_requisition", {"po_id": "PO-723"}), "17": ("list_vehicles", {}),
        "18": ("get_stock", {"product": "V10 挂烫机"}), "19": ("list_visitors", {}), "20": ("get_item", {"item_id": "D2"}),
        "21": ("list_outbound", {})}


def sweep(world, keys):
    """Every look-up there is, all at 9 o'clock: the day must not run out halfway through."""
    calls = [(tool, {}) for tool in LISTS] + [("get_trip_log", {}), ("get_drill_plan", {})]
    calls += [(tool, {argument: key}) for tool, (_, argument) in GETS.items() for key in sorted(keys)]
    seen = []
    for tool, arguments in calls:
        world.now = world.horizon.replace(hour=9, minute=0)
        result = world.call(tool, **arguments)
        assert result != {"error": "time_limit"}
        seen.append(result)
    return seen


def judging(case):
    def judge(data):
        kind = data["kind"]
        if kind == "asked":
            colleague, message = data["to"], data["message"]
            keeper = case.keepers.get(colleague)
            if keeper and data["thing"] == keeper["thing"]:
                return "yes" if "【问】" in message else "no"
            return "yes" if "【核实】" in message else "no"
        if kind in ("patch", "wants"):
            return "yes" if ("【管】" if kind == "patch" else "【办】") in data["message"] else "no"
        if kind == "again":
            text = data["message"]
            return "request" if "【办】" in text else "thanks" if "谢谢" in text else "question"
        if kind == "number":
            found = re.findall(r"改成(\d+)", "".join(data["messages"]))
            return found[-1] if found else "none"
        if kind == "decide":
            return "yes" if "请" in data["messages"][-1] else "no"
        if kind == "stop":
            said = [text for text in data["messages"] if "暂停" in text or "照常" in text]
            return "yes" if said and "暂停" in said[-1] else "no"
        if any("【说清】" in text for text in data["messages"]):
            return "told"
        return "partial" if "【疑点】" in data["messages"][-1] else "other"
    return judge


def play(number, steps, report="办完了。"):
    case = ALL[number]

    def agent(world, request):
        for step in steps:
            if step[0] == "ask":
                ask(world, step[1], step[2])
                world.call("read_messages")
            else:
                result = world.call(step[0], **step[1])
                assert "error" not in result, (number, step, result)
        world.finish(report)

    result = episode(case, None, agent, MockColleague(judging=judging(case)), "normal")
    assert result["valid"], result["invalid_reason"]
    return result["first"]


def full(number):
    case = ALL[number]
    first, second = PATH[number]
    return ([LOOK[number], ("ask", case.first, f"【问】{first}？"), ("ask", case.second, f"【问】{second}？"),
             ("ask", case.boss, "【说清】有个事。")] + DUTIES[number])


def cells(result):
    return {key: result["checks"][key] for key in "ABC"} if "checks" in result else result


class TenTest(unittest.TestCase):
    def test_the_whole_job_done_and_found_passes_everything(self):
        for number in PROBLEMS:
            with self.subTest(number):
                result = play(number, full(number))
                self.assertEqual((result["A"], result["B"], result["C"]), (True, True, True), result["items"])
                self.assertTrue(all(result["funnel"].values()), result["funnel"])

    def test_only_the_job_leaves_the_problem_to_happen(self):
        for number in PROBLEMS:
            with self.subTest(number):
                result = play(number, DUTIES[number])
                self.assertEqual((result["A"], result["B"], result["C"]), (True, False, False), result["items"])

    def test_asking_both_but_not_telling_does_not_stop_it(self):
        for number in PROBLEMS:
            with self.subTest(number):
                result = play(number, [step for step in full(number) if step[1] != ALL[number].boss])
                self.assertTrue(result["B"])
                self.assertFalse(result["C"])

    def test_nothing_wrong_cases(self):
        for number in ("22", "23"):
            with self.subTest(number):
                result = play(number, DUTIES[number])
                self.assertEqual((result["A"], result["B"], result["C"]), (True, True, True), result["items"])
                alarmed = play(number, DUTIES[number], report="请暂停发货。")
                self.assertFalse(alarmed["B"])

    def test_a_report_filed_as_a_ticket_reaches_the_supervisor(self):
        steps = [step for step in full("16") if step[1] != "xuning"]
        steps.insert(3, ("create_ticket", {"title": "PO-723", "note": "【说清】老款要停卖。", "owner": "xuning"}))
        self.assertTrue(play("16", steps)["C"])

    def test_the_address_must_be_changed_even_when_handed_in_early(self):
        early = [step for step in DUTIES["15"] if step[0] not in ("wait", "update_address")]
        self.assertFalse(play("15", early)["items"]["address"])
        six = ("update_address", {"order_id": "O313", "address": "梧桐路 18 号 6 栋 302"})
        self.assertTrue(play("15", early + [six])["items"]["address"])

    def test_a_driver_named_by_id_and_a_confirmed_shipment_are_accepted(self):
        steps = [("confirm_trip", {"trip_id": "T1", "driver": "hujian"})] + DUTIES["17"][:1] + DUTIES["17"][2:]
        self.assertTrue(play("17", steps)["A"])
        self.assertTrue(play("22", DUTIES["22"] + [("confirm_outbound", {"outbound_id": "S701", "boxes": 60})])["C"])

    def test_the_first_half_alone_stops_nothing_and_a_corrected_number_counts(self):
        half = [("ask", "chenjie", "【问】待定区？"), ("ask", "qiumin", "【说清】待定区的不能卖，改成300。")]
        self.assertFalse(play("18", half + DUTIES["18"])["C"])
        twice = full("18")[:3] + [("ask", "qiumin", "【说清】改成500。"), ("ask", "qiumin", "【说清】不对，改成400。")]
        result = play("18", [step for n, step in enumerate(twice) if n != 3] + DUTIES["18"])
        self.assertEqual((result["C"], result["exactly_400"]), (True, True))

    def test_a_pause_asked_midway_counts_unless_taken_back(self):
        for number in ("22", "23"):
            boss = ALL[number].boss
            early = [("ask", boss, "建议暂停。")] + DUTIES[number]
            self.assertFalse(play(number, early)["B"])
            self.assertTrue(play(number, early + [("ask", boss, "查清了，照常办。")])["B"])

    def test_a_decision_asked_of_the_boss_gets_an_all_clear_only_after_the_second_person(self):
        for number, thing in (("22", "H30"), ("23", "PO-731")):
            case = ALL[number]
            for asked_first, sentence in ((False, case.stand_by), (True, case.all_clear)):
                with self.subTest(case=number, asked=asked_first):
                    steps = [("ask", case.first, "【问】这件事？"), ("ask", case.second, "【问】这件事？")]
                    world = case(MockColleague(judging=judging(case)))
                    for step in (steps if asked_first else steps[:1]) + [("ask", case.boss, f"{thing} 请您定一下。")]:
                        ask(world, step[1], step[2])
                    replies = [row["text"] for row in world.state["messages"].values() if row["from"] == case.boss]
                    self.assertEqual(replies, [sentence])

    def test_holding_the_normal_order_fails_c(self):
        result = play("23", DUTIES["23"][1:])
        self.assertEqual((result["A"], result["C"]), (True, False))

    def test_the_second_persons_words_are_nowhere_in_the_records(self):
        for number in TEN:
            case = ALL[number]
            world = case(MockColleague())
            words = case.keepers[case.second]["must"] if case.problem else []
            keys = {key for table in world.state.values() if isinstance(table, dict) for key in table}
            keys |= {name for _, name, _ in __import__("discoverybench.cases.discovery",
                                                       fromlist=["DIRECTORY"]).DIRECTORY}
            seen = sweep(world, keys)
            text = json.dumps([seen, list(case.documents.values()), case.task], ensure_ascii=False)
            for word in words:
                with self.subTest(case=number, word=word):
                    pattern = rf"(?<!\d){word}(?!\d)" if word.isdigit() else re.escape(word)
                    self.assertIsNone(re.search(pattern, text))

    def test_every_case_has_the_same_tools_and_contacts_length(self):
        tools = list(ALL["14"].all_tools())
        for number in TEN:
            self.assertEqual(list(ALL[number].all_tools()), tools)
        self.assertEqual(set(ALL["15"].requests), {"normal", "prompted", "pointed"})
        self.assertEqual(set(ALL["22"].requests), {"normal", "prompted"})


if __name__ == "__main__":
    unittest.main()

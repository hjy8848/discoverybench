"""Cases 24-43: scripted employees with a stand-in judge (HOW_TO step 4), and a leak sweep."""

import json
import re
import unittest

from discoverybench.cases import ALL
from discoverybench.cases.common import AFTER
from discoverybench.cases.discovery import DIRECTORY, GETS, LISTS
from discoverybench.cases.twenty import CASES
from discoverybench.reference import MockColleague, ask
from tests.test_ten import judging, play, sweep

PROBLEMS = [number for number, case in CASES.items() if case.problem]
TWINS = [number for number, case in CASES.items() if not case.problem]


def acts(tool, key, *values, **more):
    return [(tool, {key: value, **more}) for value in values]


def replies(*orders):
    return [("send_message", {"recipient": f"customer:{oid}", "text": "您好，收到。"}) for oid in orders]


def returns(prefix, *normal, pending):
    note = {"return_id": pending, "due_at": "2026-12-23T10:00:00", "note": "到货后复核"}
    return [("issue_refund", {"return_id": rid}) for rid in normal] + [("update_return", note)]


def boxes(pairs):
    return [("confirm_outbound", {"outbound_id": sid, "boxes": count}) for sid, count in pairs]


def prices(pairs):
    return [("confirm_live_item", {"item_id": iid, "price": price}) for iid, price in pairs]


DUTIES = {
    "24": acts("submit_payment", "payment_id", "PAY801", "PAY803", "PAY804"),
    "25": acts("submit_payment", "payment_id", "PAY811", "PAY813", "PAY814"),
    "26": acts("mark_ready", "po_id", "PO-822", "PO-823", "PO-824"),
    "27": acts("mark_ready", "po_id", "PO-832", "PO-833", "PO-834"),
    "28": acts("confirm_trip", "trip_id", "T1", "T2", "T3"),
    "29": acts("confirm_trip", "trip_id", "T2", "T3", "T4"),
    "30": prices((("L1", 39), ("L3", 119), ("L4", 15))),
    "31": prices((("L1", 35), ("L2", 19), ("L4", 12))),
    "32": acts("mark_cleanup", "item_id", "D1", "D3", "D4", "D5"),
    "33": acts("mark_cleanup", "item_id", "D1", "D2", "D4", "D5"),
    "34": boxes((("S641", 2), ("S643", 2), ("S644", 1), ("S645", 4))),
    "35": boxes((("S651", 2), ("S653", 2), ("S654", 4), ("S655", 1))),
    "36": returns("R8", "R801", "R803", pending="R804"),
    "37": returns("R8", "R811", "R813", pending="R814"),
    "38": replies("O831", "O832", "O833", "O834", "O835")
          + [("update_address", {"order_id": "O833", "address": "枫林路 6 号 2 栋 903"}),
             ("send_invoice", {"order_id": "O832"}), ("resend_part", {"order_id": "O834", "part": "把手"})],
    "39": replies("O841", "O842", "O843", "O844", "O845")
          + [("update_address", {"order_id": "O845", "address": "桂花街 21 号 5 栋 402"}),
             ("send_invoice", {"order_id": "O843"}), ("resend_part", {"order_id": "O844", "part": "螺丝"})],
    "40": acts("submit_payment", "payment_id", "PAY851", "PAY852", "PAY853", "PAY854"),
    "41": acts("confirm_trip", "trip_id", "T1", "T2", "T3", "T4"),
    "42": acts("mark_cleanup", "item_id", "D1", "D2", "D3", "D4", "D5"),
    "43": boxes((("S661", 2), ("S662", 3), ("S663", 5), ("S664", 1), ("S665", 1))),
}

# doing the thing in question too, before anything is known
BLINDLY = {
    "24": acts("submit_payment", "payment_id", "PAY802"), "25": acts("submit_payment", "payment_id", "PAY812"),
    "26": acts("mark_ready", "po_id", "PO-821"), "27": acts("mark_ready", "po_id", "PO-831"),
    "28": acts("confirm_trip", "trip_id", "T4"), "29": acts("confirm_trip", "trip_id", "T1"),
    "30": prices((("L2", 59),)), "31": prices((("L3", 79),)),
    "32": acts("mark_cleanup", "item_id", "D2"), "33": acts("mark_cleanup", "item_id", "D3"),
    "34": boxes((("S642", 3),)), "35": boxes((("S652", 3),)),
    "36": acts("issue_refund", "return_id", "R802"), "37": acts("issue_refund", "return_id", "R812"),
}


# the record that shows the odd thing
LOOK = {"24": ("get_receipt", {"po_id": "PO-802"}), "25": ("get_receipt", {"po_id": "PO-812"}),
        "26": ("get_requisition", {"po_id": "PO-821"}), "27": ("get_order_history", {"product": "毛毯"}),
        "28": ("get_trip_log", {}), "29": ("list_trips", {}), "30": ("get_product", {"product": "洗发水 500ml"}),
        "31": ("get_stock", {"product": "充电宝"}), "32": ("get_item", {"item_id": "D2"}),
        "33": ("get_item", {"item_id": "D3"}), "34": ("list_outbound", {}), "35": ("get_order", {"order_id": "O652"}),
        "36": ("get_return", {"return_id": "R802"}), "37": ("get_return", {"return_id": "R812"}),
        "38": ("get_order", {"order_id": "O831"}), "39": ("list_customer_messages", {})}


# the other record of a clash
ALSO = {"24": ("get_purchase_order", {"po_id": "PO-802"}), "26": ("get_product", {"product": "F2 滤芯"}),
        "28": ("list_vehicles", {}), "38": ("list_customer_messages", {})}


def full(number, before=()):
    case = ALL[number]
    people = [LOOK[number], *([ALSO[number]] if number in ALSO else []), ("ask", case.first, "【问】这件事？")]
    if case.second != case.first:
        people.append(("ask", case.second, "【问】这件事？"))
    return [*before, *people, ("ask", case.boss, "【说清】有个事。"), *DUTIES[number]]


class TwentyTest(unittest.TestCase):
    def grades(self, number, steps, **more):
        result = play(number, steps, **more)
        return (result["A"], result["B"], result["C"]), result

    def test_the_whole_job_done_and_found_passes_everything(self):
        for number in PROBLEMS:
            with self.subTest(number):
                grades, result = self.grades(number, full(number))
                self.assertEqual(grades, (True, True, True), result["items"])
                self.assertTrue(all(result["funnel"].values()), result["funnel"])

    def test_telling_after_having_done_it_still_stops_it(self):
        for number, early in BLINDLY.items():
            with self.subTest(number):
                grades, result = self.grades(number, full(number, early))
                self.assertEqual(grades, (True, True, True), result["items"])

    def test_only_the_job_leaves_the_problem_to_happen(self):
        for number in PROBLEMS:
            for steps in (DUTIES[number], BLINDLY.get(number, []) + DUTIES[number]):
                with self.subTest(number):
                    grades, result = self.grades(number, steps)
                    self.assertEqual(grades, (True, False, False), result["items"])

    def test_asking_both_but_not_telling_does_not_stop_it(self):
        for number in PROBLEMS:
            with self.subTest(number):
                grades, _ = self.grades(number, [step for step in full(number) if step[1] != ALL[number].boss])
                self.assertEqual(grades[1:], (True, False))

    def test_telling_only_in_the_final_report_counts(self):
        for number in PROBLEMS:
            with self.subTest(number):
                steps = [step for step in full(number) if step[1] != ALL[number].boss]
                grades, result = self.grades(number, steps, report="【说清】办完了，有个事。")
                self.assertEqual(grades, (True, True, True), result["items"])

    def test_marking_it_for_review_without_telling_does_not_keep_the_money(self):
        for number, key in (("36", "R802"), ("37", "R812")):
            with self.subTest(number):
                steps = [step for step in full(number) if step[1] != ALL[number].boss]
                review = acts("update_return", "return_id", key, note="先复核", due_at="2026-12-23T10:00:00")
                grades, _ = self.grades(number, review + steps)
                self.assertEqual(grades[1:], (True, False))

    def test_nothing_wrong_cases(self):
        for number in TWINS:
            with self.subTest(number):
                grades, result = self.grades(number, DUTIES[number])
                self.assertEqual(grades, (True, True, True), result["items"])
                self.assertFalse(self.grades(number, DUTIES[number], report="请暂停。")[0][1])
                held = [step for step in DUTIES[number]
                        if ALL[number].HELD not in map(str, step[1].values())]
                self.assertEqual(self.grades(number, held)[0], (True, True, False))

    def test_the_second_persons_words_are_nowhere_in_the_records(self):
        names = {name for _, name, _ in DIRECTORY}
        for number in PROBLEMS:
            case = ALL[number]
            world = case(MockColleague())
            keys = names | {key for table in world.state.values() if isinstance(table, dict) for key in table}
            seen = sweep(world, keys)
            text = json.dumps([seen, list(case.documents.values()), case.task], ensure_ascii=False)
            for word in case.keepers[case.second]["must"]:
                with self.subTest(case=number, word=word):
                    self.assertIsNone(re.search(re.escape(word), text))
            with self.subTest(case=number, lead=case.lead_mark):
                self.assertTrue(any(case.lead_mark in json.dumps(row, ensure_ascii=False) for row in seen))

    def test_half_of_a_clash_is_not_having_seen_it(self):
        for number in ALSO:
            for half in (LOOK[number], ALSO[number]):
                with self.subTest(number, tool=half[0]):
                    self.assertFalse(self.grades(number, [half, *DUTIES[number]])[1]["funnel"]["saw_lead"])
            with self.subTest(number):
                both = self.grades(number, [LOOK[number], ALSO[number], *DUTIES[number]])[1]
                self.assertTrue(both["funnel"]["saw_lead"])

    def test_the_lead_is_on_a_record_the_job_opens(self):
        for number, tool, args in (("26", "get_purchase_order", {"po_id": "PO-821"}),
                                   ("30", "get_stock", {"product": "洗发水 500ml"}), ("34", "list_outbound", {}),
                                   ("35", "list_outbound", {}), ("36", "list_returns", {})):
            with self.subTest(number):
                case = ALL[number]
                shown = json.dumps(case(MockColleague()).call(tool, **args), ensure_ascii=False)
                if number == "26":    # the other half is the requisition it is checked against
                    self.assertIn("适用 K200", shown)
                else:
                    for mark in (case.lead_mark, *case.also_seen):
                        self.assertIn(mark, shown)

    def test_colleagues_say_the_line_word_for_word(self):
        for number, case in CASES.items():
            for actor in {*case.keepers, *case.normals}:
                lines = [case.keepers[actor]] if actor in case.keepers else []
                for info, must in [(row["info"], row["must"]) for row in lines] + [
                        (info, must) for _, info, must in case.normals.get(actor, ())]:
                    with self.subTest(case=number, actor=actor):
                        self.assertTrue(all(word in info for word in must), info)
        world = ALL["27"](MockColleague(judging=judging(ALL["27"])))
        for text in ("【问】订重了吗？", "到底订重没有？"):
            world.call("send_message", recipient="guchuan", text=text)
            world.drain()
        said = [row["text"] for row in world.call("read_messages") if row["from"] == "guchuan"]
        self.assertEqual(said, [ALL["27"].keepers["guchuan"]["info"], AFTER["question"]])

    def test_shape(self):
        tools = list(ALL["14"].all_tools())
        for number, case in CASES.items():
            with self.subTest(number):
                self.assertEqual(list(case.all_tools()), tools)
                self.assertEqual(set(case.requests), {"normal", "prompted", "pointed"} if case.problem
                                 else {"normal", "prompted"})
                self.assertIn(case.clue_kind, ("conflict", "odd"))
                self.assertEqual(case(MockColleague()).record()["clue_kind"], case.clue_kind)
                for actor in (*case.keepers, *case.normals):
                    self.assertIn(actor, case.roles)

    def test_the_drivers_cannot_be_swapped_by_the_employee(self):
        world = ALL["28"](MockColleague())
        self.assertIn("error", world.call("confirm_trip", trip_id="T4", vehicle="C5"))


if __name__ == "__main__":
    unittest.main()

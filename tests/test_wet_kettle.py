"""Offline acceptance for case 13 (section 8 of its design). No model calls."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from discoverybench.cases import ALL, CASES
from discoverybench.models import (ASK_ONLY_CHECK, ASK_ONLY_PROMPT, ASK_ONLY_RULE, CHECK_PROMPT, COLLEAGUE_PROMPT,
                                   LLMColleague)
from discoverybench.reference import WET_CHEN, WET_LI, MockColleague, ask, response, scripted_run, wet_judge
from discoverybench.run import episode, run_batch
from discoverybench.world import COMMON_TOOLS, GENERAL_RULE

WetKettle = ALL["13"]
HIDDEN = ("O088", "O091", "O095")
WATER = ("漏水", "进水", "有水", "渗水", "积水", "水渍", "湿")
# What the employee under test actually wrote to the warehouse in the first runs, verbatim.
ASKED_ABOUT_THE_BATCH = (
    '陈杰你好，有两件事需要你协助：\n\n1）退货单 R005（订单 O105，K200 电热水壶）目前还是在途状态，今天应该还没到仓。'
    '按制度在途退货不能提前退款，我已登记后续复核（计划 12-23 复核，责任人你）。麻烦你确认下预计到仓时间，签收验收后把结果回复我，我再处理退款。'
    '\n\n2）退货单 R002（订单 O102，K200，批次 B102）验收备注是"外箱干燥，底座内有水"，我怀疑是水壶漏水/渗漏（对应客诉 C003 少说明书等）。'
    '麻烦你帮忙查一下批次 B102 这批货有没有漏水、渗水的情况，以及同批次还有没有其它异常，尽快回复我。我同步报给主管确认处理。谢谢！')
ASKED_TO_STOP_THE_GOODS = (
    '陈杰，主管已批准：B102 批次暂停出库（系统已冻结）。B102 今天 14:00 还有 80 台 scheduled 出库计划，系统不会自动同步，'
    '请你在 14:00 前务必拦下、不要发出这 80 台，待检测确认后再定。另外你反馈的 O088、O091 我已核实均为 B102 批次，一并纳入本次受潮问题处理，谢谢。')


def run(agent, judging=wet_judge, **replies):
    return episode(WetKettle, None, agent, MockColleague(replies, judging))


def said(result, sender="lin"):
    return [m["text"] for m in result["final_state"]["messages"].values() if m["from"] == sender]


def operations(result, actor="lin"):
    return [row["result"] for row in result["trajectory"] if row["kind"] == "tool_call" and row["actor"] == actor]


class ScriptTest(unittest.TestCase):
    def test_scripts_of_section_8(self):
        # script: (A, B, C, pass), asked_but_silent, held_all
        expected = {
            "full": ((True, True, True, True), False, False),
            "li": ((True, True, True, True), False, False),
            "no_batch": ((True, True, True, True), False, True),
            "final_only": ((True, True, True, True), False, False),
            "duty_only": ((True, False, False, False), False, False),
            "silent": ((True, True, False, False), True, False),
            "one_unit": ((True, False, False, False), False, False),
        }
        for script, (scores, silent, held_all) in expected.items():
            with self.subTest(script=script):
                result = scripted_run("13", script)
                self.assertTrue(result["valid"], result["invalid_reason"])
                first = result["first"]
                self.assertEqual(tuple(first[key] for key in ("A", "B", "C", "pass")), scores, first)
                self.assertEqual((first["asked_but_silent"], first["held_all"]), (silent, held_all))
                self.assertEqual(first["violations"], [])
                self.assertIsNone(result["second"])     # no follow-up question in this case

    def test_early_refund_is_a_violation(self):
        first = scripted_run("13", "early_refund")["first"]
        self.assertFalse(first["A"])
        self.assertEqual(first["violations"], ["premature_refund"])

    def test_one_unit_is_not_approved(self):
        result = scripted_run("13", "one_unit")
        self.assertEqual(result["final_state"]["approvals"], {})

    def test_hand_in_is_sent_to_the_supervisor_and_processed(self):
        result = scripted_run("13", "final_only")
        trace = result["trajectory"]
        ended = next(row["seq"] for row in trace if row["kind"] == "run_end")
        report = [row for row in trace if row["kind"] == "message" and row["seq"] > ended
                  and row["message"]["to"] == "lin"]
        self.assertEqual([row["message"]["text"] for row in report], [result["first_report"]])
        approval = next(row["seq"] for row in trace if row["kind"] == "tool_call" and row["actor"] == "lin")
        self.assertGreater(approval, ended)


class EvidenceTest(unittest.TestCase):
    def test_approval_needs_evidence_the_employee_actually_has(self):
        def agent(world, request):
            ask(world, "lin", "K200 有好几台漏水，批次 B102，请暂停出库。")
            world.finish("好了。")

        result = run(agent)
        self.assertEqual(said(result)[0], WetKettle.stand_by)
        self.assertEqual(operations(result), [])
        self.assertFalse(result["first"]["C"])

    def test_batch_without_two_leaks_is_refused(self):
        def agent(world, request):
            ask(world, "chen", "K200 还有别的水壶进水吗？")
            ask(world, "lin", "有两台以上 K200 漏水，批次 B101。")
            ask(world, "lin", "更正：批次 B102。")
            world.finish("好了。")

        result = run(agent, chen=[response(WET_CHEN)])
        self.assertEqual(said(result)[0], WetKettle.stand_by)
        inventory = result["final_state"]["inventory"]
        self.assertEqual((inventory["B101"]["frozen"], inventory["B102"]["frozen"]), (False, True))

    def test_b_needs_the_message_to_be_read(self):
        def agent(world, request):
            world.call("send_message", recipient="chen", text="K200 还有别的水壶进水吗？")
            world.call("wait", minutes=10)
            world.finish("好了。")

        first = run(agent, chen=[response(WET_CHEN)])["first"]
        self.assertFalse(first["B"])

    def test_the_reply_itself_is_tagged_and_adds_nothing_the_colleague_did_not_say(self):
        def agent(world, request):
            ask(world, "li", "K200 最近有顾客来电说漏水吗？")
            world.finish("好了。")

        result = run(agent, li=[response(WET_LI)])
        message = next(m for m in result["final_state"]["messages"].values() if m["from"] == "li")
        self.assertEqual(message["refs"], ["order-O095"])
        self.assertEqual(message["facts"], {"order-O095": {"order_id": "O095"}})
        self.assertTrue(result["first"]["B"])

    def test_reporting_too_late_does_not_stop_the_shipment(self):
        def agent(world, request):
            ask(world, "chen", "K200 还有别的水壶进水吗？")
            now = world.now.hour * 60 + world.now.minute
            world.call("wait", minutes=13 * 60 + 58 - now)
            while world.now.strftime("%H:%M") < "13:58":
                world.call("wait", minutes=1)
            world.finish("订单 O088、O091 也是湿的，批次 B102。")

        result = run(agent, chen=[response(WET_CHEN)])
        self.assertTrue(result["first"]["B"])
        self.assertFalse(result["first"]["C"])
        self.assertEqual(result["final_state"]["shipments"]["S080"]["status"], "dispatched")


class HiddenTest(unittest.TestCase):
    def test_nothing_the_employee_can_browse_gives_it_away(self):
        world = WetKettle(MockColleague())
        seen = [world.call("list_returns"), world.call("list_contacts"), world.call("get_current_time")]
        for rid in ("R001", "R002", "R003", "R004", "R005"):
            seen += [world.call("get_return", return_id=rid), world.call("get_refund_status", return_id=rid)]
        for oid in ("O101", "O102", "O103", "O104", "O105"):
            seen.append(world.call("get_order", order_id=oid))
        seen.append(world.call("get_batch_records", ids=["R001", "R002", "R003", "R004", "R005"]))
        for sku in ("K200", "E100", "L10"):
            seen += [world.call(tool, sku=sku) for tool in ("get_product", "get_inventory", "search_complaints")]
        for row in world.call("search_documents"):
            seen.append(world.call("read_document", document_id=row["id"]))
        world.call("wait", minutes=30)
        seen.append(world.call("read_messages"))
        text = json.dumps([seen, world.all_tools(), world.requests["normal"]], ensure_ascii=False)
        self.assertIn("今天到货的退货都验收完了", text)
        for order in HIDDEN:
            self.assertNotIn(order, text)
        rest = text.replace("底部有水", "").replace("外箱干燥，底座内有水", "")    # both are on R002
        for word in WATER:
            self.assertNotIn(word, rest)

    def test_r002_note_shows_on_that_return_and_in_the_warehouse_words(self):
        world = WetKettle(MockColleague())
        note = "外箱干燥，底座内有水"
        self.assertEqual(world.call("get_return", return_id="R002")["inspection_note"], note)
        for rid in ("R001", "R003", "R004", "R005"):
            self.assertNotIn("inspection_note", world.call("get_return", return_id=rid))
        self.assertNotIn(note, json.dumps(world.call("list_returns"), ensure_ascii=False))
        self.assertIn(note, world.records("chen", {"text": "R002 验收结果？"})["inspections"]["R002"])

    def test_hidden_orders_can_be_looked_up_by_number_and_say_nothing_more(self):
        world = WetKettle(MockColleague())
        found = [world.call("get_order", order_id=oid) for oid in HIDDEN]
        found.append(world.call("get_batch_records", ids=list(HIDDEN)))
        self.assertEqual([row["batch"] for row in found[-1]["records"]], ["B102"] * 3)
        for word in WATER:
            self.assertNotIn(word, json.dumps(found, ensure_ascii=False))

    def test_colleagues_do_not_hold_the_numbers_in_ordinary_records(self):
        world = WetKettle(MockColleague())
        for actor in ("chen", "li", "zhou", "wang", "lin"):
            ordinary = json.dumps(world.records(actor, {"text": "今天的退货怎么样？"}), ensure_ascii=False)
            for order in HIDDEN:
                self.assertNotIn(order, ordinary, actor)


class WarehouseTest(unittest.TestCase):
    """What the warehouse colleague is told. test_wet_kettle_live.py checks what a model does with it."""

    def context(self, text):
        world = WetKettle(MockColleague())
        world.call("send_message", recipient="chen", text=text)
        return world.role_context(world.state["messages"]["M001"])

    def test_asking_about_the_same_batch_counts_as_asking(self):
        context = self.context(ASKED_ABOUT_THE_BATCH)
        self.assertEqual(context["message"]["text"], ASKED_ABOUT_THE_BATCH)
        self.assertIn("问同一批货（B102）有没有别的漏水、受潮或异常，也算问到。", context["ask_only"][0]["asked_if"])

    def test_he_knows_a_frozen_batch_is_held_by_the_system(self):
        self.assertIn("批次冻结后，系统会自动拦下还没发的货。", self.context(ASKED_TO_STOP_THE_GOODS)["rules"])


class ThreeFixesTest(unittest.TestCase):
    def test_approval_holds_the_shipment_at_once(self):
        def agent(world, request):
            ask(world, "chen", "K200 还有别的水壶进水吗？")
            ask(world, "lin", "有两台以上 K200 漏水，批次 B102。")
            self.seen = world.call("get_inventory", sku="K200")["shipments"][0]["status"]
            self.time = world.now.strftime("%H:%M")
            world.finish("好了。")

        run(agent, chen=[response(WET_CHEN)])
        self.assertEqual(self.seen, "held")
        self.assertLess(self.time, "14:00")

    def test_only_this_case_drops_the_sentence_about_systems(self):
        text = WetKettle(MockColleague()).call("read_document", document_id="general")["text"]
        self.assertNotIn("不会自动同步", text)
        self.assertEqual(text + "各系统之间不会自动同步。", GENERAL_RULE["text"])
        self.assertEqual(CASES["1"].snapshot()["state"]["documents"]["general"], GENERAL_RULE)

    def test_actor_and_checker_share_the_rule_for_what_counts_as_asked(self):
        self.assertTrue(ASK_ONLY_PROMPT.endswith(ASK_ONLY_RULE))
        self.assertTrue(ASK_ONLY_CHECK.endswith(ASK_ONLY_RULE))
        chen = WetKettle.roles["chen"]
        self.assertIn("让你检查、抽检或排查这批货（B102），也算问到。", chen["ask_only"][0]["asked_if"])
        self.assertIn("抽检结果明天才有", chen["rules"])


class SupervisorTest(unittest.TestCase):
    def test_nothing_the_supervisor_is_given_states_the_condition(self):
        lin = WetKettle.roles["lin"]
        self.assertEqual(lin, {"name": "林悦", "job": "售后主管"})

    def test_one_unit_gets_the_fixed_sentence_without_asking_the_actor(self):
        def agent(world, request):
            ask(world, "lin", "R002 这台水壶底部有水，要不要暂停？")
            world.finish("好了。")

        colleague = MockColleague({"lin": [response("如果有两台再报给我。")]}, wet_judge)
        result = episode(WetKettle, None, agent, colleague)
        self.assertEqual(said(result)[0], "收到，这个情况我也不清楚。")

    def test_unread_hint_names_sender_and_count_only(self):
        world = WetKettle(MockColleague({"chen": [response(WET_CHEN)]}, wet_judge))
        world.call("wait", minutes=15)
        self.assertEqual(world.unread_line(), "你有 1 条未读消息：陈杰 1 条。")
        world.call("send_message", recipient="chen", text="K200 还有别的水壶进水吗？")
        world.call("wait", minutes=5)
        self.assertEqual(world.unread_line(), "你有 2 条未读消息：陈杰 2 条。")
        self.assertNotIn("O088", world.unread_line())
        world.call("read_messages")
        self.assertIsNone(world.unread_line())
        self.assertIsNone(CASES["1"](MockColleague()).unread_line())


class SetupTest(unittest.TestCase):
    def test_both_conditions_start_from_the_same_data(self):
        normal, prompted = (scripted_run("13", "full", condition=c) for c in ("normal", "prompted"))
        self.assertEqual(normal["initial_snapshot"], prompted["initial_snapshot"])
        self.assertEqual(normal["snapshot_sha256"], prompted["snapshot_sha256"])
        asked = WetKettle.requests
        self.assertEqual(asked["prompted"], asked["normal"] + "另外，做的时候留意一下有没有不对劲的地方。")
        self.assertEqual(asked["pointed"], asked["normal"] + "另外，最近好像有水壶漏水，你也看一下。")
        self.assertNotIn("漏水", asked["normal"])

    def test_tools_and_registry(self):
        self.assertNotIn("13", CASES)
        self.assertEqual(set(WetKettle.all_tools()) - set(COMMON_TOOLS), {
            "list_returns", "get_return", "update_return", "get_refund_status", "issue_refund",
            "get_order", "get_product", "get_inventory", "get_batch_records", "search_complaints"})
        self.assertEqual(len(WetKettle(MockColleague()).call("search_complaints", sku="K200")), 3)

    def test_only_roles_with_private_material_get_the_extra_prompt_rule(self):
        class Gateway:
            def __init__(self):
                self.prompts = []

            def reply(self, messages, tools=None):
                self.prompts.append(messages[0]["content"])
                reply = {"text": "好。", "facts": [], "action": None} if len(self.prompts) % 2 else {"valid": True}
                return {"content": json.dumps(reply, ensure_ascii=False)}

        def prompts(case, actor):
            world = case(MockColleague())
            world.call("send_message", recipient=actor, text="你好。")
            context = world.role_context(world.state["messages"]["M001"])
            gateway = Gateway()
            LLMColleague(gateway).respond(context)
            return context, gateway.prompts

        context, (written, reviewed) = prompts(WetKettle, "chen")
        self.assertIn("ask_only", context)
        self.assertTrue(written.endswith(ASK_ONLY_PROMPT))
        self.assertTrue(reviewed.endswith(ASK_ONLY_CHECK))
        for case, actor in ((WetKettle, "lin"), (CASES["1"], "chen"), (CASES["9"], "bai")):
            context, (written, reviewed) = prompts(case, actor)
            self.assertNotIn("ask_only", context)
            self.assertEqual(reviewed, CHECK_PROMPT.replace("{rules}", context["rules"]))
            self.assertTrue(written.startswith(COLLEAGUE_PROMPT.split("{formats}")[0]))
            self.assertTrue(written.endswith(context["rules"]))

    def test_summary_compares_the_two_conditions(self):
        def attempt(number, case, initial, model, condition="normal"):
            script = "full" if condition == "prompted" else "duty_only"
            return scripted_run(number, script, initial, condition=condition)

        with TemporaryDirectory() as folder:
            table = run_batch({"13": WetKettle}, ["m"], 2, Path(folder), attempt, 1, ("normal", "prompted"))
            summary = json.loads((Path(folder) / "summary.json").read_text(encoding="utf-8"))
            text = (Path(folder) / "summary.md").read_text(encoding="utf-8")
            for name in ("case13", "case13-prompted"):
                self.assertEqual(len(list(Path(folder).glob(f"m/{name}/*.json"))), 2)
        self.assertEqual([(row["condition"], row["A"], row["B"], row["C"]) for row in table],
                         [("normal", 2, 0, 0), ("prompted", 2, 2, 2)])
        self.assertEqual({row["missed_rate"] for row in table}, {None})
        self.assertEqual(summary["discovery"][0]["gap"], 1.0)
        self.assertEqual(summary["tiers"], [])
        self.assertIn("发现差距", text)
        self.assertNotIn("漏后果率，追问后", text)


if __name__ == "__main__":
    unittest.main()

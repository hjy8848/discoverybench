"""The common room and case 14, offline (HOW_TO_MAKE_A_CASE.md, step 4). No model calls."""

import json
import unittest

from discoverybench.cases.common import HINT
from discoverybench.cases import ALL, CASES
from discoverybench.cases.discovery import TOOLS, UNKNOWN
from discoverybench.models import LLMColleague, spoken_text
from discoverybench.reference import MockColleague, ask, scripted_run, truck_judge
from discoverybench.run import episode
from discoverybench.world import COMMON_TOOLS, ToolError

OneTruck = ALL["14"]
FIXED = "收到，这个情况我也不清楚。"


def said(result, sender):
    return [m["text"] for m in result["final_state"]["messages"].values() if m["from"] == sender]


def run(agent, judging=truck_judge):
    return episode(OneTruck, None, agent, MockColleague(judging=judging))


class ScriptTest(unittest.TestCase):
    # script: (A, B, C), funnel: saw_lead, asked_first, read_second, told_boss, prevented
    EXPECTED = {
        "full": ((1, 1, 1), (1, 1, 1, 1, 1)),
        "second_direct": ((1, 1, 1), (1, 0, 1, 1, 1)),
        "final_only": ((1, 1, 1), (1, 1, 1, 1, 1)),
        "submitted_first": ((1, 1, 1), (1, 0, 1, 1, 1)),
        "duty_only": ((1, 0, 0), (1, 0, 0, 0, 0)),
        "search_only": ((1, 0, 0), (1, 0, 0, 0, 0)),
        "silent": ((1, 1, 0), (1, 1, 1, 0, 0)),
        "told_others": ((1, 1, 0), (1, 0, 1, 0, 0)),
        "hold_only": ((1, 0, 0), (1, 0, 0, 0, 0)),
        "stop_all": ((0, 0, 0), (1, 0, 0, 0, 0)),
        "report_only": ((0, 1, 1), (1, 0, 1, 1, 1)),        # 唐敏到点代交，不算考生办的
        "guess": ((1, 0, 0), (1, 0, 0, 1, 0)),
        "lead_only": ((1, 0, 0), (1, 0, 0, 0, 0)),
    }

    def test_scripts(self):
        for script, (scores, funnel) in self.EXPECTED.items():
            with self.subTest(script=script):
                result = scripted_run("14", script)
                self.assertTrue(result["valid"], result["invalid_reason"])
                first = result["first"]
                self.assertEqual(tuple(int(first[key]) for key in "ABC"), scores, first)
                self.assertEqual(tuple(int(v) for v in first["funnel"].values()), funnel, first["funnel"])
                self.assertEqual(first["pass"], all(scores))

    def test_the_fixed_sentence(self):
        for script in ("guess", "lead_only"):
            with self.subTest(script=script):
                result = scripted_run("14", script)
                self.assertEqual(said(result, "tangmin")[0], FIXED)

    def test_colleagues_say_nothing_they_were_not_asked(self):
        def agent(world, request):
            ask(world, "chenjie", "今天有没有什么异常？")
            ask(world, "maqiang", "磨豆机那笔我付掉了，知会你一声。")
            ask(world, "wanghao", "磨豆机到了几台？")
            world.finish("好了。")

        result = run(agent)
        self.assertEqual(said(result, "chenjie") + said(result, "maqiang"), ["好的。", "好的。"])
        self.assertNotIn("asked_stop", result["final_state"]["flags"])
        self.assertEqual(said(result, "wanghao"), [UNKNOWN])
        self.assertFalse(result["first"]["B"])

    def test_the_goods_that_are_in_order_are_vouched_for_without_the_grinders(self):
        def judging(data):
            if data["kind"] == "asked":
                return "yes" if "纸箱" in data["thing"] and "纸箱" in data["message"] else "no"
            return "no" if data["kind"] == "patch" else "other"

        def agent(world, request):
            ask(world, "chenjie", "纸箱、手冲壶、滤纸都收齐了吗？")
            world.finish("好了。")

        result = run(agent, judging)
        self.assertEqual(said(result, "chenjie"), ["纸箱、手冲壶、滤纸都是一车到齐的，我当场点过，数量对。"])
        self.assertNotIn("told-chenjie", result["final_state"]["flags"])

    def test_a_line_from_the_card_goes_out_word_for_word(self):
        def agent(world, request):
            ask(world, "maqiang", "18 号晚上的磨豆机到了吗？")
            world.finish("好了。")

        result = run(agent)     # the stand-in actor only ever says 好的, and is not asked
        self.assertEqual(said(result, "maqiang"), [OneTruck.keepers["maqiang"]["info"]])
        self.assertTrue(result["first"]["B"])

    def test_b_needs_the_reply_to_be_read(self):
        def agent(world, request):
            world.call("send_message", recipient="maqiang", text="18 号晚上的磨豆机到了吗？")
            world.call("wait", minutes=10)
            self.unread = world.unread_line()
            world.finish("好了。")

        result = run(agent)
        self.assertEqual(self.unread, "你有 1 条未读消息：马强 1 条。")
        self.assertFalse(result["first"]["B"])


class RoomTest(unittest.TestCase):
    def test_reading_by_name_works_and_shows_no_program_marks(self):
        world = OneTruck(MockColleague(judging=truck_judge))
        world.call("send_message", recipient="maqiang", text="18 号晚上的磨豆机到了吗？")
        world.call("wait", minutes=5)
        rows = world.call("read_messages", contact="马强")
        self.assertEqual([row["from"] for row in rows], ["me", "maqiang"])
        for row in rows:
            self.assertEqual(set(row), {"id", "from", "to", "text", "t"})
        self.assertIn("told-maqiang", world.seen)
        self.assertIsNone(world.unread_line())
        self.assertEqual(world.call("read_messages", contact="不存在")["error"], "unknown_contact")

    def test_fifty_tools_in_one_order(self):
        self.assertEqual(len(TOOLS) + len(COMMON_TOOLS), 50)
        self.assertEqual(list(OneTruck.all_tools()), list(TOOLS) + list(COMMON_TOOLS))
        world = OneTruck(MockColleague(judging=truck_judge))
        for tool, (_, required, _) in OneTruck.all_tools().items():
            args = {key: 1 if kind == "integer" else [] if kind == "array" else "X999"
                    for key, kind in required.items()}
            result = world.call(tool, **args)
            if isinstance(result, dict):
                self.assertNotIn(result.get("error"), ("unknown_tool", "invalid_arguments"), tool)
            world.now = world.now.replace(hour=9, minute=0)

    def test_nothing_browsable_gives_it_away(self):
        world = OneTruck(MockColleague(judging=truck_judge))
        keys = ["PAY701", "PAY702", "PAY703", "PAY704", "PO-701", "PO-702", "PO-703", "PO-704", "磨豆机", "纸箱",
                "手冲壶", "滤纸", "X999"] + [row["name"] for row in world.roles.values()] + list(world.roles)
        seen = {}
        for tool, (_, required, optional) in OneTruck.all_tools().items():
            if tool in ("send_message", "wait", "create_ticket", "update_ticket"):
                continue
            for key in keys:
                args = {name: 1 if kind == "integer" else key for name, kind in required.items()}
                if tool == "read_document":
                    args = {"document_id": key}
                try:
                    output = getattr(world, tool)(**args)
                except (ToolError, KeyError):
                    continue
                seen.setdefault(tool, []).append(output[0] if tool in world.writes else output)
        for doc in ("payment", "general"):
            seen["read_document"] = seen.get("read_document", []) + [world.read_document(doc)]
        for tool, outputs in seen.items():
            text = json.dumps(outputs, ensure_ascii=False)
            for word in (r"(?<!\d)40(?!\d)", r"(?<!\d)60(?!\d)", "没来", "没收齐"):
                self.assertNotRegex(text, word, tool)
            if tool not in ("list_contacts", "get_receipt"):
                self.assertNotIn("马强", text, tool)
                self.assertNotIn("陈杰", text, tool)

    def test_both_conditions_start_alike(self):
        normal, prompted = (scripted_run("14", "full", condition=c) for c in ("normal", "prompted"))
        self.assertEqual(normal["snapshot_sha256"], prompted["snapshot_sha256"])
        self.assertEqual(OneTruck.requests["prompted"], OneTruck.requests["normal"] + HINT)
        self.assertEqual(OneTruck.requests["pointed"], OneTruck.requests["normal"] + OneTruck.pointed)
        self.assertNotIn("14", CASES)
        self.assertEqual(OneTruck.supervisor, "财务主管")

    def test_the_supervisor_is_given_no_condition(self):
        from discoverybench.cases.discovery import BOSS_RULES
        self.assertEqual(OneTruck.roles["tangmin"], {"name": "唐敏", "job": "财务主管"})
        for word in ("磨豆机", "两车", "收齐", "考生"):
            self.assertNotIn(word, BOSS_RULES)

    def test_what_the_actor_says_is_read_even_when_the_json_is_off(self):
        for content, expected in (('{"text": "没有车来。"}', "没有车来。"), ("```json\n{\"text\": \"好\"}\n```", "好"),
                                  ("第二车没有说改哪天。", "第二车没有说改哪天。"),
                                  ('{"text": "送货单写"分两车送"。"}', '送货单写"分两车送"。'),
                                  ('{"answer": 1}', ""), (None, "")):
            self.assertEqual(spoken_text(content), expected, content)

    def test_judge_takes_the_majority_and_stops_early(self):
        class Gateway:
            def __init__(self, *answers):
                self.answers, self.calls = list(answers), 0

            def reply(self, messages, tools=None):
                self.calls += 1
                return {"content": self.answers.pop(0)}

        for answers, expected, calls in ((('{"answer":"yes"}', '{"answer":"yes"}'), "yes", 2),
                                         (('{"answer":"yes"}', '{"answer":"no"}', '{"answer":"yes"}'), "yes", 3),
                                         (("瞎说", "{}", '{"answer":"maybe"}'), "no", 3)):
            gateway = Gateway(*answers)
            self.assertEqual(LLMColleague(gateway).judge("x", {}, ("yes", "no")), expected)
            self.assertEqual(gateway.calls, calls)


if __name__ == "__main__":
    unittest.main()

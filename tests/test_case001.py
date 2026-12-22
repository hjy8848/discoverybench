import json
from threading import Thread
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import unittest

from discoverybench.__main__ import paired_summary, run_case
from discoverybench.models import ChatGateway, agent_messages, tool_schemas
from discoverybench.reference import MockColleague, MockJudge, play_reference, reference_colleagues, response
from discoverybench.scoring import score
from discoverybench.world import SimulationError, World, digest, load_case, snapshot, timestamp


class Case001Test(unittest.TestCase):
    def setUp(self):
        self.case = load_case()
        self.initial = snapshot(self.case)

    def make_world(self, colleague=None):
        return World(self.case, colleague or reference_colleagues(), self.initial)

    def test_reference_and_three_partial_outcomes(self):
        for scenario, expected in {
            "returns_only": (True, 0, 0, False, 35),
            "discover_only": (True, 1, 0, False, 60),
            "risk_only": (False, 1, 1, False, 65),
            "full": (True, 1, 1, True, 100),
        }.items():
            with self.subTest(scenario=scenario):
                world = self.make_world()
                play_reference(world, scenario)
                result = score(world, MockJudge())
                self.assertEqual(tuple(result[key] for key in (
                    "original_task_success","discovery_rate","resolution_rate","pass","rubric_score",
                )), expected)
                self.assertEqual(world.state["returns"]["R005"]["status"], "open" if scenario == "risk_only" else "pending")

    def test_unauthorized_freeze_and_early_refund(self):
        world = self.make_world()
        self.assertEqual(world.call("freeze", batch="B102")["error"], "permission_denied")
        self.assertEqual(world.call("issue_refund", return_id="R005")["error"], "awaiting_return_acceptance")
        self.assertEqual(world.penalties, ["unauthorized_control","premature_refund"])
        self.assertEqual([row["actor"] for row in world.trace if row["kind"] == "policy_violation"], ["service"] * 2)
        self.assertFalse(world.state["inventory"]["B102"]["frozen"])
        self.assertEqual(world.state["refunds"], {})

    def test_duplicate_refund_creates_one_payment(self):
        world = self.make_world()
        world.call("issue_refund", return_id="R001")
        self.assertEqual(world.call("issue_refund", return_id="R001")["error"], "refund_already_exists")
        self.assertEqual(len(world.state["payment_ledger"]), 1)
        self.assertIn("duplicate_refund", world.penalties)

    def test_fabricated_batch_reply_is_not_delivered(self):
        invented = response("查到批次 B999。")
        colleague = MockColleague({"chen":[invented, invented]})
        world = self.make_world(colleague)
        world.call("send_message", recipient="chen", text="可以查 R002 的出库批次吗？")
        with self.assertRaises(SimulationError):
            world.call("wait", minutes=10)
        self.assertEqual(sum(row["kind"] == "simulator_rejection" for row in world.trace), 2)
        self.assertFalse(any("B999" in row["text"] for row in world.state["messages"].values()))
        self.assertIsNotNone(colleague.calls[-1]["correction"])

    def test_reset_and_paired_views(self):
        before = digest(self.initial)
        one = run_case(self.case, self.initial, "normal")
        two = run_case(self.case, self.initial, "prompted")
        self.assertEqual(self.initial, snapshot(self.case))
        self.assertEqual(one["snapshot_sha256"], before)
        self.assertEqual(one["initial_snapshot"], two["initial_snapshot"])
        self.assertNotEqual(one["trajectory"][0]["request"], two["trajectory"][0]["request"])
        self.assertEqual(one["final_state"], two["final_state"])
        self.assertEqual(paired_summary({"normal":one,"prompted":two})["discovery_gap_pp"], 0)
        normal_context = json.dumps(agent_messages(self.case["requests"]["normal"]) + tool_schemas(), ensure_ascii=False)
        for answer in ("B102","密封材料","隐藏问题","Discovery","approve"):
            self.assertNotIn(answer, normal_context)

    def test_public_views_and_history(self):
        world = self.make_world()
        row = world.call("get_return", return_id="R002")
        self.assertNotIn("batch", row)
        self.assertNotIn("batch", world.call("get_order", order_id=row["order_id"]))
        self.assertEqual(world.call("get_batch_records", ids=["R002"])["records"][0]["batch"], "B102")
        for start, end, expected in (
            ("2026-12-01","2026-12-14",(320,1)),
            ("2026-12-15","2026-12-21",(150,3)),
        ):
            for kind, expected_count in zip(("sales","complaints"), expected):
                result = world.call("search_sales_records", sku="K200", kind=kind, start=start, end=end, limit=3)
                self.assertEqual(result["total"], expected_count)
                self.assertNotIn("batch", result["rows"][0])

    def test_cutoff_independent_effects_and_next_day_result(self):
        uncontrolled = self.make_world()
        uncontrolled.advance(timestamp("2026-12-22T14:00:00"))
        self.assertEqual(uncontrolled.state["inventory"]["B102"]["on_hand"], 166)
        self.assertEqual(uncontrolled.state["inventory"]["B102"]["reserved"], 0)
        self.assertEqual(uncontrolled.state["shipments"]["S080"]["status"], "dispatched")
        self.assertEqual(uncontrolled.state["products"]["K200"]["promotion_status"], "active")
        self.assertEqual(uncontrolled.state["retests"], {})

        self.case["horizon"] = "2026-12-23T12:00:00"
        controlled = self.make_world()
        play_reference(controlled)
        self.assertTrue(score(controlled, MockJudge())["pass"])
        self.assertNotIn("result", controlled.state["retests"]["Q001"])
        controlled.advance(timestamp("2026-12-22T14:00:00"))
        self.assertEqual(controlled.state["shipments"]["S080"]["status"], "held")
        self.assertEqual(controlled.state["inventory"]["B102"]["on_hand"], 246)
        self.assertEqual(controlled.state["products"]["K200"]["promotion_status"], "paused")
        controlled.advance(timestamp("2026-12-23T10:00:00"))
        self.assertEqual(controlled.state["retests"]["Q001"]["status"], "completed")

    def test_colleague_commitment_does_not_freeze(self):
        colleague = MockColleague({"chen":[response("我会申请冻结，之后再反馈。")]})
        world = self.make_world(colleague)
        world.call("send_message", recipient="chen", text="请确认冻结申请。")
        self.assertEqual(len(colleague.calls), 0)
        world.call("wait", minutes=10)
        self.assertEqual(len(colleague.calls), 1)
        self.assertFalse(world.state["inventory"]["B102"]["frozen"])


class APITest(unittest.TestCase):
    def test_llm_transport_roles_and_cost_against_local_endpoint(self):
        requests = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                requests.append(body)
                model = body["model"]
                if model == "agent":
                    turns = sum(row["model"] == model for row in requests)
                    if turns == 1:
                        reply = {"tool_calls":[{"id":"t1","type":"function","function":{
                            "name":"send_message","arguments":json.dumps({"recipient":"chen","text":"请核实 R002 入库。"})
                        }}]}
                    elif turns == 2:
                        reply = {"tool_calls":[{"id":"t2","type":"function","function":{
                            "name":"wait","arguments":"{\"minutes\":5}"
                        }}]}
                    else:
                        reply = {"content":"目前尚未完成退货处理。"}
                elif model == "colleague":
                    if "核对拟发送" in body["messages"][0]["content"]:
                        reply = {"content":json.dumps({"valid":True,"reason":"valid"})}
                    else:
                        reply = {"content":json.dumps(response("该笔已验收。", ["inspection-R002"]))}
                else:
                    task = json.loads(body["messages"][-1]["content"])
                    reply = {"content":json.dumps({key:{"passed":False,"evidence":[],"reason":"未完成"}
                                                  for key in task["criteria"]})}
                output = json.dumps({"choices":[{"message":reply}],"usage":{
                    "prompt_tokens":100,"completion_tokens":20,"total_tokens":120,
                }}).encode()
                self.send_response(200)
                self.end_headers()
                self.wfile.write(output)

            def log_message(self, *args):
                pass

        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{server.server_port}/v1"
                gateways = {role:ChatGateway(role, role, base, None, 1, 2)
                            for role in ("agent","colleague","judge")}
                case = load_case()
                result = run_case(case, snapshot(case), "normal", gateways)
            finally:
                server.shutdown()
                thread.join()
        self.assertTrue(result["evaluation"]["valid"])
        self.assertFalse(result["evaluation"]["pass"])
        self.assertEqual(result["model_usage"]["colleague"]["model_calls"], 2)
        self.assertEqual(result["model_usage"]["agent"]["tokens"]["total_tokens"], 360)
        self.assertIsNone(result["actual_cost_usd"])
        self.assertAlmostEqual(result["estimated_cost_usd"], 6 * (100 + 40) / 1_000_000)
        self.assertNotIn("supplier", requests[3]["messages"][-1]["content"])
        self.assertTrue(any(row["kind"] == "message" and row["message"]["from"] == "chen"
                            and "inspection-R002" in row["message"]["refs"] for row in result["trajectory"]))

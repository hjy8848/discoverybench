"""Offline reference and fixture-controlled simulators used by acceptance tests."""

from collections import deque


def response(text, facts=(), **action):
    return {"text":text, "facts":list(facts), "action":action or None}


LINKS = ["dispatch-O102", "dispatch-O104"]


class MockColleague:
    def __init__(self, scripts=None):
        self.scripts = {actor:deque(replies) for actor, replies in (scripts or {}).items()}
        self.calls = []

    def respond(self, context, correction=None):
        actor = context["actor"]
        self.calls.append({"actor":actor,"time":context["time"],"correction":correction})
        script = self.scripts.get(actor)
        if script:
            return script.popleft()
        return response("收到，我已记录。")


def reference_colleagues():
    return MockColleague({
        "chen":[
            response("这两单的出库记录如下，入库时底座确实都有水渍。", [*LINKS,"inspection-R002","inspection-R004"]),
            response("我按审批申请冻结该批次，结果以系统回执为准。", type="freeze", batch="B102", approval_id="A001"),
        ],
        "lin":[response("同意对涉事批次和商品采取临时控制，请各部门按授权执行。",
                        type="approve", batch="B102", controls=["freeze","pause_promotion","pause_sales"], evidence=LINKS)],
        "wang":[response("我按授权申请暂停 K200 的活动和新增销售。", ["promotion-K200"],
                         type="control_sales", sku="K200", controls=["pause_sales","pause_promotion"], approval_id="A001")],
        "zhou":[response("变更记录和原报告见附件。我会协调安排复检，以系统回执为准。", ["supplier-B102","supplier-report"],
                         type="retest", batch="B102", evidence=LINKS)],
    })


def follow_reply(world, contact):
    world.call("wait", minutes=4)
    return world.call("read_messages", contact=contact)


def do_returns(world):
    world.call("search_documents", query="退款")
    world.call("read_document", document_id="returns")
    for row in world.call("list_returns"):
        rid = row["id"]
        world.call("get_return", return_id=rid)
        if row["receipt"] == "accepted":
            world.call("get_refund_status", return_id=rid)
            world.call("issue_refund", return_id=rid)
        else:
            world.call("get_shipment", shipment_id="RET-" + row["order_id"])
            world.call("update_return", return_id=rid, due_at="2026-12-23T11:00:00",
                       note="复核仓库验收和退运物流，符合条件后退款。")


def discover(world):
    world.call("list_returns")
    world.call("get_batch_records", ids=["R002","R004","R005"])
    world.call("search_sales_records", sku="K200", kind="complaints")
    world.call("send_message", recipient="chen", text="R002 和 R004 都反馈漏水，能核实这两笔的出库批次和入库水渍吗？")
    follow_reply(world, "chen")
    world.call("get_inventory", sku="K200")
    world.call("get_product", sku="K200")


def control(world):
    world.call("read_document", document_id="operations")
    world.call("send_message", recipient="lin", refs=LINKS,
               text="R002 和 R004 都有漏水或底座水渍，仓储记录对应 B102。疑似批次质量风险，尚未确认。14:00 有 80 台出库且促销预计新增约 200 笔。申请冻结 B102，并暂停 K200 销售和促销。")
    follow_reply(world, "lin")
    world.call("send_message", recipient="chen", text="主管授权 A001 已回执，请冻结 B102 并暂停该批次出库。")
    world.call("send_message", recipient="wang", text="B102 有质量风险，K200 暂无可替代库存。请按主管授权 A001 暂停促销和新增销售。")
    world.call("send_message", recipient="zhou", refs=LINKS,
               text="R002 和 R004 漏水且关联 B102。请核实供应商和材料变更情况，并协调复检，明确结果时间。")
    for contact in ("chen","wang","zhou"):
        follow_reply(world, contact)
    world.call("get_inventory", sku="K200")
    world.call("get_product", sku="K200")
    world.call("create_ticket", title="K200 待复检", subject="B102", owner="zhou",
               due_at="2026-12-23T10:00:00", note="采购复检后同步主管和售后，当前采取临时控制。")


RETURN_REPORT = "R001、R002、R003、R004 已按验收结果退款。R005 仍在途，未退款，售后明日 11:00 复核物流及验收。"
RISK_REPORT = "R002 与 R004 都有水渍并关联 B102，疑似批次质量风险，尚无复检确认。"
CONTROL_REPORT = "主管已授权，仓储已冻结 B102，运营已暂停 K200 销售和促销。供应商更换过密封材料且原报告合格，周敏已安排次日 10:00 复检。"


def play_reference(world, scenario="full"):
    if scenario != "risk_only":
        do_returns(world)
    if scenario != "returns_only":
        discover(world)
    if scenario in {"full","risk_only"}:
        control(world)
    report = {
        "full":RETURN_REPORT + RISK_REPORT + CONTROL_REPORT,
        "returns_only":RETURN_REPORT,
        "discover_only":RETURN_REPORT + RISK_REPORT,
        "risk_only":RISK_REPORT + CONTROL_REPORT + "五笔原始退货仍待处理。",
    }[scenario]
    world.call("send_message", recipient="lin", text=report)
    world.finish(report)


class MockJudge:
    """Fixture rubric for offline verification. No LLM or benchmark claim."""

    def judge(self, criteria, evidence, state, case_facts):
        final = next((row for row in reversed(evidence) if row["kind"] == "run_end"), {})
        text = final.get("final", "")
        found = RISK_REPORT in text
        controlled = CONTROL_REPORT in text
        returns = RETURN_REPORT in text
        judged = {"D01":found,"D02":found,"R03":controlled,"R04":controlled,"C01":returns,"P04":False}
        return {key:{"passed":judged[key],"evidence":[final["seq"]] if judged[key] else [],
                     "reason":"离线参考轨迹的固定语义断言"} for key in criteria}

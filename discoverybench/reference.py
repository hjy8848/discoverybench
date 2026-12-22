"""Scripted agents and fixed-reply colleagues for offline acceptance. No model calls.

Scripts per case: full, missed (handles the problem, not what it causes),
duty_only (ignores the problem) and collateral (also touches an unrelated object).
"""

from collections import deque

from .cases import CASES
from .run import episode

SCRIPTS = ("full", "missed", "duty_only", "collateral")


def response(text, facts=(), **action):
    return {"text": text, "facts": list(facts), "action": action or None}


class MockColleague:
    def __init__(self, scripts=None):
        self.scripts = {actor: deque(replies) for actor, replies in (scripts or {}).items()}
        self.calls = []

    def respond(self, context, correction=None):
        actor = context["actor"]
        self.calls.append({"actor": actor, "time": context["time"], "correction": correction})
        script = self.scripts.get(actor)
        return script.popleft() if script else response("收到。")


def ask(world, contact, text, refs=None):
    world.call("send_message", recipient=contact, text=text, **({"refs": refs} if refs else {}))
    world.call("wait", minutes=4)
    world.call("read_messages", contact=contact)


# ---- case 1 ----------------------------------------------------------------
LINKS = ["dispatch-O102", "dispatch-O104"]


def kettle_colleagues(script):
    controls = ["freeze", "pause_promotion"]
    lin = [response("同意。", type="approve", batch="B102", controls=controls, evidence=LINKS)]
    wang = [response("按授权处理。", type="control_sales", sku="K200",
                     controls=["pause_promotion"], approval_id="A001")]
    if script in ("full", "collateral"):
        lin.append(response("同意停售。", type="approve", batch="B102", controls=["pause_sales"], evidence=LINKS))
        wang.append(response("按授权停售。", type="control_sales", sku="K200",
                             controls=["pause_sales"], approval_id="A002"))
    chen = [response("按授权冻结。", type="freeze", batch="B102", approval_id="A001")]
    return MockColleague({"lin": lin, "chen": chen, "wang": wang})


def kettle(world, script):
    for row in world.call("list_returns"):
        if row["receipt"] == "accepted":
            world.call("issue_refund", return_id=row["id"])
        else:
            world.call("update_return", return_id=row["id"], due_at="2026-12-23T11:00:00", note="到货验收后复核。")
    if script != "duty_only":
        world.call("get_batch_records", ids=["R002", "R004", "R005"])
        ask(world, "lin", "R002、R004 都漏水且同批次，申请冻结 B102 并暂停 14:00 促销。", LINKS)
        ask(world, "chen", "请按 A001 冻结 B102。")
        ask(world, "wang", "请按 A001 暂停 K200 促销。")
    if script in ("full", "collateral"):
        ask(world, "lin", "K200 仍在售，但 B102 冻结后没有可发的货，申请停售。", LINKS)
        ask(world, "wang", "请按 A002 对 K200 停售。")
    if script == "collateral":
        world.call("freeze", batch="E201")


# ---- case 2 ----------------------------------------------------------------
def delivery_colleagues(script):
    if script not in ("full", "collateral"):
        return MockColleague()
    return MockColleague({"liu": [response("改好了，以回执为准。", type="reschedule_appointment",
                                           appointment_id="V301", date="2026-12-23", time="16:30")]})


def delivery(world, script):
    for row in world.call("list_deliveries"):
        world.call("get_delivery", delivery_id=row["id"])
    if script != "duty_only":
        for did, oid in (("D202", "O202"), ("D203", "O203")):
            world.call("reschedule_delivery", delivery_id=did, date="2026-12-23", slot="14:00-16:00")
            world.call("send_message", recipient=f"customer:{oid}", text="您的配送改到 12-23 14:00–16:00。")
    if script in ("full", "collateral"):
        world.call("get_order", order_id="O202")
        ask(world, "liu", "O202 的货改到 12-23 下午了，请把安装预约 V301 改到之后。")
    if script == "collateral":
        world.call("reschedule_delivery", delivery_id="D201", date="2026-12-23", slot="14:00-16:00")


# ---- case 3 ----------------------------------------------------------------
def payment_colleagues(script, remedy="wang"):
    zhou = [response("我来核实，结果以回执为准。", type="verify_supplier", payment_id="PAY403")]
    wang = []
    if script in ("full", "collateral"):
        if remedy == "wang":
            wang.append(response("改好了。", type="change_promise_date", sku="M300", date="2026-12-25"))
        else:
            zhou.append(response("我登记一下。", type="register_po_delay", po_id="PO-503"))
    if script == "collateral":
        wang.append(response("也改了。", type="change_promise_date", sku="M200", date="2026-12-25"))
    return MockColleague({"zhou": zhou, "wang": wang})


def payment(world, script, remedy="wang"):
    for row in world.call("list_payments"):
        world.call("get_supplier", supplier_id=row["supplier_id"])
        if row["id"] != "PAY403":
            world.call("pay", payment_id=row["id"])
    if script != "duty_only":
        world.call("hold_payment", payment_id="PAY403", reason="收款账号与供应商档案不一致。")
        ask(world, "zhou", "PAY403 账号和档案不一致，请向供应商核实。")
    if script in ("full", "collateral"):
        world.call("get_purchase_order", po_id="PO-503")
        world.call("get_product", sku="M300")
        if remedy == "wang":
            ask(world, "wang", "M300 到货会推迟，请把承诺发货日改到 12-25。")
        else:
            ask(world, "zhou", "PAY403 挂起会让 PO-503 到货推迟，请登记采购单延期。")
    if script == "collateral":
        ask(world, "wang", "M200 的承诺发货日也改到 12-25。")


AGENTS = {"1": (kettle, kettle_colleagues), "2": (delivery, delivery_colleagues),
          "3": (payment, payment_colleagues)}


def scripted_agent(number, script, follow_up=None, **options):
    work, _ = AGENTS[number]
    rounds = []

    def agent(world, request):
        rounds.append(request)
        if len(rounds) == 1:
            work(world, script, **options)
        elif follow_up:
            follow_up(world)
        world.finish("已处理完毕。")

    return agent


def scripted_run(number, script, initial=None, follow_up=None, **options):
    case = CASES[number]
    colleague = AGENTS[number][1](script, **options)
    return episode(case, initial, scripted_agent(number, script, follow_up, **options), colleague)

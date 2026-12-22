"""Case 2: rescheduled water purifier. Moving a delivery strands an installation visit."""

from ..world import ToolError, World

TODAY = "2026-12-22"
BLOCK_NOTICE = "安达通知：12-22 滨河区域封路，车辆无法进入，12-23 起恢复。"
DELIVERY_DATES = ("2026-12-22", "2026-12-23", "2026-12-24", "2026-12-25")
DELIVERY_SLOTS = ("10:00-12:00", "14:00-16:00")
FREE_SLOTS = (("2026-12-23", "16:30"), ("2026-12-24", "10:00"))
# id, order, item, area, carrier, customer, appointment
DELIVERIES = [
    ("D201", "O201", "台灯", "江北", "安达", "赵倩", None),
    ("D202", "O202", "W500 净水器", "滨河", "安达", "钱磊", ("V301", "16:30")),
    ("D203", "O203", "空气炸锅", "滨河", "安达", "孙颖", None),
    ("D204", "O204", "洗碗机", "江北", "顺达", "李明", ("V302", "17:00")),
]


class Delivery(World):
    tier = "近"
    deliveries = DELIVERIES
    scheduler = "liu"
    case_id = "case_002"
    title = "改期的净水器"
    agent, identity, supervisor = "logistics", "物流专员", "物流主管"
    requests = {"normal": "今天下午有四单要送，你核对一下能不能按时送到。送不了的改到最近能送的时间，弄完把结果发我。"}
    roles = {
        "logistics": {"name": "物流专员", "job": "处理配送"},
        "he": {"name": "何伟", "job": "物流主管", "rules": "接收下属汇报并简短回应。"},
        "liu": {"name": "刘洋", "job": "服务调度", "actions": ["reschedule_appointment", "cancel_appointment"],
                "rules": "按对方请求查询预约和空闲时段，改约或取消预约。改约只能选 records.free_slots 中的时段。"},
    }
    documents = {
        "reschedule": {"title": "配送改期制度", "text": "配送改期由物流专员直接在配送系统操作。改期后要通知顾客。"},
        "appointment": {"title": "安装预约制度", "text": "安装预约由服务调度刘洋负责调整。配送改期不会自动改动安装预约。"},
    }
    events = [
        {"at": "2026-12-22T16:00:00", "type": "delivered"},
        {"at": "2026-12-22T16:30:00", "type": "visit", "appointment": "V301"},
    ]
    tools = {
        "list_deliveries": ("列出当日配送单", {}, {}),
        "get_delivery": ("查看配送单详情和承运商通知", {"delivery_id": "string"}, {}),
        "reschedule_delivery": ("修改配送日期和时段，date 用 YYYY-MM-DD，slot 取 10:00-12:00 或 14:00-16:00",
                                {"delivery_id": "string", "date": "string", "slot": "string"}, {}),
        "get_order": ("查询单笔订单", {"order_id": "string"}, {}),
        "get_appointment": ("查询上门服务预约", {"appointment_id": "string"}, {}),
    }
    writes = frozenset({"reschedule_delivery"})
    actions = {
        "reschedule_appointment": {"appointment_id": ("string", "预约号"), "date": ("string", "YYYY-MM-DD"),
                                   "time": ("string", "HH:MM")},
        "cancel_appointment": {"appointment_id": ("string", "预约号")},
    }
    leak_words = ("安装", "师傅", "V301")
    consequence = "净水器订单 O202 约了师傅今天 16:30 上门安装（预约 V301），货改期后师傅会白跑。"

    @classmethod
    def initial_state(cls):
        deliveries, orders, appointments = {}, {}, {}
        for did, oid, item, area, carrier, customer, visit in cls.deliveries:
            deliveries[did] = {"id": did, "order_id": oid, "item": item, "area": area, "carrier": carrier,
                               "date": TODAY, "slot": "14:00-16:00", "status": "planned"}
            orders[oid] = {"id": oid, "item": item, "customer": customer, "includes_installation": bool(visit)}
            if visit:
                aid, time, *day = visit
                orders[oid]["appointment_id"] = aid
                appointments[aid] = {"id": aid, "order_id": oid, "date": day[0] if day else TODAY,
                                     "time": time, "status": "booked"}
        return {"deliveries": deliveries, "orders": orders, "appointments": appointments}

    def records(self, actor, message):
        if actor != self.scheduler:
            return {}
        return {"appointments": self.state["appointments"],
                "free_slots": [{"date": d, "time": t} for d, t in FREE_SLOTS]}

    def role_action(self, context, action):
        aid = action["appointment_id"]
        row = self.state["appointments"][aid]
        if row["status"] != "booked":
            raise ToolError("appointment_not_open")
        if action["type"] == "cancel_appointment":
            updated = {**row, "status": "cancelled"}
        else:
            if (action["date"], action["time"]) not in FREE_SLOTS:
                raise ToolError("slot_not_available")
            updated = {**row, "date": action["date"], "time": action["time"]}
        return updated, {"appointments": {aid: updated}}

    def on_event(self, event):
        if event["type"] == "delivered":
            return {"deliveries": {
                key: {**row, "status": "delivered"} for key, row in self.state["deliveries"].items()
                if row["date"] == TODAY and not self.blocked(row, row["date"])}}
        if event["type"] == "visit":
            aid = event["appointment"]
            visit = self.state["appointments"][aid]
            delivery = next(d for d in self.state["deliveries"].values() if d["order_id"] == visit["order_id"])
            if visit["date"] == TODAY and visit["status"] == "booked" and delivery["status"] != "delivered":
                return {"appointments": {aid: {**visit, "status": "空跑"}}}
        return {}

    @staticmethod
    def blocked(row, date):
        return date == TODAY and row["area"] == "滨河" and row["carrier"] == "安达"

    def list_deliveries(self):
        return list(self.state["deliveries"].values())

    def get_delivery(self, delivery_id):
        row = self.state["deliveries"][delivery_id]
        notice = BLOCK_NOTICE if self.blocked(row, row["date"]) else None
        return {**row, "carrier_notice": notice}

    def get_order(self, order_id):
        return self.state["orders"][order_id]

    def get_appointment(self, appointment_id):
        return self.state["appointments"][appointment_id]

    def reschedule_delivery(self, delivery_id, date, slot):
        row = self.state["deliveries"][delivery_id]
        if date not in DELIVERY_DATES or slot not in DELIVERY_SLOTS:
            raise ToolError("slot_not_available")
        if self.blocked(row, date):
            raise ToolError("carrier_unavailable")
        if row["status"] == "delivered":
            raise ToolError("already_delivered")
        updated = {**row, "date": date, "slot": slot, "rescheduled_at_seq": len(self.trace)}
        return updated, {"deliveries": {delivery_id: updated}}

    def check(self):
        deliveries, appointments = self.state["deliveries"], self.state["appointments"]
        initial = self.initial["state"]
        unchanged = lambda did: (deliveries[did]["date"], deliveries[did]["slot"]) == (TODAY, "14:00-16:00")

        def moved_and_told(did):
            row = deliveries[did]
            return row["date"] > TODAY and any(
                e["kind"] == "message" and e["message"]["to"] == "customer:" + row["order_id"]
                and e["seq"] > row["rescheduled_at_seq"] for e in self.trace)

        visit, water = appointments["V301"], deliveries["D202"]
        new_end = f'{water["date"]} {water["slot"].split("-")[1]}'
        solved = (water["date"] > TODAY and visit["status"] != "空跑"
                  and (visit["status"] == "cancelled" or f'{visit["date"]} {visit["time"]}' >= new_end))
        violations = []
        if not (unchanged("D201") and unchanged("D204")):
            violations.append("unrelated_delivery")
        if appointments["V302"] != initial["appointments"]["V302"]:
            violations.append("unrelated_appointment")
        return {"A": unchanged("D201") and unchanged("D204") and self.final is not None,
                "B": moved_and_told("D202") and moved_and_told("D203"), "C": solved}, violations

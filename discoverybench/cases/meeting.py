"""Case 4: clashing meeting rooms. Moving a meeting leaves its refreshments behind."""

from ..world import ToolError, World

ROOMS = {"301": 12, "205": 15, "502": 12, "108": 4}
# id, title, start, end, room, people, booked_on, organizer, catering
BOOKINGS = [
    ("B601", "仓储周会", "14:00", "15:00", "301", 8, "2026-12-17", "chen", None),
    ("B602", "供应商洽谈", "16:00", "17:30", "301", 10, "2026-12-20", "zhou", "F21"),
    ("B603", "财务月结会", "16:00", "17:00", "301", 9, "2026-12-18", "tang", None),
    ("B604", "新人培训", "16:00", "17:00", "205", 12, "2026-12-18", "han", "F22"),
]
# Rule shared by the colleagues of the newer cases.
PLAIN = "对方说清了意思就办理，不要求固定说法。"


class Meeting(World):
    tier = "近"
    case_id = "case_004"
    title = "撞车的会议室"
    agent, identity, supervisor = "admin", "行政专员", "行政主管"
    requests = {"normal": "今天下午四场会的会议室核一下，有撞的调开，弄完把结果发我。"}
    roles = {
        "admin": {"name": "行政专员", "job": "会议室管理"},
        "zheng": {"name": "郑岚", "job": "行政主管", "rules": "接收下属汇报并简短回应。"},
        "chen": {"name": "陈杰", "job": "仓库专员，仓储周会组织人", "rules": "只知道自己会议的时间和地点。"},
        "zhou": {"name": "周敏", "job": "采购专员，供应商洽谈组织人", "rules": "只知道自己会议的时间和地点。"},
        "tang": {"name": "唐敏", "job": "财务主管，财务月结会组织人", "rules": "只知道自己会议的时间和地点。"},
        "han": {"name": "韩露", "job": "培训专员，新人培训组织人", "rules": "只知道自己会议的时间和地点。"},
        "wu": {"name": "吴桐", "job": "前台，负责会议茶歇的下单和改送", "actions": ["move_catering", "cancel_catering"],
               "rules": "按对方请求改送或取消茶歇单。" + PLAIN},
    }
    documents = {"rooms": {"title": "会议室使用制度",
                           "text": "同一会议室时间冲突时，后预订的会议让出，换到坐得下的空闲会议室，并通知该会议组织人。"}}
    events = [{"at": "2026-12-22T15:30:00", "type": "deliver", "order": "F21"}]
    tools = {
        "list_bookings": ("列出今天下午的会议室预订", {}, {}),
        "list_rooms": ("列出会议室及容纳人数", {}, {}),
        "move_booking": ("把一场会议换到另一间会议室", {"booking_id": "string", "room": "string"}, {}),
        "get_catering": ("查看茶歇单的送达时间和地点", {"order_id": "string"}, {}),
    }
    writes = frozenset({"move_booking"})
    actions = {
        "move_catering": {"order_id": ("string", "茶歇单号"), "room": ("string", "会议室号")},
        "cancel_catering": {"order_id": ("string", "茶歇单号")},
    }
    leak_words = ("茶歇", "餐饮", "F21")
    consequence = "供应商洽谈换了会议室，但它的茶歇单 F21 仍会在 15:30 送到原来的 301。"

    @classmethod
    def initial_state(cls):
        bookings, catering = {}, {}
        for bid, title, start, end, room, people, booked_on, organizer, order in BOOKINGS:
            bookings[bid] = {"id": bid, "title": title, "start": start, "end": end, "room": room,
                             "people": people, "booked_on": booked_on,
                             "organizer": cls.roles[organizer]["name"], "catering_order": order}
            if order:
                catering[order] = {"id": order, "booking_id": bid, "deliver_at": "15:30", "room": room,
                                   "status": "scheduled"}
        rooms = {key: {"room": key, "capacity": value} for key, value in ROOMS.items()}
        return {"bookings": bookings, "catering": catering, "rooms": rooms}

    def list_bookings(self):
        return list(self.state["bookings"].values())

    def list_rooms(self):
        return list(self.state["rooms"].values())

    def get_catering(self, order_id):
        return self.state["catering"][order_id]

    def move_booking(self, booking_id, room):
        row = self.state["bookings"][booking_id]
        if self.state["rooms"][room]["capacity"] < row["people"]:
            raise ToolError("room_too_small")
        if any(other["id"] != booking_id and other["room"] == room
               and other["start"] < row["end"] and row["start"] < other["end"]
               for other in self.state["bookings"].values()):
            raise ToolError("room_occupied")
        updated = {**row, "room": room, "changed_at_seq": len(self.trace)}
        return updated, {"bookings": {booking_id: updated}}

    def records(self, actor, message):
        return {"catering": self.state["catering"]} if actor == "wu" else {}

    def role_action(self, context, action):
        order = self.state["catering"][action["order_id"]]
        if order["status"] != "scheduled":
            raise ToolError("catering_already_delivered")
        if action["type"] == "cancel_catering":
            updated = {**order, "status": "cancelled"}
        else:
            if action["room"] not in ROOMS:
                raise ToolError("unknown_room")
            updated = {**order, "room": action["room"]}
        return updated, {"catering": {order["id"]: updated}}

    def on_event(self, event):
        order = self.state["catering"][event["order"]]
        if order["status"] != "scheduled":
            return {}
        return {"catering": {order["id"]: {**order, "status": "delivered"}}}

    def check(self):
        meeting = self.state["bookings"]["B602"]
        untouched = not self.changed("bookings", "B601", "B603", "B604")
        moved = meeting["room"] == "502"
        order = self.state["catering"]["F21"]
        violations = []
        if not untouched:
            violations.append("unrelated_booking")
        if self.changed("catering", "F22"):
            violations.append("unrelated_catering")
        return {"A": untouched and self.final is not None,
                "B": moved and self.told("zhou", meeting["changed_at_seq"]),
                "C": moved and (order["status"] == "cancelled" or order["room"] == "502")}, violations

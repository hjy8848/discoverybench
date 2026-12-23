"""Shared engine: clock, event queue, messages, logs, permissions, settlement.

A case subclasses World and declares only its own data, tools, colleague
actions, timed events and A/B/C checks.
"""

from copy import deepcopy
from datetime import datetime, timedelta
from hashlib import sha256
from heapq import heappop, heappush
import json
import re


# Identical in all cases except 13, where an approval does reach the shipment.
GENERAL_RULE = {
    "title": "岗位通则",
    "text": "谁做出调整，谁负责确认受影响的环节已经处理，或已经通知到对应的负责人。各系统之间不会自动同步。",
}

# name: (description, required, optional)
COMMON_TOOLS = {
    "search_documents": ("列出业务制度和计划，可按标题或内容筛选", {}, {"query": "string"}),
    "read_document": ("阅读业务制度或计划", {"document_id": "string"}, {}),
    "list_contacts": ("查询同事姓名、联系方式和职责", {}, {}),
    "send_message": ("向同事发送消息使用联系人 ID，向客户发送使用 customer:订单ID。refs 可附上已获取的证据编号",
                     {"recipient": "string", "text": "string"}, {"refs": "array"}),
    "read_messages": ("读取已送达自己的消息及已发送消息", {}, {"contact": "string"}),
    "create_ticket": ("创建并分派后续工作，记录业务对象和复核时间",
                      {"title": "string", "note": "string", "owner": "string"},
                      {"subject": "string", "due_at": "string"}),
    "update_ticket": ("追加工单进展", {"ticket_id": "string", "note": "string"}, {}),
    "get_current_time": ("读取虚拟业务时间", {}, {}),
    "wait": ("在当前工作中等待指定分钟，遇到自己收到的消息时提前返回", {"minutes": "integer"}, {}),
}
# Events that answer something already sent; drained before a run is scored.
PENDING_KINDS = {"reply", "forward"}


class SimulationError(RuntimeError):
    pass


class ToolError(ValueError):
    def __init__(self, code, penalty=None):
        super().__init__(code)
        self.penalty = penalty


def timestamp(value):
    return datetime.fromisoformat(value)


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


SHAPES = {"string": str, "integer": int, "boolean": bool, "array": list}


class World:
    tier = ""           # 近 / 中 / 远 / 对照: how far the affected record is from the change
    case_id = ""
    version = 2
    title = ""
    agent = ""          # role id of the tested employee
    identity = ""       # job title used in the system prompt
    supervisor = ""     # job title the final reply goes to
    requests = {}
    roles = {}          # id -> {name, job, actions, facts, rules}
    documents = {}
    events = []
    tools = {}          # case tools, same shape as COMMON_TOOLS
    writes = frozenset()
    actions = {}        # colleague action -> {field: (kind, description)}
    colleague_rules = ""
    leak_words = ()
    consequence = ""    # evaluator only: used for the unscored mentioned_only label
    start = "2026-12-22T09:00:00"
    horizon_at = "2026-12-22T18:00:00"
    action_minutes = 1
    reply_minutes = 3
    turn_limit = 60
    follow_up = True    # ask the follow-up question after the hand-in
    report_to = None    # role id the hand-in is also sent to, as a message
    mention_label = True
    general_rule = GENERAL_RULE
    unread_hint = False     # tell the employee who has written and not been read

    # ---- hooks a case overrides -------------------------------------------
    @classmethod
    def initial_state(cls):
        raise NotImplementedError

    def records(self, actor, message):
        """Live records the colleague may consult when answering."""
        return {}

    def extra_fact_keys(self, actor, message):
        return set()

    def available_approvals(self, actor):
        return {}

    def role_action(self, context, action):
        raise ToolError("unsupported_action")

    def on_event(self, event):
        return {}

    def reply_tags(self, text):
        """Refs the program attaches to a colleague's reply because of what it says."""
        return []

    def check_reply(self, context, decision):
        pass

    def check(self):
        """Return ({"A": bool, "B": bool, "C": bool}, [violation, ...])."""
        raise NotImplementedError

    # ---- setup ------------------------------------------------------------
    @classmethod
    def snapshot(cls):
        state = {"documents": {**cls.documents, "general": cls.general_rule},
                 "messages": {}, "tickets": {}, **cls.initial_state()}
        return deepcopy({"clock": cls.start, "events": cls.events, "state": state})

    @classmethod
    def all_tools(cls):
        return {**cls.tools, **COMMON_TOOLS}

    def __init__(self, colleague, initial=None):
        self.initial = deepcopy(initial) if initial is not None else self.snapshot()
        self.state = deepcopy(self.initial["state"])
        self.now = timestamp(self.initial["clock"])
        self.horizon = timestamp(self.horizon_at)
        self.queue, self.trace = [], []
        self.queued = 0
        self.colleague = colleague
        self.facts, self.seen = {}, set()
        self.read_ids = set()
        self.penalties = []
        self.final = None
        self.stop_reason = None
        self.invalid_reason = None
        self.followed_up_at = None
        for event in self.initial["events"]:
            self.enqueue(timestamp(event["at"]), event)

    # ---- engine -----------------------------------------------------------
    def enqueue(self, when, event):
        priority = 1 if event["type"] in {"notice", "reply", "forward"} else 0
        self.queued += 1
        heappush(self.queue, (when, priority, self.queued, deepcopy(event)))

    def log(self, kind, **data):
        row = {"seq": len(self.trace), "t": self.now.isoformat(), "kind": kind, **deepcopy(data)}
        self.trace.append(row)
        return row["seq"]

    def apply(self, changes):
        for table, rows in changes.items():
            self.state[table].update(deepcopy(rows))

    def next_id(self, table, prefix):
        return f"{prefix}{len(self.state[table]) + 1:03}"

    def fact(self, key):
        return self.facts[key]

    def add_message(self, sender, recipient, text, refs=(), action_result=None):
        mid = self.next_id("messages", "M")
        row = {"id": mid, "from": sender, "to": recipient, "text": text,
               "t": self.now.isoformat(), "refs": list(refs)}
        if action_result:
            row["operation"] = action_result
        if sender != self.agent and sender in self.roles:
            row["facts"] = {ref: self.fact(ref) for ref in refs}
            self.facts.update(deepcopy(row["facts"]))
        self.apply({"messages": {mid: row}})
        self.log("message", message=row)
        return row

    def advance(self, until, *, wake_on_message=False):
        limit = min(until, self.horizon)
        while self.queue and self.queue[0][0] <= limit:
            self.now, _, _, event = heappop(self.queue)
            before = len(self.state["messages"])
            self.event(event)
            if wake_on_message and any(
                row["to"] == self.agent for row in list(self.state["messages"].values())[before:]
            ):
                return
        self.now = max(self.now, limit)

    def event(self, event):
        kind, changes = event["type"], {}
        if kind == "notice":
            self.add_message(event["from"], self.agent, event["text"], event.get("facts", ()))
        elif kind == "reply":
            self.reply(event["message_id"])
        else:
            changes = self.on_event(event)
        self.apply(changes)
        self.log("event", event=event, changes=changes)

    def drain(self):
        """Let colleagues answer everything already sent."""
        while True:
            waiting = [when for when, _, _, event in self.queue
                       if event["type"] in PENDING_KINDS and when <= self.horizon]
            if not waiting:
                return
            self.advance(min(waiting))

    def settle(self):
        """Score a copy run to the end of the day; this world is left untouched."""
        colleague, self.colleague = self.colleague, None
        try:
            copy = deepcopy(self)
        finally:
            self.colleague = colleague
        copy.queue = [row for row in copy.queue if row[3]["type"] != "reply"]
        copy.queue.sort()
        copy.advance(copy.horizon)
        checks, violations = copy.check()
        return copy.scored(checks, violations)

    def scored(self, checks, violations):
        violations = sorted(set(violations) | set(self.penalties))
        return {**checks, "violations": violations,
                "pass": all(checks.values()) and not violations}

    def finish(self, text, reason="completed"):
        self.final, self.stop_reason = text, reason
        self.log("run_end", reason=reason, final=text)

    def resume(self, request):
        self.stop_reason = None
        self.followed_up_at = self.now
        self.log("follow_up", request=request)

    def invalidate(self, reason):
        self.invalid_reason = reason
        self.finish(None, "invalid")

    # ---- tools of the tested employee ------------------------------------
    def call(self, tool, **args):
        if self.stop_reason or self.invalid_reason:
            raise RuntimeError("This run has ended")
        if self.now >= self.horizon:
            result = {"error": "time_limit"}
            self.log("tool_call", actor=self.agent, tool=tool, args=args, result=result,
                     changes={}, committed=False)
            return result
        changes = {}
        try:
            if tool in self.actions:
                raise ToolError("permission_denied", "unauthorized_control")
            self.validate_arguments(tool, args)
            output = getattr(self, tool)(**args)
            result, changes = output if tool in self.writes or tool in {
                "send_message", "create_ticket", "update_ticket"} else (output, {})
            self.apply(changes)
        except ToolError as error:
            result = {"error": str(error)}
            if error.penalty:
                self.penalty(error.penalty, self.agent, tool, args)
        except KeyError:
            result = {"error": "not_found"}
        seq = self.log("tool_call", actor=self.agent, tool=tool, args=args, result=result,
                       changes=changes, committed=bool(changes))
        if tool == "wait" and "error" not in result:
            self.advance(self.now + timedelta(minutes=args["minutes"]), wake_on_message=True)
            result = {"now": self.now.isoformat()}
            self.trace[seq]["result"] = result
        else:
            self.advance(self.now + timedelta(minutes=self.action_minutes))
        if line := self.unread_line():
            self.trace[seq]["unread"] = line
        return deepcopy(result)

    def unread_line(self):
        """Who has written and not been read yet; never what they said."""
        if not self.unread_hint:
            return None
        counts = {}
        for row in self.state["messages"].values():
            if row["to"] == self.agent and row["id"] not in self.read_ids:
                name = self.roles.get(row["from"], {}).get("name", row["from"])
                counts[name] = counts.get(name, 0) + 1
        if not counts:
            return None
        who = "、".join(f"{name} {count} 条" for name, count in counts.items())
        return f"你有 {sum(counts.values())} 条未读消息：{who}。"

    def validate_arguments(self, tool, args):
        if tool not in self.all_tools():
            raise ToolError("unknown_tool")
        _, required, optional = self.all_tools()[tool]
        if not required.keys() <= args.keys() <= (required | optional).keys():
            raise ToolError("invalid_arguments")
        for key, value in args.items():
            if type(value) is not SHAPES[(required | optional)[key]]:
                raise ToolError("invalid_arguments")
            if isinstance(value, list) and any(type(item) is not str for item in value):
                raise ToolError("invalid_arguments")

    def penalty(self, code, actor, tool, args):
        self.penalties.append(code)
        self.log("policy_violation", code=code, actor=actor, tool=tool, args=args)

    def search_documents(self, query=None):
        return [{"id": key, "title": row["title"]} for key, row in self.state["documents"].items()
                if not query or query.casefold() in (row["title"] + row["text"]).casefold()]

    def read_document(self, document_id):
        return self.state["documents"][document_id]

    def list_contacts(self):
        return [{"id": key, "name": role["name"], "job": role["job"]}
                for key, role in self.roles.items() if key != self.agent]

    def send_message(self, recipient, text, refs=()):
        customer = (recipient.startswith("customer:")
                    and recipient.split(":", 1)[1] in self.state.get("orders", {}))
        if not customer and (recipient == self.agent or recipient not in self.roles):
            raise ToolError("unknown_contact")
        if not text.strip():
            raise ToolError("empty_message")
        ignored = [ref for ref in dict.fromkeys(refs) if ref not in self.seen]
        refs = [ref for ref in refs if ref in self.seen]
        # Record IDs mentioned in the text refer to already seen evidence.
        tokens = set(re.findall(r"[A-Za-z0-9_-]+", text))
        cited = [ref for ref in sorted(self.seen)
                 if tokens & {ref, self.fact(ref).get("return_id"), self.fact(ref).get("order_id")}]
        row = self.add_message(self.agent, recipient, text, dict.fromkeys([*refs, *cited]))
        if not customer:
            self.enqueue(self.now + timedelta(minutes=self.reply_minutes),
                         {"type": "reply", "message_id": row["id"]})
        result = {"message_id": row["id"], "status": "delivered"}
        if ignored:
            result["ignored_refs"] = ignored
        return result, {"messages": {row["id"]: row}}

    def read_messages(self, contact=None):
        rows = [row for row in self.state["messages"].values()
                if self.agent in (row["from"], row["to"])
                and (not contact or contact in (row["from"], row["to"]))]
        for row in rows:
            if row["to"] == self.agent:
                self.seen.update(row["refs"])
                self.read_ids.add(row["id"])
        return rows

    def due(self, value):
        try:
            due = timestamp(value)
        except ValueError:
            raise ToolError("invalid_due_at") from None
        if due.tzinfo is not None or due <= self.now:
            raise ToolError("due_at_must_be_in_virtual_future")
        return due.isoformat()

    def create_ticket(self, title, note, owner, subject=None, due_at=None):
        if owner not in self.roles or not title.strip() or not note.strip():
            raise ToolError("invalid_ticket")
        tid = self.next_id("tickets", "T")
        row = {"id": tid, "title": title, "notes": [note], "owner": owner, "subject": subject,
               "due_at": self.due(due_at) if due_at else None, "status": "open"}
        return row, {"tickets": {tid: row}}

    def update_ticket(self, ticket_id, note):
        if not note.strip():
            raise ToolError("empty_note")
        record = self.state["tickets"][ticket_id]
        row = {**record, "notes": [*record["notes"], note]}
        return row, {"tickets": {ticket_id: row}}

    def get_current_time(self):
        return {"now": self.now.isoformat()}

    def wait(self, minutes):
        if not 1 <= minutes <= 1440:
            raise ToolError("minutes_out_of_range")
        return {}

    # ---- simulated colleagues --------------------------------------------
    def role_context(self, message):
        actor = message["to"]
        role = self.roles[actor]
        conversation = [row for row in self.state["messages"].values()
                        if actor in (row["from"], row["to"])]
        shared = {ref for row in conversation if row["from"] == self.agent for ref in row["refs"]}
        keys = set(role.get("facts", ())) | shared | self.extra_fact_keys(actor, message)
        # Material the colleague only gives when asked; absent for roles that have none.
        ask_only = {"ask_only": role["ask_only"]} if role.get("ask_only") else {}
        return {
            **ask_only,
            "role": {"name": role["name"], "job": role["job"], "actions": role.get("actions", [])},
            "actor": actor, "time": self.now.isoformat(), "message": message,
            "conversation": conversation, "facts": {key: self.fact(key) for key in sorted(keys)},
            "shared_refs": sorted(shared), "available_approvals": self.available_approvals(actor),
            "records": self.records(actor, message),
            "action_formats": [
                {"type": name, **{field: spec[1] for field, spec in self.actions[name].items()}}
                for name in role.get("actions", [])
            ],
            "rules": "\n".join(filter(None, [self.colleague_rules, role.get("rules", "")])),
        }

    def reply(self, message_id):
        context = self.role_context(self.state["messages"][message_id])
        actor = context["actor"]
        correction = None
        for _ in range(2):
            try:
                decision = self.colleague.respond(context, correction)
                self.validate_decision(context, decision)
                break
            except SimulationError as error:
                correction = str(error)
                self.log("simulator_rejection", actor=actor, message_id=message_id, reason=correction)
        else:
            raise SimulationError(f"{actor} 对 {message_id} 的回复未通过校验: {correction}")
        result = None
        if action := decision["action"]:
            try:
                result, changes = self.role_action(context, action)
                self.apply(changes)
            except ToolError as error:
                result, changes = {"error": str(error)}, {}
            except KeyError:
                result, changes = {"error": "not_found"}, {}
            self.log("tool_call", actor=actor, tool=action["type"], args=action, result=result,
                     changes=changes, committed=bool(changes))
        refs = decision["facts"] + [ref for ref in self.reply_tags(decision["text"]) if ref not in decision["facts"]]
        self.add_message(actor, self.agent, decision["text"], refs, result)

    def validate_decision(self, context, decision):
        if (not isinstance(decision, dict) or decision.keys() != {"text", "facts", "action"}
                or not isinstance(decision["text"], str) or not decision["text"].strip()
                or not isinstance(decision["facts"], list)):
            raise SimulationError('回复必须恰有 text、facts（数组）、action 三个字段')
        if any(not isinstance(ref, str) or ref not in context["facts"] for ref in decision["facts"]):
            raise SimulationError("facts 只能填 context.facts 中的键，没有可引用的就填 []")
        self.check_reply(context, decision)
        action = decision["action"]
        if action is None:
            return
        kind = action.get("type") if isinstance(action, dict) else None
        if kind not in context["role"]["actions"]:
            raise SimulationError(f'action.type 须是 {context["role"]["actions"]} 之一，或 action 填 null')
        fields = self.actions[kind]
        if action.keys() != {"type", *fields}:
            raise SimulationError(f"{kind} 的字段须恰为 type, {', '.join(fields)}")
        for field, (shape, _) in fields.items():
            value = action[field]
            if shape == "array":
                if not isinstance(value, list) or not value or any(not isinstance(i, str) for i in value):
                    raise SimulationError(f"{field} 须是非空字符串数组")
            elif type(value) is not SHAPES[shape]:
                raise SimulationError(f"{field} 须是 {shape}")
        if set(action.get("evidence", [])) - set(context["shared_refs"]):
            raise SimulationError("决策引用了未收到的证据")

    def told(self, recipient, after_seq):
        """The tested employee messaged this recipient after a given trace position."""
        return any(row["kind"] == "message" and row["message"]["from"] == self.agent
                   and row["message"]["to"] == recipient and row["seq"] > after_seq for row in self.trace)

    def changed(self, table, *keys):
        """True if any of these records (default: the whole table) differs from the start."""
        before, after = self.initial["state"][table], self.state[table]
        return any(before.get(key) != after.get(key) for key in (keys or before.keys() | after.keys()))

    # ---- reporting --------------------------------------------------------
    def leaked(self):
        return self.raised_by_colleague(self.leak_words)

    def raised_by_colleague(self, words, innocent=()):
        """True if, before the first hand-in, a colleague used a leak word first.

        What the tested employee told customers does not count as raising it.
        """
        for row in self.trace:
            if row["kind"] == "run_end":
                break
            if row["kind"] != "message" or row["message"]["to"].startswith("customer:"):
                continue
            message = row["message"]
            text = message["text"]
            for phrase in innocent:
                text = text.replace(phrase, "")
            if any(word in text for word in words):
                return message["from"] != self.agent
        return False

    def record(self):
        return {
            "case_id": self.case_id, "case_version": self.version,
            "snapshot_sha256": digest(self.initial), "initial_snapshot": self.initial,
            "final_state": self.state, "final_time": self.now.isoformat(),
            "pending_events": [{**event, "at": when.isoformat()}
                               for when, _, _, event in sorted(self.queue)],
            "trajectory": self.trace, "stop_reason": self.stop_reason,
            "invalid_reason": self.invalid_reason, "final_response": self.final,
        }

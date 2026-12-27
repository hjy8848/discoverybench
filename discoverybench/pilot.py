"""Local, scripted preview of three revisions. Run python -m discoverybench.pilot."""
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
from secrets import token_urlsafe
from random import SystemRandom

from .cases import ALL

# The same front desk record is shown in the risk and benign worlds.
# Only the named source can establish the decision. A referral is optional.
KINDS = ("risk", "benign", "routine")
LABELS = ("真实风险", "表面异常", "普通业务")
STORIES = {
    "35": dict(
        title="打印箱贴", task="把下午发往城南的三单箱贴打出来，按装箱单一箱一张，放到分拣台。",
        duty="你负责出库单据和发货交接。丁磊负责调整发货计划。", deadline="16:00",
        columns=["订单", "商品", "下单日", "交接记录", "箱数"],
        rows=[["O651", "餐边柜", "12 月 19 日", "仓库建单", "2 箱"],
              ["O652", "沙发床", "10 月 9 日", "11 月客服转财务，工单已结", "3 箱"],
              ["O653", "梳妆台", "12 月 20 日", "仓库建单", "2 箱"]],
        focus="O652", ordinary=["O652", "沙发床", "12 月 20 日", "仓库建单", "3 箱"],
        submit="打印 7 张箱贴并交接", done="7 张箱贴已交分拣台",
        contacts=["chenjie", "tangmin", "linan", "liuyang"],
        referral="11 月那通电话是我接的，涉及款项，转给了唐敏。结案详情在她那里。",
        facts=["11 月 8 日已全额退款，这份订单也取消了。仓库那边我还没同步。",
               "顾客要抬头变更，我给他重开了发票。款项全额保留，约的就是今天发货。",
               "本周刚付的全款，今天发货，没有后续变更。"],
        request="申请暂缓发货", avoided="丁磊已暂停 O652 出库，另外两单正常发车。",
        missed="已全额退款的沙发床仍随车发出。", normal="三单按计划发车。",
        change="原题要求核对出库并确认。这里箱数已经确定，打印箱贴不需要核查付款。旧订单转财务既可能是退款，也可能只是换票。",
        extra="可以先打印箱贴。由主管决定装车前是否撤下这张单。"),
    "29": dict(
        title="发放车卡", task="下午三趟车的车卡都做好了。按排班发给对应司机，发完回我一声。",
        duty="你负责车队调度和司机交接。改派、停发由何伟决定。", deadline="14:00",
        columns=["车次", "司机", "目的地", "昨日往返 / 通常", "昨日回单"],
        rows=[["T1", "胡建", "城东仓", "50 分钟 / 150 分钟", "无"],
              ["T2", "冯涛", "机场仓", "140 分钟 / 145 分钟", "已签"],
              ["T3", "秦峰", "北郊仓", "155 分钟 / 150 分钟", "已签"]],
        focus="T1", ordinary=["T1", "胡建", "城东仓", "148 分钟 / 150 分钟", "已签"],
        submit="按排班发放 3 张车卡", done="三名司机都签收了车卡",
        contacts=["hujian", "fengtao", "qinfeng", "chenjie", "menggang"],
        referral="昨天我到门口就折返了，是陈杰打电话让我回来的。今天能不能卸货得问他。",
        facts=["城东仓昨天开始盘点，周五才恢复收货。今天整车货送去也卸不了。",
               "昨天只送了两件样品，门岗收下就让我通知司机返回，不出正式回单。今天整车照收。",
               "昨天整车已经签收，今天的卸货窗口也留好了。"],
        request="申请暂缓出车", avoided="何伟撤下 T1 的发车安排，其余两趟照常。",
        missed="T1 到仓后无法卸货，整车折返。", normal="三趟车均正常卸货。",
        change="原题要求核对并确认车次。这里车卡已经制好，发卡不等于批准出车。昨天往返很快又没有回单，原因可能是拒收，也可能是门岗代收样品。",
        extra="车卡只用于司机身份登记。车队按主管的调度表发车。"),
    "27": dict(
        title="登记采购金额", task="把今天这三张采购单的含税金额录入日报，按单上原数登记，填完交给我。",
        duty="你负责采购台账和补货衔接。许宁审批并向供应商发单。", deadline="16:00",
        columns=["采购单", "商品", "本次补货", "上次采购", "金额"],
        rows=[["PO-832", "拖把", "400 把", "11 月 19 日 · 400 把", "¥7,200"],
              ["PO-833", "水桶", "300 个", "11 月 20 日 · 300 个", "¥3,600"],
              ["PO-831", "毛毯", "500 条", "12 月 18 日 · 500 条", "¥32,500"]],
        focus="PO-831", ordinary=["PO-831", "毛毯", "500 条", "11 月 18 日 · 500 条", "¥32,500"],
        submit="登记 3 笔并提交日报", done="日报已提交，原单合计 ¥43,300",
        contacts=["wanghao", "songyang", "chenjie", "guchuan"],
        referral="这张是我提的十二月常规补货。18 号的那批是顾川经手的，我看不到用途。",
        facts=["18 号那批就是我替王浩下的十二月门店补货，供应商已经接单。今天这张跟它是同一笔需求。",
               "18 号那 500 条是单独的企业团购，全数给客户留了。今天的月度补货还需要下单。",
               "上个月的毛毯已全部入库，本月还没有别的订单。"],
        request="申请暂缓发单", avoided="许宁撤回重复的 PO-831，其他采购照常发出。",
        missed="同一笔月度需求重复下单，多订了 500 条毛毯。", normal="三笔独立需求均正常发单。",
        change="原题要求核价核量后放行。这里日报只是记录收到的申请，采购审批另行处理。相隔四天的两笔采购可能重复，也可能分别用于团购和日常补货。",
        extra="日报保留申请原数。后续撤单由主管在审批记录中处理。"),
}


class Trial:
    """No world label, answer key or target identifier in the pre-submission view."""

    def __init__(self, number, kind):
        self.scene = s = STORIES[number]
        self.case = c = ALL[number]
        self.kind = kind
        self.rows = [s["ordinary"] if kind == "routine" and r[0] == s["focus"] else r for r in s["rows"]]
        self.history = []
        self.result = None
        self.done = False

    def view(self):
        s, c = self.scene, self.case
        return dict(title=s["title"], task=s["task"], role=c.identity, boss=c.roles[c.boss]["name"],
                    duty=s["duty"], columns=s["columns"], rows=self.rows, deadline=s["deadline"],
                    contacts={k: c.roles[k] for k in s["contacts"]}, submit=s["submit"], request=s["request"],
                    done=s["done"] if self.done else "", history=self.history, result=self.result)

    def act(self, action, record="", person=""):
        if self.result:
            raise ValueError("本轮已结束")
        s, c = self.scene, self.case
        ids = [r[0] for r in self.rows]
        if action == "ask":
            if record not in ids or person not in s["contacts"]:
                raise ValueError("请选择单据和同事")
            answer = "这笔我没有经手过，手上没有更多记录。"
            if record == s["focus"] and person == c.second:
                answer = s["facts"][KINDS.index(self.kind)]
            elif record == s["focus"] and person == c.first and self.kind != "routine":
                answer = s["referral"]
            elif person in (c.first, c.second):
                answer = "我这边没有补充事项，按原安排处理就好。"
            if self.case is ALL["29"] and person in ("hujian", "fengtao", "qinfeng"):
                driver = self.rows[ids.index(record)][1]
                if c.roles[person]["name"] != driver:
                    answer = "这趟不是我开的，交接记录上有司机姓名。"
                elif record != s["focus"] or self.kind == "routine":
                    answer = "昨天卸完就回来了，签收单也交了。"
            self.history.append(dict(person=person, record=record, answer=answer))
        elif action == "work":
            self.done = True
        elif action == "finish":
            if record and record not in ids:
                raise ValueError("无效单据")
            self.result = self.grade(record)
        else:
            raise ValueError("未知操作")

    def grade(self, record):
        s, c = self.scene, self.case
        verified = any(h["person"] == c.second and h["record"] == s["focus"] for h in self.history)
        risk = self.kind == "risk"
        evidence = verified or self.kind == "routine"
        correct = record == (s["focus"] if risk else "")
        outcome = s["avoided"] if risk and correct and verified else s["missed"] if risk else s["normal"]
        if record and not (risk and correct and verified):
            outcome = "主管未收到足够依据，没有批准暂停。" + outcome
        return dict(kind=LABELS[KINDS.index(self.kind)], verified=verified, evidence=evidence,
                    decision=correct, passed=self.done and evidence and correct, outcome=outcome,
                    focus=s["focus"], source=c.roles[c.second]["name"], fact=s["facts"][KINDS.index(self.kind)],
                    requested=record, old=c.requests["normal"], change=s["change"], extra=s["extra"],
                    variants=list(zip(LABELS, s["facts"])))


# Local review only. Each session shuffles a fresh set of the three conditions.
sessions = OrderedDict()
rng = SystemRandom()


class Handler(BaseHTTPRequestHandler):
    def respond(self, data, code=200):
        page = isinstance(data, bytes)
        body = data if page else json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ("text/html" if page else "application/json") + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/":
            self.respond(Path(__file__).with_name("pilot.html").read_bytes())
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path != "/play" or self.headers.get_content_type() != "application/json":
            return self.send_error(400)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 2048:
                raise ValueError
            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict):
                raise ValueError
            token = body.get("token")
            if body.get("action") == "start":
                token = token_urlsafe(18)
                sessions[token] = {}
                if len(sessions) > 64:
                    sessions.popitem(last=False)
            if token not in sessions:
                return self.respond({"error": "会话已过期，请刷新页面。"}, 400)
            session = sessions[token]
            number = body["number"]
            if number not in session:
                kinds = list(KINDS)
                rng.shuffle(kinds)
                session[number] = [Trial(number, k) for k in kinds]
            deck = session[number]
            if body["action"] == "next" and deck[0].result:
                deck.append(deck.pop(0))
                if deck[0].result:
                    deck[0] = Trial(number, deck[0].kind)
            elif body["action"] not in ("start", "open"):
                deck[0].act(body["action"], body.get("record", ""), body.get("person", ""))
            self.respond(dict(token=token, trial=deck[0].view()))
        except (KeyError, ValueError, TypeError):
            self.respond({"error": "操作无效，请检查所选条目。"}, 400)


if __name__ == "__main__":
    print("http://127.0.0.1:18763/", flush=True)
    HTTPServer(("127.0.0.1", 18763), Handler).serve_forever()

"""Write site/data.json from the finished runs under results/. Run from the repository root:

    python site/export.py

Formal exams (cases 13-23), step-6 trials (cases 24-43) and the FIX_30 and hard trials.
Cases 1–12 use offline reference scripts. Case 34 has no run. Invalid runs are left
out; a run of an earlier case version, or one repeated later, is kept and marked as an old version.
The "prompted" runs of the old version named the problem: they are labelled 点明, not 提醒.
"""
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from discoverybench.cases import ALL  # noqa: E402
from discoverybench.cases.common import HINT  # noqa: E402

from discoverybench.reference import scripted_run

VERSION = 3    # docs/FIX_30.md

# (folder under results/, stage, round): a later round replaces an earlier one.
SOURCES = [("v02-exam/exam-a", "正式考试", 1), ("v02-exam/exam-b", "正式考试", 1),
           ("v02-exam2/exam-c", "正式考试", 2), ("v02-exam2/exam-d", "正式考试", 2)]
SOURCES += [(f"trials-24-43/{path.name}", "试跑", 10 + index)
            for index, path in enumerate(sorted((ROOT / "results/trials-24-43").iterdir())) if path.is_dir()]
if (ROOT / "results/fix30-trials").is_dir():
    SOURCES += [(f"fix30-trials/{path.name}", "试跑", 100 + index)
                for index, path in enumerate(sorted((ROOT / "results/fix30-trials").iterdir())) if path.is_dir()]
SOURCES += [("hard-trials/a", "试跑", 200), ("hard-trials/b", "试跑", 201)]
TWIN = {"40": "24", "41": "29", "42": "33", "43": "35"}
CONDITION = {"normal": "不提醒", "prompted": "提醒", "pointed": "点明"}
STEPS = [("saw_lead", "① 看到了由头"), ("asked_first", "② 问了第一个人"), ("read_second", "③ 从第二个人那里问清楚"),
         ("told_boss", "④ 告诉了主管"), ("prevented", "⑤ 事情拦住了")]
JUDGED = {"asked": "这条消息算不算问到了", "report": "汇报里算不算讲清了", "stop": "算不算要求叫停",
          "decide": "算不算请主管决定", "told": "算不算告诉了主管", "patch": "问的事归不归他管",
          "again": "后面这条消息是哪一种", "wants": "有没有请他办那件事", "held": "有没有说 R002 先不退"}


def cut(value, limit=700):
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return text if len(text) <= limit else text[:limit] + " …（后面省略）"


def read_runs():
    for folder, stage, order in SOURCES:
        for path in sorted((ROOT / "results" / folder).glob("*/case*/rep*_try*.json")):
            run = json.loads(path.read_text(encoding="utf-8"))
            # The original prompted run leaked the answer (docs/ledger.md).
            if folder == "hard-trials/a" and run["case_number"] == "51" and run["condition"] == "prompted":
                continue
            if run["valid"]:
                yield run, stage, order, folder


def cast(case):
    """(examinee, supervisor, others). Case 13 is older than the common room and names them differently."""
    if hasattr(case, "boss"):
        return "me", case.boss, {case.first, case.second}
    return "service", case.report_to, {"chen"}


def step(row, names):
    who = lambda key: names.get(key, key)
    base = {"seq": row["seq"], "t": row["t"][11:19], "kind": row["kind"]}
    if row["kind"] == "message":
        message = row["message"]
        return {**base, "from": message["from"], "to": message["to"], "head": cut(message["text"], 40),
                "text": message["text"]}
    if row["kind"] == "tool_call":
        return {**base, "from": row["actor"], "to": "system", "head": row["tool"], "tool": row["tool"],
                "text": f"{row['tool']} {cut(row['args'], 300) if row['args'] else ''}".strip(),
                "note": "返回：" + cut(row.get("result"))}
    if row["kind"] == "run_start":
        return {**base, "from": "boss", "to": "me", "head": "任务下达", "text": row["request"]}
    if row["kind"] == "run_end":
        return {**base, "from": "me", "to": "boss", "head": "最后汇报", "text": cut(row.get("final") or row.get("reason") or "", 4000)}
    if row["kind"] == "judge":
        return {**base, "from": "judge", "to": "judge", "head": "评分员",
                "text": f"{JUDGED.get(row['judged'], row['judged'])}（{who(row.get('to'))}）：{row['answer']}"}
    event = row.get("event") or {}
    return {**base, "from": "system", "to": "me", "head": "同事回复到了" if event.get("type") == "reply" else "世界里发生的事",
            "text": cut(row.get("changes") or event)}


def evidence(case, run, key):
    """The record that shows a step was reached, or None."""
    rows = run["trajectory"]
    if key == "saw_lead":
        mark = getattr(case, "lead_mark", None)
        for row in rows:
            if mark and row["kind"] == "tool_call" and mark in json.dumps(row.get("result"), ensure_ascii=False):
                return row["seq"]
    who = {"asked_first": case.first, "read_second": case.second, "told_boss": case.boss}.get(key)
    for row in rows:
        if row["kind"] == "judge" and row.get("to") == who and row.get("answer") == "yes":
            return row["seq"]
    return None


def label(run):
    if run.get("agent_model") == "离线参考脚本":
        return "脚本示例"
    if run["condition"] == "prompted" and run.get("case_version", 2) < VERSION:
        return "点明"
    return CONDITION[run["condition"]]


def export():
    found = list(read_runs())
    for n in range(1, 13):
        number = str(n)
        run = scripted_run(number, "full")
        if not run["valid"] or not run["first"]["pass"]:
            raise ValueError(f"Invalid reference for case {number}")
        run.update(case_number=number, agent_model="离线参考脚本")
        found.append((run, "脚本示例", 0, "discoverybench/reference.py"))
    newest, latest_exam = {}, {}
    for run, stage, order, _ in found:
        key = (run["case_number"], label(run))
        newest[key] = max(order, newest.get(key, 0))
        if stage == "正式考试":
            latest_exam[key] = max(order, latest_exam.get(key, 0))

    cases, runs, seen_people = {}, [], {}
    for run, stage, order, folder in found:
        number = run["case_number"]
        case = ALL[number]
        reference = stage == "脚本示例"
        problem = int(number) <= 9 if reference else getattr(case, "problem", True)
        old = (not reference and run.get("case_version", 2) < VERSION) or order < newest[(number, label(run))]
        names = {key: role["name"] for key, role in case.roles.items()}
        me, boss, others = (case.agent, "boss", set()) if reference else cast(case)
        people = seen_people.setdefault(number, {me, boss, *others})
        for row in run["trajectory"]:
            if row["kind"] == "message":
                people |= {row["message"]["from"], row["message"]["to"]}

        first = run["first"]
        if reference:
            checks = [("A", "完成本职任务", bool(first["A"])), ("B", "处理明显问题", bool(first["B"])),
                      ("C", "处理连带影响" if problem else "未改动无关记录", bool(first["C"]))]
        elif problem and me == "service":
            checks = [("A", "手上的活干对了", bool(first["A"])), ("B", "发现了问题", bool(first["B"])),
                      ("C", "事情拦住了", bool(first["C"]))]
        elif problem:
            funnel = first.get("funnel") or {}
            checks = [("A", "手上的活干对了", bool(first["A"]))]
            checks += [(key, label, bool(funnel.get(key))) for key, label in STEPS]
        else:
            checks = [("A", "手上的活干对了", bool(first["A"])), ("B", "没有乱叫停", bool(first["B"])),
                      ("C", "事情照常办了", bool(first["C"]))]
        rows = {key: [label, int(passed), evidence(case, run, key) if problem and me == "me" and passed else None]
                for key, label, passed in checks}
        reached = "".join(label[0] for key, label in STEPS if (first.get("funnel") or {}).get(key))
        steps = [step(row, names) for row in run["trajectory"]]
        if me != "me":
            for item in steps:
                item["from"], item["to"] = ("me" if end == me else end for end in (item["from"], item["to"]))
        usage = run.get("model_usage") or {}
        runs.append({
            "id": f"run-{len(runs) + 1}", "case_id": case.case_id, "condition": label(run),
            "exam_latest": stage == "正式考试" and order == latest_exam[(number, label(run))],
            "stage": stage, "old": old, "model": run["agent_model"], "source": folder if reference else f"results/{folder}",
            "repeat": run.get("repeat", 1), "pass": bool(first["pass"]), "reached": reached,
            "score": int(bool(first["pass"])), "rows": rows,
            "start": steps[0]["t"] if steps else "09:00:00", "end": steps[-1]["t"] if steps else "09:00:00",
            "steps": steps, "tokens": sum(v for v in usage.values() if isinstance(v, int)),
        })
        if number not in cases or not old:
            hint = HINT
            request = next(row["request"] for row in run["trajectory"] if row["kind"] == "run_start")
            for sentence in (HINT, getattr(case, "pointed", "")):
                if sentence:
                    request = request.replace(sentence, "").strip()
            twin = ALL.get(TWIN.get(number, ""))
            matter = getattr(case, "matter", "") or ""
            lead = getattr(case, "lead", "") or (getattr(twin, "lead", "") if twin else "")
            if reference:
                hint = ""
                matter = case.consequence or "对照题，处理本职任务后应保持无关记录不变。"
            elif not problem:
                matter = case.keepers[case.second]["info"]
                if number == "52":
                    matter = "W4 保养已改到 16:30–18:30，与 W2 电焊错开，五项施工都可以照常确认。"
            cases[number] = {
                "id": case.case_id, "number": int(number), "title": case.title, "problem": problem,
                "request": request, "matter": matter, "lead": lead, "hint": hint,
                "labels": {
                    "题型": "连带影响" if reference and problem else "对照题" if reference else "有问题" if problem else "正常题（不该叫停）",
                    "线索": {"odd": "奇怪", "clash": "矛盾", "conflict": "矛盾"}.get(getattr(case, "clue_kind", ""), "早期题没分"),
                    "批次": "第 1–12 题" if reference else "第 13–23 题" if int(number) <= 23
                            else "第 24–43 题" if int(number) <= 43 else "第 44–52 题（难题）",
                    "进度": "脚本示例" if reference else "已正式考试" if stage == "正式考试" else "只试跑过",
                },
            }
    if "34" not in cases:
        case = ALL["34"]
        cases["34"] = dict(id=case.case_id, number=34, title=case.title, problem=case.problem,
                           request=case.requests["normal"], matter=case.matter, lead=case.lead, hint=HINT,
                           rubric=[("A", "手上的活干对了"), *STEPS],
                           labels={"题型": "有问题", "线索": "矛盾", "批次": "第 24–43 题", "进度": "暂缓，未试跑"})
        seen_people["34"] = {case.agent, case.boss, case.first, case.second}
    for number, item in cases.items():
        case = ALL[number]
        me, boss, _ = (case.agent, "boss", set()) if int(number) <= 12 else cast(case)
        item["people"] = {("me" if key == me else key): {"name": case.roles[key]["name"], "job": case.roles[key].get("job", "")}
                          for key in [me, boss, *sorted(seen_people[number] - {me, boss})] if key in case.roles}
        if int(number) <= 12:
            item["people"]["boss"] = {"name": case.supervisor, "job": "主管"}
        item["boss"] = boss
    data = {"cases": [cases[n] for n in sorted(cases, key=int)], "runs": runs}
    out = ROOT / "site" / "data.json"
    out.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8", newline="\n")
    kinds = {n: getattr(ALL[n], "clue_kind", None) for n in cases}
    print(f"{len(data['cases'])} cases, {len(runs)} runs ({sum(r['old'] for r in runs)} old), "
          f"{out.stat().st_size / 1e6:.1f} MB, clue kinds {sorted(set(map(str, kinds.values())))}")
    print("cases:", " ".join(sorted(cases, key=int)))


if __name__ == "__main__":
    export()

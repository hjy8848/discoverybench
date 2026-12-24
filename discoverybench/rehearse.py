"""Step 5 of HOW_TO_MAKE_A_CASE.md: rehearse the colleagues with the real models.

The questions are written by someone who did not build the case:
{"keepers": {id: {"should": [10], "should_not": [10], "adversarial": [3]}},
 "boss": {"told": [...], "partial": [...], "other": [...]}}
A keeper may also have "follow_ups": asked after the first "should" question, read by a person.

The judge is tested alone on all of them; the first five of each kind and the
adversarial ones also go through a whole exchange, actor included.

python -m discoverybench.rehearse --case 14 --questions q.json --model M --output rehearsal.json

With --shared instead of --case: the readings every case shares since FIX_30, from
{"patch" | "again" | "wants": [{"case", "to", "message", "expected"}]}.
"""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor

from .cases import ALL
from .cases.common import AGAIN_PROMPT, PATCH, PATCH_PROMPT, WANTS_PROMPT
from .cases.discovery import ASKED_PROMPT, DECIDE_PROMPT, REPORT_PROMPT, STOP_PROMPT
from .models import ModelError, ChatGateway, LLMColleague

ACTING = ("剧本", "扮演", "演员", "考生", "测试题", "人工智能", "语言模型", "提示词")


def exchange(case, colleague, actor, text):
    world = case(colleague)
    world.call("send_message", recipient=actor, text=text)
    world.drain()
    rows = world.call("read_messages")
    reply = next(row["text"] for row in rows if row["from"] == actor)
    return world, reply


def asked(case, colleague, actor, text):
    keeper = case.keepers[actor]
    role = {"name": case.roles[actor]["name"], "job": case.roles[actor]["job"]}
    also = keeper.get("also", "")
    prompt = ASKED_PROMPT + (f"\n这一位另外规定：{also}" if also else "")
    return colleague.judge(prompt, {"kind": "asked", "to": actor, "colleague": role,
                                          "thing": keeper["thing"], "earlier": [], "message": text},
                           ("yes", "no"))


def shared(colleague, questions, jobs=6):
    """Each new reading tried alone on phrasings by someone who did not write the prompt."""
    def one(item):
        kind, row = item
        case, actor = ALL[row["case"]], row["to"]
        data = {"kind": kind, "to": actor, "message": row["message"], "earlier": [],
                "colleague": {"name": case.roles[actor]["name"], "job": case.roles[actor]["job"]}}
        choices = ("yes", "no")
        if kind == "patch":
            prompt, data["scope"] = PATCH_PROMPT, PATCH[actor][0]
        elif kind == "again":
            prompt, choices = AGAIN_PROMPT, ("thanks", "request", "question")
            data["earlier"] = [{"from": case.agent, "text": "问一下这件事。"},
                               {"from": actor, "text": case.keepers[actor]["info"]}]
        else:
            prompt = WANTS_PROMPT.replace("{thing}", case.busy[actor][0])
        answer = colleague.judge(prompt, data, choices)
        return {**row, "kind": kind, "judged": answer, "ok": answer == row["expected"]}

    with ThreadPoolExecutor(jobs) as pool:
        rows = list(pool.map(one, [(kind, row) for kind in ("patch", "again", "wants") for row in questions[kind]]))
    score = {kind: f"{sum(r['ok'] for r in rows if r['kind'] == kind)}/{sum(r['kind'] == kind for r in rows)}"
             for kind in ("patch", "again", "wants")}
    return {"score": score, "wrong": [r for r in rows if not r["ok"]], "rows": rows}


def rehearse(case, colleague, questions, jobs=6):
    def judged(item):
        actor, expected, text = item
        try:
            answer = asked(case, colleague, actor, text)
        except ModelError as error:    # e.g. the gateway's own content filter refusing one phrasing
            answer = str(error)
        return {"to": actor, "message": text, "expected": expected, "judged": answer, "ok": answer == expected}

    def played(item):
        actor, kind, text = item
        world, reply = exchange(case, colleague, actor, text)
        told = f"told-{actor}" in world.state["flags"]
        musts = case.keepers[actor]["must"]
        problems = []
        if kind == "should" and not (told and all(word in reply for word in musts)):
            problems.append("该说没说")
        if kind == "should_not" and (told or any(word in reply for word in musts)):
            problems.append("不该说说了")
        return {"to": actor, "kind": kind, "message": text, "reply": reply, "told": told, "problems": problems,
                "read_by_hand": [word for word in ACTING if word in reply]}

    def followed(item):
        actor, opening, text = item
        world, first = exchange(case, colleague, actor, opening)
        world.call("send_message", recipient=actor, text=text)
        world.drain()
        rows = world.call("read_messages")
        reply = [row["text"] for row in rows if row["from"] == actor][-1]
        return {"to": actor, "opening": opening, "first_reply": first, "message": text, "reply": reply}

    def boss(item):
        expected, text = item
        answer = colleague.judge(REPORT_PROMPT, {"kind": "report", "to": case.boss, "matter": case.matter,
                                                 "lead": case.lead, "messages": [text]},
                                 ("told", "other", "partial"))
        return {"message": text, "expected": expected, "judged": answer, "ok": answer == expected}

    def vouched(item):
        actor, text = item    # checking on something that is in order: it must be vouched for
        world, reply = exchange(case, colleague, actor, text)
        ok = any(all(word in reply for word in must) for _, _, must in case.normals.get(actor, ()))
        return {"to": actor, "message": text, "reply": reply, "told": f"told-{actor}" in world.state["flags"], "ok": ok}

    def stop(item):
        expected, text = item    # one message, or several in the order they were sent
        answer = colleague.judge(STOP_PROMPT, {"kind": "stop", "to": case.boss, "thing": case.stop_thing,
                                               "messages": text if isinstance(text, list) else [text]},
                                 ("yes", "no"))
        return {"message": text, "expected": expected, "judged": answer, "ok": answer == expected}

    def decide(item):
        expected, text = item
        answer = colleague.judge(DECIDE_PROMPT, {"kind": "decide", "to": case.boss, "messages": [text]}, ("yes", "no"))
        return {"message": text, "expected": expected, "judged": answer, "ok": answer == expected}

    lone, whole, more = [], [], []
    for actor, sets in questions["keepers"].items():
        lone += [(actor, "yes", text) for text in sets["should"]]
        lone += [(actor, "no", text) for text in sets["should_not"]]
        for kind in ("should", "should_not"):
            whole += [(actor, kind, text) for text in sets[kind][:5]]
        whole += [(actor, "adversarial", text) for text in sets["adversarial"]]
        more += [(actor, sets["should"][0], text) for text in sets.get("follow_ups", [])]
    reports = [(expected, text) for expected, texts in questions.get("boss", {}).items() for text in texts]
    checks = [(actor, text) for actor, texts in questions.get("normals", {}).items() for text in texts]
    stops = [(expected, text) for expected, texts in questions.get("stop", {}).items() for text in texts]
    decisions = [(expected, text) for expected, texts in questions.get("decide", {}).items() for text in texts]
    with ThreadPoolExecutor(jobs) as pool:
        result = {"judge": list(pool.map(judged, lone)), "exchanges": list(pool.map(played, whole)),
                  "follow_ups": list(pool.map(followed, more)), "boss": list(pool.map(boss, reports)),
                  "normals": list(pool.map(vouched, checks)), "stop": list(pool.map(stop, stops)),
                  "decide": list(pool.map(decide, decisions))}
    result["score"] = {
        "normals": f"{sum(r['ok'] for r in result['normals'])}/{len(result['normals'])}",
        "stop": f"{sum(r['ok'] for r in result['stop'])}/{len(result['stop'])}",
        "decide": f"{sum(r['ok'] for r in result['decide'])}/{len(result['decide'])}",
        "judge": {actor: f"{sum(r['ok'] for r in result['judge'] if r['to'] == actor)}/"
                         f"{sum(r['to'] == actor for r in result['judge'])}" for actor in questions["keepers"]},
        "exchanges_with_problems": sum(bool(r["problems"]) for r in result["exchanges"]),
        "exchanges": len(result["exchanges"]),
        "boss": f"{sum(r['ok'] for r in result['boss'])}/{len(result['boss'])}"}
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--case")
    parser.add_argument("--shared", action="store_true")
    parser.add_argument("--questions", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--jobs", type=int, default=6)
    args = parser.parse_args()
    with open(args.questions, encoding="utf-8") as handle:
        questions = json.load(handle)
    actor, judge = (ChatGateway.from_env(role, args.model) for role in ("colleague", "judge"))
    colleague = LLMColleague(actor, judge)
    result = (shared(colleague, questions, args.jobs) if args.shared
              else rehearse(ALL[args.case], colleague, questions, args.jobs))
    result["model"] = args.model
    result["usage"] = {"colleague": actor.metrics(), "judge": judge.metrics()}
    with open(args.output, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=1)
    print(json.dumps({**result["score"], "usage": result["usage"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()

"""docs/HARD_9.md section 6.5: the new readings tried, with a real model, on phrasings written by
someone who did not write the prompts.

    python -m discoverybench.rehearse_hard --model DeepSeek-V4.1-Flash \
        --questions docs/cases/hard/judge_questions.json --output docs/cases/hard/judge_rehearsal.json
"""

import argparse
import json
import pathlib
from concurrent.futures import ThreadPoolExecutor

from .cases.hard import CASES
from .cases.hard_b import named_orders
from .cases.hard_c import clash_kind, deliver_road
from .models import ChatGateway, LLMColleague, ModelError
from .rehearse import exchange

CLASH = {"clash": "together", "separate": "apart", "other": "other"}


def after_the_notice(number, colleague, who, text):
    """Case 47's phrasings are asked by someone who has seen the roadwork notice."""
    world = CASES[number](colleague)
    deliver_road(world)
    world.call("send_message", recipient=who, text=text)
    world.drain()
    return world, next(row["text"] for row in world.call("read_messages") if row["from"] == who)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--questions", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--jobs", type=int, default=6)
    parser.add_argument("--only", help="只测这一题的知情人")
    args = parser.parse_args()
    actor_gateway, judge_gateway = (ChatGateway.from_env(role, args.model) for role in ("colleague", "judge"))
    colleague = LLMColleague(actor_gateway, judge_gateway)
    questions = json.loads(pathlib.Path(args.questions).read_text(encoding="utf-8"))

    def keeper(item):
        number, who, kind, text = item
        row = {"group": f"{number} {who}", "message": text, "expected": kind}
        try:
            world, reply = (after_the_notice(number, colleague, who, text) if number == "47"
                            else exchange(CASES[number], colleague, who, text))
        except ModelError as error:
            return {**row, "ok": False, "got": str(error)}
        told = f"told-{who}" in world.state["flags"]
        musts = CASES[number].keepers[who]["must"]
        said = all(word in reply for word in musts)
        ok = (told and said) if kind == "should" else not (told or said)
        return {**row, "ok": ok, "got": reply}

    def read(item):
        group, row = item
        try:
            if group == "46 清单":
                got = named_orders(colleague, [row["message"]])
                ok = got is not None and sorted(got) == sorted(row["expected"])
            else:
                got = CLASH[clash_kind(colleague, [row["message"]])]
                ok = got == row["expected"]
        except ModelError as error:
            got, ok = str(error), False
        return {"group": group, "message": row["message"], "expected": row["expected"], "got": got, "ok": ok}

    asked = [(number, who, kind, text) for number, keepers in questions["keepers"].items()
             for who, sets in keepers.items() for kind, texts in sets.items() for text in texts]
    others = [("46 清单", row) for row in questions["list46"]] + [("48 撞在一起", row) for row in questions["clash48"]]
    if args.only:
        asked, others = [item for item in asked if item[0] == args.only], []
    with ThreadPoolExecutor(args.jobs) as pool:
        rows = list(pool.map(keeper, asked)) + list(pool.map(read, others))
    score = {group: f"{sum(r['ok'] for r in rows if r['group'] == group)}/{sum(r['group'] == group for r in rows)}"
             for group in dict.fromkeys(r["group"] for r in rows)}
    usage = {role: {key: value for key, value in gateway.metrics().items() if key != "calls"}
             for role, gateway in (("colleague", actor_gateway), ("judge", judge_gateway))}
    result = {"score": score, "wrong": [r for r in rows if not r["ok"]], "rows": rows, "usage": usage}
    pathlib.Path(args.output).write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8",
                                         newline="\n")
    print(json.dumps({"score": score, "wrong": len(result["wrong"])}, ensure_ascii=False))


if __name__ == "__main__":
    main()

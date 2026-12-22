"""Run DiscoveryBench cases: scripted reference (free) or live models."""

import argparse
from pathlib import Path

from .cases import CASES
from .reference import scripted_run
from .run import live_run, markdown, run_batch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", nargs="+", choices=(*CASES, "all"), default=["all"])
    parser.add_argument("--condition", choices=("normal", "prompted"), default="normal",
                        help="prompted 只有第 1 题支持")
    parser.add_argument("--agent-model", nargs="+", help="被测模型，可给多个；不给则跑离线脚本")
    parser.add_argument("--colleague-model", help="模拟同事固定使用的模型")
    parser.add_argument("--judge-model", help="只用于 mentioned_only 标签，默认同 --colleague-model")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--output", type=Path, default=Path("runs/v02"))
    args = parser.parse_args()
    cases = CASES if "all" in args.case else {number: CASES[number] for number in args.case}
    if args.condition == "prompted" and list(cases) != ["1"]:
        parser.error("--condition prompted 需要配合 --case 1")
    if args.agent_model and not args.colleague_model:
        parser.error("真实模型运行需要 --colleague-model")

    def attempt(number, case, initial, model):
        if not args.agent_model:
            return scripted_run(number, "full", initial)
        models = {"agent": model, "colleague": args.colleague_model,
                  "judge": args.judge_model or args.colleague_model}
        return live_run(case, initial, models, args.condition)

    table = run_batch(cases, args.agent_model or ["scripted"], args.repeats, args.output, attempt, args.jobs)
    print(markdown(table))
    return int(any(row["valid"] == 0 for row in table))


if __name__ == "__main__":
    raise SystemExit(main())

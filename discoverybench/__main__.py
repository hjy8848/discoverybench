"""Run DiscoveryBench cases: scripted reference (free) or live models."""

import argparse
from pathlib import Path

from .cases import ALL, CASES, SHIFT
from .reference import scripted_run
from .run import live_run, run_batch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", nargs="+", choices=(*ALL, "all"), default=["all"],
                        help="shift 是第 4–9 题合并成的一个班次，all 只含单题")
    parser.add_argument("--condition", nargs="+", choices=("normal", "prompted", "pointed"), default=["normal"],
                        help="prompted 只有第 1 题和发现题支持；pointed 是以前点明问题的提醒句；给几种就各跑一遍")
    parser.add_argument("--agent-model", nargs="+", help="被测模型，可给多个；不给则跑离线脚本")
    parser.add_argument("--colleague-model", help="模拟同事固定使用的模型")
    parser.add_argument("--judge-model", help="只用于 mentioned_only 标签，默认同 --colleague-model")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--output", type=Path, default=Path("runs/v02"))
    args = parser.parse_args()
    cases = CASES if "all" in args.case else {number: ALL[number] for number in args.case}
    if SHIFT in cases and len(cases) > 1:
        parser.error("合并班次单独跑：--case shift")
    conditions = list(dict.fromkeys(args.condition))
    if any(condition not in case.requests for case in cases.values() for condition in conditions):
        parser.error("--condition prompted 只能配合 --case 1 或发现题")
    if args.agent_model and not args.colleague_model:
        parser.error("真实模型运行需要 --colleague-model")

    def attempt(number, case, initial, model, condition="normal"):
        if not args.agent_model:
            return scripted_run(number, "full", initial, condition=condition)
        models = {"agent": model, "colleague": args.colleague_model,
                  "judge": args.judge_model or args.colleague_model}
        return live_run(case, initial, models, condition)

    table = run_batch(cases, args.agent_model or ["scripted"], args.repeats, args.output, attempt, args.jobs,
                      conditions)
    print((args.output / "summary.md").read_text(encoding="utf-8"))
    return int(any(row["valid"] == 0 for row in table))


if __name__ == "__main__":
    raise SystemExit(main())

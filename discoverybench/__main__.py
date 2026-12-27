"""Run DiscoveryBench cases: scripted reference (free) or live models."""

import argparse
from pathlib import Path

from .cases import ALL, CASES, SHIFT
from .core import CORE
from .reference import scripted_run
from .run import live_run, run_batch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", nargs="+", choices=(*ALL, "all", "core"), default=["all"],
                        help="core 为核心候选集，all 保留原第 1–12 题，shift 为合并班次")
    parser.add_argument("--list", action="store_true", help="列出所选题目，不调用模型或写入结果")
    parser.add_argument("--condition", nargs="+", choices=("normal", "prompted", "pointed"), default=["normal"],
                        help="prompted 只有第 1 题和发现题支持；pointed 是以前点明问题的提醒句；给几种就各跑一遍")
    parser.add_argument("--agent-model", nargs="+", help="被测模型，可给多个；不给则跑离线脚本")
    parser.add_argument("--colleague-model", help="模拟同事固定使用的模型")
    parser.add_argument("--judge-model", help="只用于 mentioned_only 标签，默认同 --colleague-model")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if "core" in args.case:
        if len(args.case) != 1:
            parser.error("--case core 必须单独使用")
        cases = CORE
    else:
        cases = CASES if "all" in args.case else {number: ALL[number] for number in args.case}
    if args.list:
        for number, case in cases.items():
            print(f"{number}\t{case.title}")
        return 0
    if "core" in args.case and not args.agent_model:
        parser.error("核心集没有全套离线考生。查看题单用 --case core --list，离线验收用 python -m unittest tests.test_core")
    if "core" in args.case:
        if args.output is None or args.output.exists():
            parser.error("核心集评测请用 --output 指定新目录，避免覆盖历史结果")
    elif args.output is None:
        args.output = Path("runs/v02")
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

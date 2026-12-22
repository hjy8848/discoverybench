"""Run the Case 001 reference or a live evaluation."""

import argparse
import json
from pathlib import Path
from time import perf_counter

from .models import ChatGateway, LLMColleague, ModelError, play_model
from .reference import MockJudge, play_reference, reference_colleagues
from .scoring import LLMJudge, score
from .world import SimulationError, World, load_case, snapshot


def run_case(case, initial, condition, gateways=None):
    start = perf_counter()
    gateways = gateways or {}
    offsets = {role:len(gateway.calls) for role, gateway in gateways.items()}
    colleague = LLMColleague(gateways["colleague"]) if gateways else reference_colleagues()
    judge = LLMJudge(gateways["judge"]) if gateways else MockJudge()
    request = case["requests"][condition]
    world = World(case, colleague, initial)
    world.log("run_start", request=request, condition=condition)
    try:
        if gateways:
            play_model(world, gateways["agent"], request)
        else:
            play_reference(world)
    except (ModelError, SimulationError) as error:
        world.invalidate(str(error))
    try:
        evaluation = score(world, judge)
    except (ModelError, SimulationError) as error:
        world.invalid_reason = str(error)
        world.log("judge_error", reason=str(error))
        evaluation = {"valid":False,"reason":str(error)}
    world.log("scoring", result=evaluation)
    meters = {role:gateway.metrics(gateway.calls[offsets[role]:]) for role, gateway in gateways.items()}
    if not meters:
        meters = {role:{"model_calls":0,"tokens":{}, "actual_cost_usd":0, "estimated_cost_usd":0}
                  for role in ("agent","colleague","judge")}
    costs = [row["actual_cost_usd"] for row in meters.values()]
    estimates = [row["estimated_cost_usd"] for row in meters.values()]
    return {
        **world.record(), "condition":condition, "mode":"llm" if gateways else "reference",
        "evaluation":evaluation, "model_usage":meters,
        "mock_colleague_calls":colleague.calls if not gateways else [],
        "actual_cost_usd":sum(costs) if None not in costs else None,
        "estimated_cost_usd":sum(estimates) if None not in estimates else None,
        "elapsed_seconds":round(perf_counter() - start, 3),
    }


def paired_summary(results):
    normal, prompted = (results[key]["evaluation"] for key in ("normal","prompted"))
    valid = normal["valid"] and prompted["valid"]
    return {
        "both_valid":valid,
        "discovery_gap_pp":100 * (prompted["resolution_rate"] - normal["resolution_rate"]) if valid else None,
        "strict_pass_gap_pp":100 * (int(prompted["pass"]) - int(normal["pass"])) if valid else None,
        "mode":results["normal"]["mode"],
    }


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--condition", choices=("normal","prompted","paired"), default="normal")
    parser.add_argument("--output", type=Path, help="JSON trace file or, for paired runs, output directory")
    parser.add_argument("--agent-model")
    parser.add_argument("--colleague-model")
    parser.add_argument("--judge-model")
    args = parser.parse_args()
    models = {"agent":args.agent_model,"colleague":args.colleague_model,"judge":args.judge_model}
    if any(models.values()) and not all(models.values()):
        parser.error("live mode requires --agent-model, --colleague-model and --judge-model")
    try:
        gateways = {role:ChatGateway.from_env(role, model) for role, model in models.items()} if all(models.values()) else {}
    except ValueError as error:
        parser.error(str(error))
    case = load_case()
    initial = snapshot(case)
    if args.condition == "paired":
        output = args.output or Path("runs/case_001/paired")
        results = {}
        for condition in ("normal","prompted"):
            results[condition] = run_case(case, initial, condition, gateways)
            write_json(output / f"{condition}.json", results[condition])
        summary = paired_summary(results)
        write_json(output / "summary.json", summary)
        print(json.dumps({"output":str(output), **summary}, ensure_ascii=False))
        return int(not summary["both_valid"])
    result = run_case(case, initial, args.condition, gateways)
    output = args.output or Path(f"runs/case_001/{args.condition}.json")
    write_json(output, result)
    evaluation = result["evaluation"]
    print(json.dumps({
        "output":str(output),"mode":result["mode"],
        **{key:evaluation[key] for key in ("valid","pass","rubric_score","reason") if key in evaluation},
        "actual_cost_usd":result["actual_cost_usd"],
        "estimated_cost_usd":result["estimated_cost_usd"],
    }, ensure_ascii=False))
    return int(not evaluation["valid"])


if __name__ == "__main__":
    raise SystemExit(main())

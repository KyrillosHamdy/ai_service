"""
Level 1: deterministic extraction evaluation.

Checks:
1. Exact number of extracted tasks.
2. Presence or absence of expected fields.
3. Boolean state of is_recurring and other boolean fields.
4. Basic output structure.

Does NOT compare extracted content:
- No exact text matching.
- No urgency/category value matching.
- No date/time matching.
- No duration or energy value matching.
- No location or dependency-title matching.

Usage:
    uv run python evals/level1.py
    uv run python evals/level1.py --split holdout
    uv run python evals/level1.py --split all
    uv run python evals/level1.py --only D1,U4
    uv run python evals/level1.py --min 0.9
"""

import argparse
import hashlib
import json
import statistics
import sys
import time

from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path


def is_filled(value) -> bool:
    """Return True when a value contains extracted information."""

    if value is None:
        return False

    if isinstance(value, str):
        return bool(value.strip())

    if isinstance(value, (list, dict, tuple, set)):
        return len(value) > 0

    return True


def should_skip(expected_value) -> bool:
    """Return True if expected value is empty/null/collection and should be skipped."""
    if expected_value is None:
        return True
    if isinstance(expected_value, bool):
        return False
    if isinstance(expected_value, (str, list, dict, tuple, set)):
        return len(expected_value) == 0
    return False


def get_actual_value(task: dict, field: str):
    """Get the value used to evaluate a task field."""
    if not isinstance(task, dict):
        return None

    if field == "n_dependencies":
        return len(task.get("dependencies") or [])

    if field.endswith("_present"):
        actual_field = field[:-8]
        return is_filled(task.get(actual_field))

    return task.get(field)


def validate_cases(cases: list[dict]) -> None:
    """Validate the evaluation dataset before running the model."""

    seen_ids = set()

    for case in cases:
        case_id = case.get("id", "?")

        if case_id in seen_ids:
            sys.exit(f"Duplicate case id: {case_id}")

        seen_ids.add(case_id)

        if "expected_output" not in case:
            sys.exit(f"{case_id}: missing expected_output")

        expected = case["expected_output"]

        if not isinstance(expected, dict):
            sys.exit(f"{case_id}: expected_output must be an object")

        if "tasks" in expected:
            if not isinstance(expected["tasks"], list):
                sys.exit(f"{case_id}: tasks must be a list")

            for index, task in enumerate(expected["tasks"]):
                if not isinstance(task, dict):
                    sys.exit(
                        f"{case_id}: each task annotation must be an object "
                        f"(task {index})"
                    )

                if "task_index" in task:
                    t_idx = task["task_index"]
                    if not isinstance(t_idx, int) or t_idx < 0:
                        sys.exit(
                            f"{case_id}: task_index must be a non-negative integer "
                            f"(task {index})"
                        )

        for clarification in case.get("clarifications", []):
            if not isinstance(clarification, dict) or not {"question", "answer"} <= set(clarification):
                sys.exit(
                    f"{case_id}: each clarification needs "
                    f"'question' and 'answer'"
                )


def check_expected(case: dict, result: dict):
    """
    Evaluate one model output dynamically based on expected_output.

    Returns:
        fails: list of failure descriptions
        stats: per-field [passed, total]
        skipped_count: number of skipped fields
    """

    expected = case["expected_output"]
    tasks = result.get("tasks", [])

    fails = []
    stats = defaultdict(lambda: [0, 0])
    skipped_count = 0

    def evaluate_and_record(label, field, expected_value, actual_value):
        nonlocal skipped_count

        if should_skip(expected_value):
            skipped_count += 1
            return

        if field == "n_tasks":
            passed = (actual_value == expected_value)
        elif field == "clarification_needed":
            passed = (bool(actual_value) == bool(expected_value))
        elif isinstance(expected_value, bool):
            passed = (actual_value is not None and bool(actual_value) == bool(expected_value))
        elif field == "n_dependencies":
            expected_gt = (expected_value > 0)
            actual_count = len(actual_value) if isinstance(actual_value, list) else (actual_value or 0)
            actual_gt = (actual_count > 0)
            passed = (expected_gt == actual_gt)
        else:
            passed = is_filled(actual_value)

        stats[field][0] += int(passed)
        stats[field][1] += 1

        if not passed:
            fails.append(
                f"{label}{field}: expected {expected_value!r}, got {actual_value!r}"
            )

    # ---------------------------------------------------------
    # 1. Number of tasks
    # ---------------------------------------------------------

    if "n_tasks" in expected:
        actual_count = len(tasks)
        expected_count = expected["n_tasks"]
        evaluate_and_record("", "n_tasks", expected_count, actual_count)

    # ---------------------------------------------------------
    # 2. Clarification state
    # ---------------------------------------------------------

    if "clarification_needed" in expected:
        actual = result.get("clarification_needed")
        wanted = expected["clarification_needed"]
        evaluate_and_record("", "clarification_needed", wanted, actual)

    # ---------------------------------------------------------
    # 3. Task annotations
    # ---------------------------------------------------------

    for pos_index, task_annotation in enumerate(expected.get("tasks", [])):
        if not isinstance(task_annotation, dict):
            continue

        target_idx = task_annotation.get("task_index", pos_index)
        actual_task = tasks[target_idx] if 0 <= target_idx < len(tasks) else {}

        for field, expected_value in task_annotation.items():
            if field == "task_index":
                continue

            actual_value = get_actual_value(actual_task, field)
            label = f"task{target_idx}."
            evaluate_and_record(label, field, expected_value, actual_value)

    # ---------------------------------------------------------
    # 4. Flat labels (outside tasks, n_tasks, clarification_needed)
    # ---------------------------------------------------------

    for field, expected_value in expected.items():
        if field in ("n_tasks", "tasks", "clarification_needed"):
            continue

        for index, actual_task in enumerate(tasks):
            actual_value = get_actual_value(actual_task, field)
            label = f"task{index}."
            evaluate_and_record(label, field, expected_value, actual_value)

    return fails, stats, skipped_count


def check_structure(result: dict):
    """
    Check basic output structure only.

    No semantic or content-based checks are performed here.
    """

    problems = []

    if not isinstance(result.get("tasks"), list):
        problems.append("tasks must be a list")
        return problems

    if not isinstance(result.get("clarification_needed"), bool):
        problems.append("clarification_needed must be a boolean")

    if not isinstance(result.get("clarification_questions"), list):
        problems.append("clarification_questions must be a list")
    else:
        clarification_needed = result.get("clarification_needed")
        questions = result["clarification_questions"]

        if isinstance(clarification_needed, bool):
            if clarification_needed != bool(questions):
                problems.append("clarification state is inconsistent")

    for index, task in enumerate(result["tasks"]):

        if not isinstance(task, dict):
            problems.append(f"task{index + 1} must be an object")
            continue

        if not is_filled(task.get("title")):
            problems.append(f"task{index + 1} has an empty title")

    return problems


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--cases",
        default="evals/cases.jsonl",
    )

    parser.add_argument(
        "--split",
        choices=["dev", "holdout", "all"],
        default="dev",
    )

    parser.add_argument(
        "--only",
        help="Comma-separated scenario IDs, e.g. D1,U4",
    )

    parser.add_argument(
        "--min",
        type=float,
        help="Exit with code 1 if the pass rate is below this value",
    )

    args = parser.parse_args()

    # Import here so evaluation functions can be tested independently.
    from ai_service.extraction_service import extract_tasks

    # ---------------------------------------------------------
    # Load and validate dataset
    # ---------------------------------------------------------

    cases_path = Path(args.cases)

    cases = [
        json.loads(line)
        for line in cases_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    validate_cases(cases)

    cases_version = hashlib.sha1(
        cases_path.read_bytes()
    ).hexdigest()[:8]

    if args.split != "all":
        cases = [
            case for case in cases
            if case["split"] == args.split
        ]

    if args.only:
        selected_scenarios = set(args.only.split(","))

        cases = [
            case for case in cases
            if case["scenario"] in selected_scenarios
        ]

    # ---------------------------------------------------------
    # Prompt version
    # ---------------------------------------------------------

    prompt_path = (
        Path(__file__).resolve().parents[1]
        / "prompts"
        / "extract_V01.md"
    )

    prompt_text = (
        prompt_path.read_text(encoding="utf-8")
        if prompt_path.exists()
        else ""
    )

    prompt_version = (
        hashlib.sha1(prompt_text.encode()).hexdigest()[:8]
        if prompt_text
        else "unknown"
    )

    # ---------------------------------------------------------
    # Evaluation statistics
    # ---------------------------------------------------------

    by_scenario = defaultdict(lambda: [0, 0])
    by_difficulty = defaultdict(lambda: [0, 0])

    field_stats = defaultdict(lambda: [0, 0])
    total_skipped = 0

    latencies = []
    failures = []
    rows = []

    errors = 0
    structure_errors = Counter()

    # ---------------------------------------------------------
    # Run evaluation
    # ---------------------------------------------------------

    for case in cases:

        start = time.perf_counter()

        try:
            kwargs = {}

            if case.get("clarifications"):
                from ai_service.schemas import Clarification

                kwargs["clarifications"] = [
                    Clarification(**item)
                    for item in case["clarifications"]
                ]

            result = extract_tasks(
                case["user_input"],
                **kwargs,
            ).model_dump(mode="json")

            latencies.append(time.perf_counter() - start)

            # Field-presence evaluation.
            field_fails, stats, skipped_count = check_expected(
                case,
                result,
            )

            # Basic structure validation.
            structure_fails = check_structure(result)

            # Aggregate per-field statistics.
            for field, (passed, total) in stats.items():
                field_stats[field][0] += passed
                field_stats[field][1] += total

            total_skipped += skipped_count

            for problem in structure_fails:
                structure_errors[problem] += 1

            problems = (
                field_fails
                + [f"structure: {problem}" for problem in structure_fails]
            )

        except Exception as error:
            errors += 1

            result = None
            problems = [f"ERROR: {error}"]

        passed_case = not problems

        # Scenario statistics.
        scenario = case.get("scenario", "unknown")

        by_scenario[scenario][0] += int(passed_case)
        by_scenario[scenario][1] += 1

        # Difficulty statistics.
        difficulty = case.get("difficulty", "unknown")

        by_difficulty[difficulty][0] += int(passed_case)
        by_difficulty[difficulty][1] += 1

        if not passed_case:
            failures.append((case, problems))

        rows.append({
            "id": case["id"],
            "ok": passed_case,
            "problems": problems,
            "got": result,
        })

    # ---------------------------------------------------------
    # Print summary
    # ---------------------------------------------------------

    total_cases = len(cases)
    passed_cases = sum(row["ok"] for row in rows)

    passed_checks = sum(passed for passed, total in field_stats.values())
    failed_checks = sum((total - passed) for passed, total in field_stats.values())
    total_checks = passed_checks + failed_checks
    pass_rate = passed_checks / max(total_checks, 1)

    print(
        f"\nLEVEL 1 | prompt {prompt_version} "
        f"| cases {cases_version} "
        f"| split {args.split} "
        f"| {passed_cases}/{total_cases} cases passed ({passed_cases / max(total_cases, 1):.1%})"
    )

    print(
        f"Evaluation Checks: total {total_checks}, "
        f"passed {passed_checks}, failed {failed_checks}, "
        f"skipped fields {total_skipped}, pass rate {pass_rate:.1%}"
    )

    print(
        f"Valid model outputs: "
        f"{total_cases - errors}/{total_cases}"
    )

    print("\nBy scenario:")

    for scenario, (passed, total) in sorted(by_scenario.items()):
        print(
            f"  {scenario:15} "
            f"{passed}/{total} ({passed / max(total, 1):.0%})"
        )

    print("\nBy difficulty:")

    for difficulty in ("easy", "medium", "hard"):
        if difficulty not in by_difficulty:
            continue

        passed, total = by_difficulty[difficulty]

        print(
            f"  {difficulty:15} "
            f"{passed}/{total} ({passed / max(total, 1):.0%})"
        )

    print("\nField extraction accuracy:")

    for field, (passed, total) in sorted(field_stats.items()):
        print(
            f"  {field:30} "
            f"{passed}/{total} ({passed / max(total, 1):.0%})"
        )

    if structure_errors:
        print("\nStructural errors:")

        for problem, count in structure_errors.items():
            print(f"  {problem}: {count}")

    # ---------------------------------------------------------
    # Latency
    # ---------------------------------------------------------

    if latencies:
        sorted_latencies = sorted(latencies)

        p95_index = max(
            int(len(sorted_latencies) * 0.95) - 1,
            0,
        )

        print(
            f"\nLatency: "
            f"avg {statistics.mean(latencies):.2f}s, "
            f"p95 {sorted_latencies[p95_index]:.2f}s"
        )

    # ---------------------------------------------------------
    # Print failures
    # ---------------------------------------------------------

    if failures:
        print("\nFAILURES")

        for case, problems in failures:

            print(
                f"\n- {case['id']}: "
                f"{case['user_input'][:100]!r}"
            )

            for problem in problems:
                print(f"    {problem}")

    # ---------------------------------------------------------
    # Save results
    # ---------------------------------------------------------

    output_dir = Path("evals/results")
    output_dir.mkdir(parents=True, exist_ok=True)

    output_path = output_dir / (
        f"level1-{datetime.now():%Y%m%d-%H%M%S}"
        f"-{prompt_version}-{args.split}.json"
    )

    output = {
        "level": 1,
        "evaluation_type": "dynamic_field_presence",
        "prompt_version": prompt_version,
        "cases_version": cases_version,
        "split": args.split,
        "passed_cases": passed_cases,
        "total_cases": total_cases,
        "total_evaluation_checks": total_checks,
        "passed_checks": passed_checks,
        "failed_checks": failed_checks,
        "skipped_fields": total_skipped,
        "pass_rate": pass_rate,
        "valid_outputs": total_cases - errors,
        "field_stats": {
            field: {
                "passed": passed,
                "total": total,
                "accuracy": passed / max(total, 1),
            }
            for field, (passed, total) in field_stats.items()
        },
        "prompt_text": prompt_text,
        "rows": rows,
    }

    output_path.write_text(
        json.dumps(
            output,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print(f"\nSaved results to: {output_path}")

    # ---------------------------------------------------------
    # Optional minimum pass-rate threshold
    # ---------------------------------------------------------

    if args.min is not None and pass_rate < args.min:
        sys.exit(1)


if __name__ == "__main__":
    main()
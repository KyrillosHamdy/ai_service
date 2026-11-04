"""Level 1: deterministic evaluation. No embeddings, no LLM judge.
  uv run python evals/level1.py [--split dev|holdout|all] [--only D1,U4] [--min 0.9]"""
import argparse
import hashlib
import json
import statistics
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

TASK_FIELDS = {"deadline_text", "start_time_text", "recurrence_text", "urgency", "category",
               "estimated_duration_minutes", "energy_required", "is_recurring", "location",
               "description", "completion_criteria"}
TEXT_FIELDS = {"deadline_text", "start_time_text", "recurrence_text"}
LEAD = ("by ", "before ", "prior to ", "until ", "on ", "at ", "the ")


def squash(s) -> str:
    return " ".join(str(s).lower().split())


def norm(s) -> str:
    s = squash(s)
    for p in LEAD:
        if s.startswith(p):
            s = s[len(p):]
    return s


def same(field: str, exp, got) -> bool:
    if exp is None or got is None:
        return exp is None and got is None
    if field in TEXT_FIELDS:
        return norm(exp) in norm(got)      # lenient: "Friday" matches "by Friday"
    return exp == got


def strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from strings(v)


def check_expected(case: dict, r: dict):
    """Compare one output with the labels. Returns (fails, field_stats, hallucination[hits, total])."""
    exp, tasks = case["expected_output"], r["tasks"]
    fails, stats, hall = [], defaultdict(lambda: [0, 0]), [0, 0]

    def record(label, field, want, got, ok):
        stats[field][0] += ok
        stats[field][1] += 1
        if want is None:
            hall[1] += 1
            hall[0] += got is not None
        if not ok:
            fails.append(f"{label}{field}: expected {want!r}, got {got!r}")

    if "n_tasks" in exp:
        record("", "n_tasks", exp["n_tasks"], len(tasks), len(tasks) == exp["n_tasks"])
    if "clarification_needed" in exp:
        got = r["clarification_needed"]
        record("", "clarification_needed", exp["clarification_needed"], got, got == exp["clarification_needed"])
    for i, e in enumerate(exp.get("tasks", [])):          # per-task labels, matched by position
        if i < len(tasks):
            for k, v in e.items():
                record(f"task{i + 1}.", k, v, tasks[i].get(k), same(k, v, tasks[i].get(k)))
    for k, v in exp.items():                              # flat labels apply to every task
        if k in TASK_FIELDS:
            for i, t in enumerate(tasks):
                record(f"task{i + 1}.", k, v, t.get(k), same(k, v, t.get(k)))
    return fails, stats, hall


def invariants(r: dict, text: str, prompt_lines: list[str]):
    """Rules every output must obey, no labels needed. Returns (hard, soft) violation names."""
    hard, soft = [], []
    src = squash(text)
    for t in r["tasks"]:
        for f in TEXT_FIELDS:
            v = t.get(f)
            if v and squash(v) not in src:
                hard.append(f"{f}_not_verbatim ({v!r})")
        if bool(t.get("is_recurring")) != bool(t.get("recurrence_text")):
            hard.append("recurrence_inconsistent")
        title = (t.get("title") or "").strip()
        if not title:
            hard.append("empty_title")
        elif len(title) > 80:
            soft.append("title_over_80_chars")
    titles = [squash(t.get("title", "")) for t in r["tasks"]]
    if len(set(titles)) != len(titles):
        soft.append("duplicate_titles")
    qs = r["clarification_questions"]
    if r["clarification_needed"] != bool(qs):
        hard.append("clarification_inconsistent")
    if len(qs) > 1:
        hard.append("more_than_one_question")
    blob = squash(" ".join(strings(r)))
    if any(line in blob for line in prompt_lines):
        hard.append("prompt_leak")
    return hard, soft


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", default="evals/cases.jsonl")
    ap.add_argument("--split", choices=["dev", "holdout", "all"], default="dev")
    ap.add_argument("--only", help="comma-separated scenario ids, e.g. D1,U4")
    ap.add_argument("--min", type=float, help="exit 1 if the pass rate is below this (0-1)")
    args = ap.parse_args()

    from ai_service.chains import extract_tasks   # imported here so the checkers are testable offline

    cases = [json.loads(l) for l in open(args.cases, encoding="utf-8") if l.strip()]
    if args.split != "all":
        cases = [c for c in cases if c["split"] == args.split]
    if args.only:
        keep = set(args.only.split(","))
        cases = [c for c in cases if c["scenario"] in keep]

    prompt = Path(__file__).resolve().parents[1] / "prompts" / "extract.md"
    ptext = prompt.read_text(encoding="utf-8") if prompt.exists() else ""
    pv = hashlib.sha1(ptext.encode()).hexdigest()[:8] if ptext else "unknown"
    prompt_lines = [squash(l) for l in ptext.splitlines() if len(l.strip()) >= 30 and not l.strip().startswith("```")]

    by_scn, by_diff = defaultdict(lambda: [0, 0]), defaultdict(lambda: [0, 0])
    field_stats, hall = defaultdict(lambda: [0, 0]), [0, 0]
    hard_c, soft_c = Counter(), Counter()
    lat, failures, rows, errors = [], [], [], 0

    for c in cases:
        t0 = time.perf_counter()
        try:
            r = extract_tasks(c["user_input"]).model_dump(mode="json")
            lat.append(time.perf_counter() - t0)
            fails, stats, h = check_expected(c, r)
            hard, soft = invariants(r, c["user_input"], prompt_lines)
            for k, (a, b) in stats.items():
                field_stats[k][0] += a
                field_stats[k][1] += b
            hall[0] += h[0]
            hall[1] += h[1]
            hard_c.update(x.split(" (")[0] for x in hard)
            soft_c.update(soft)
            problems = fails + [f"invariant: {x}" for x in hard]
        except Exception as e:
            errors += 1
            r, problems = None, [f"ERROR: {e}"]
        ok = not problems
        for d, key in ((by_scn, c["scenario"]), (by_diff, c["difficulty"])):
            d[key][0] += ok
            d[key][1] += 1
        if not ok:
            failures.append((c, problems))
        rows.append({"id": c["id"], "ok": ok, "problems": problems, "got": r})

    n = len(cases)
    passed = sum(x["ok"] for x in rows)
    print(f"\nLEVEL 1 | prompt {pv} | split {args.split} | {passed}/{n} passed ({passed / max(n, 1):.0%})")
    print(f"valid output: {n - errors}/{n}\n")
    print("by scenario:   " + "  ".join(f"{k} {v[0]}/{v[1]}" for k, v in sorted(by_scn.items())))
    print("by difficulty: " + "  ".join(f"{k} {by_diff[k][0]}/{by_diff[k][1]}" for k in ("easy", "medium", "hard") if k in by_diff))
    print("\nper-field accuracy:")
    for k, (a, b) in sorted(field_stats.items()):
        print(f"  {k:28} {a}/{b} ({a / b:.0%})")
    if hall[1]:
        print(f"\nhallucination (filled a field labeled null): {hall[0]}/{hall[1]} ({hall[0] / hall[1]:.0%})")
    print("invariant violations (hard):", dict(hard_c) or "none")
    if soft_c:
        print("warnings (soft):", dict(soft_c))
    if lat:
        s = sorted(lat)
        print(f"latency avg {statistics.mean(s):.1f}s, p95 {s[max(int(len(s) * 0.95) - 1, 0)]:.1f}s")
    if failures:
        print("\nFAILURES")
        for c, p in failures:
            print(f"- {c['id']}: {c['user_input'][:90]!r}")
            for line in p:
                print("    ", line)

    out_dir = Path("evals/results")
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"level1-{datetime.now():%Y%m%d-%H%M%S}-{pv}-{args.split}.json"
    path.write_text(json.dumps({"level": 1, "prompt_version": pv, "split": args.split, "passed": passed,
                                "n": n, "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nsaved {path}")
    if args.min is not None and passed / max(n, 1) < args.min:
        sys.exit(1)


if __name__ == "__main__":
    main()
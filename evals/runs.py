"""Inspect and compare saved Level 1 runs.
  uv run python evals/runs.py list
  uv run python evals/runs.py show latest D3_E1 T1_H1
  uv run python evals/runs.py diff prev latest
A run reference is a file path, 'latest', 'prev', or part of a file name (e.g. the prompt hash)."""
import difflib
import json
import sys
from pathlib import Path

RESULTS = Path("evals/results")


def files():
    return sorted(RESULTS.glob("level1-*.json"))


def resolve(ref: str) -> Path:
    fs = files()
    if not fs:
        sys.exit("no saved runs in evals/results")
    if ref == "latest":
        return fs[-1]
    if ref == "prev":
        return fs[-2]
    if Path(ref).exists():
        return Path(ref)
    hits = [f for f in fs if ref in f.name]
    if not hits:
        sys.exit(f"no run matches {ref!r}")
    return hits[-1]


def load(ref):
    p = resolve(ref)
    return p, json.loads(p.read_text(encoding="utf-8"))


def cases_by_id():
    path = Path("evals/cases.jsonl")
    if not path.exists():
        return {}
    return {c["id"]: c for c in (json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip())}


def cmd_list():
    for i, f in enumerate(files()):
        d = json.loads(f.read_text(encoding="utf-8"))
        print(f"{i:2}  {f.name}   prompt {d['prompt_version']}  {d['split']:8} {d['passed']}/{d['n']}")


def cmd_show(ref, ids):
    p, d = load(ref)
    cases = cases_by_id()
    print(f"{p.name}\n")
    for r in (r for r in d["rows"] if r["id"] in ids):
        c = cases.get(r["id"], {})
        print(f"=== {r['id']}  {'PASS' if r['ok'] else 'FAIL'}")
        print("input:   ", c.get("user_input"))
        print("expected:", json.dumps(c.get("expected_output"), ensure_ascii=False))
        print("got:     ", json.dumps(r["got"], ensure_ascii=False, indent=1))
        for line in r["problems"]:
            print("problem: ", line)
        print()


def cmd_diff(a_ref, b_ref):
    (pa, a), (pb, b) = load(a_ref), load(b_ref)
    print(f"OLD {pa.name}  prompt {a['prompt_version']}  {a['passed']}/{a['n']}")
    print(f"NEW {pb.name}  prompt {b['prompt_version']}  {b['passed']}/{b['n']}\n")
    if a["split"] != b["split"]:
        print(f"WARNING: different splits ({a['split']} vs {b['split']})\n")
    if a.get("cases_version") != b.get("cases_version"):
        print("WARNING: labels changed between these runs, so score changes may come from the dataset, not the prompt.\n")
    ra, rb = {r["id"]: r for r in a["rows"]}, {r["id"]: r for r in b["rows"]}
    common = ra.keys() & rb.keys()
    fixed = sorted(i for i in common if not ra[i]["ok"] and rb[i]["ok"])
    broken = sorted(i for i in common if ra[i]["ok"] and not rb[i]["ok"])
    still = sorted(i for i in common if not ra[i]["ok"] and not rb[i]["ok"])
    print(f"fixed ({len(fixed)}):  {', '.join(fixed) or '-'}")
    print(f"BROKEN ({len(broken)}): {', '.join(broken) or '-'}")
    print(f"still failing ({len(still)}): {', '.join(still) or '-'}")
    only = (ra.keys() ^ rb.keys())
    if only:
        print(f"\nnot in both runs: {', '.join(sorted(only))}")
    for i in broken:
        print(f"\n{i} now fails:")
        for line in rb[i]["problems"]:
            print("   ", line)
    if a.get("prompt_text") and b.get("prompt_text") and a["prompt_text"] != b["prompt_text"]:
        print("\nPROMPT CHANGES")
        diff = difflib.unified_diff(a["prompt_text"].splitlines(), b["prompt_text"].splitlines(), "old", "new", lineterm="", n=0)
        print("\n".join(diff))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "list":
        cmd_list()
    elif cmd == "show" and len(sys.argv) >= 4:
        cmd_show(sys.argv[2], set(sys.argv[3:]))
    elif cmd == "diff" and len(sys.argv) == 4:
        cmd_diff(sys.argv[2], sys.argv[3])
    else:
        print(__doc__)
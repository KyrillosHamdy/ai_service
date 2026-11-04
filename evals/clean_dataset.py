"""uv run python evals/clean_dataset.py path/to/extraction_scenarios.jsonl"""
import ast
import hashlib
import json
import re
import sys
from pathlib import Path

src = Path(sys.argv[1])
dst = Path("evals/cases.jsonl")
if dst.exists() and "--force" not in sys.argv:
    sys.exit(f"{dst} exists. Use --force to overwrite.")

LEVEL = {"E": "easy", "M": "medium", "H": "hard"}
cases = []
for n, line in enumerate(src.read_text(encoding="utf-8").splitlines(), 1):
    s = line.strip().rstrip(",")
    if not s:
        continue
    try:
        c = ast.literal_eval(s)  # handles None/True, which json.loads rejects
    except Exception as e:
        sys.exit(f"line {n}: cannot parse ({e})")
    m = re.match(r"([A-Z]\d+)_([EMH])\d+$", c["id"])
    if not m:
        sys.exit(f"line {n}: unexpected id {c['id']!r}")
    c["scenario"], c["difficulty"] = m.group(1), LEVEL[m.group(2)]
    h = int(hashlib.md5(c["id"].encode()).hexdigest(), 16)
    c["split"] = "holdout" if h % 4 == 0 else "dev"
    c["reviewed"] = False
    cases.append(c)

dst.parent.mkdir(exist_ok=True)
with open(dst, "w", encoding="utf-8", newline="\n") as f:
    for c in cases:
        f.write(json.dumps(c, ensure_ascii=False) + "\n")
print(f"wrote {len(cases)} cases -> {dst}")
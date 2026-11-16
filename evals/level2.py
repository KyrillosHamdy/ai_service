import json
from pathlib import Path
from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity

def run_level2_title_evaluation(
    cases_file="evals\\cases.jsonl",
    results_file="evals\\results\level1-20261105-200212-fa445334-dev.json",
    similarity_threshold=0.60
):
    print(f"Loading test cases from {cases_file}...")
    cases = [
        json.loads(line) 
        for line in Path(cases_file).read_text(encoding="utf-8").splitlines() 
        if line.strip()
    ]
    
    results = {}
    if Path(results_file).exists():
        results_data = json.loads(Path(results_file).read_text(encoding="utf-8"))
        for row in results_data.get("rows", []):
            results[row["id"]] = row.get("got")

    print("Loading embedding model for task title evaluation...")
    model = SentenceTransformer("all-MiniLM-L6-v2")

    total_cases = 0
    passed_cases = 0
    total_titles_evaluated = 0
    passed_titles = 0

    for case in cases:
        case_id = case["id"]
        expected = case["expected_output"]
        actual = results.get(case_id)

        if not actual:
            continue

        total_cases += 1
        case_passed = True
        fails = []

        exp_tasks = expected.get("tasks", [])
        act_tasks = actual.get("tasks", [])

        # Extract titles from expected and actual output
        exp_titles = [t.get("title", "") for t in exp_tasks if isinstance(t, dict) and t.get("title")]
        act_titles = [t.get("title", "") for t in act_tasks if isinstance(t, dict) and t.get("title")]

        if exp_titles and act_titles:
            exp_embeddings = model.encode(exp_titles)
            act_embeddings = model.encode(act_titles)
            sim_matrix = cosine_similarity(exp_embeddings, act_embeddings)

            for i, exp_t in enumerate(exp_titles):
                total_titles_evaluated += 1
                
                if len(sim_matrix[i]) > 0:
                    best_match_idx = sim_matrix[i].argmax()
                    max_sim = sim_matrix[i][best_match_idx]
                    act_t = act_titles[best_match_idx]
                else:
                    max_sim = 0.0
                    act_t = "None"
                
                if max_sim >= similarity_threshold:
                    passed_titles += 1
                else:
                    case_passed = False
                    fails.append(
                        f"Title mismatch (sim {max_sim:.2f}): "
                        f"expected '{exp_t}', got '{act_t}'"
                    )
        elif len(exp_titles) != len(act_titles):
            case_passed = False
            fails.append(f"Task count/title mismatch: expected {len(exp_titles)} titles, got {len(act_titles)}")

        if case_passed:
            passed_cases += 1
        else:
            print(f"FAIL {case_id}:")
            for f in fails:
                print(f"  - {f}")

    # Summary Report
    print("\n--- LEVEL 2 TITLE EVALUATION SUMMARY ---")
    pass_rate = passed_cases / max(total_cases, 1)
    title_acc = passed_titles / max(total_titles_evaluated, 1)
    print(f"Cases Passed: {passed_cases}/{total_cases} ({pass_rate:.1%})")
    print(f"Title Accuracy: {passed_titles}/{total_titles_evaluated} ({title_acc:.1%})")

if __name__ == "__main__":
    run_level2_title_evaluation()
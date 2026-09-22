import json
from pathlib import Path

from app.graph import run_query
from app.guardrails import validate_input

ROOT = Path(__file__).resolve().parents[1]
questions = json.loads((ROOT / "data" / "eval_questions.json").read_text())

passed = 0
for i, item in enumerate(questions, 1):
    allowed, clean, _ = validate_input(item["question"])
    if not allowed:
        print(f"{i}. BLOCKED: {clean}")
        continue

    result = run_query(clean, actor="evaluation")
    checks = [result.get("intent") == item["expected_intent"]]
    sql = (result.get("sql_query") or "").lower()
    answer = (result.get("answer") or "").lower()
    checks.extend(term.lower() in sql for term in item.get("expected_sql_terms", []))
    checks.extend(term.lower() in answer for term in item.get("expected_answer_terms", []))
    outcome = "PASS" if all(checks) else "FAIL"
    passed += int(outcome == "PASS")
    print("=" * 70)
    print(f"{i}. {outcome}: {item['question']}")
    print(f"Expected route: {item['expected_intent']}")
    print(f"Actual route:   {result.get('intent')}")
    print(f"Tool:           {result.get('tool_used')}")
    print(f"Answer:         {result.get('answer')}")

print("=" * 70)
print(f"Evaluation result: {passed}/{len(questions)} cases passed")
if passed != len(questions):
    raise SystemExit(1)

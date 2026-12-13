"""Evaluates the price-lookup agent on a 10-question test set.
Measures accuracy, cost and time per task and saves the results as a spreadsheet (CSV)."""
import csv
import json
import re
import sys
import time

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

MODEL = "openai/gpt-oss-120b"
INPUT_PRICE_PER_M = 0.15    # approximate USD per 1M input tokens, check Groq pricing
OUTPUT_PRICE_PER_M = 0.60   # approximate USD per 1M output tokens, check Groq pricing


# ---------- The agent being evaluated (Quest 1 price agent) ----------
def get_price(product_name):
    with open("products.json") as f:
        products = json.load(f)
    price = products.get(product_name.lower())
    if price is None:
        return {"error": f"'{product_name}' not found"}
    return {"product": product_name, "price_inr": price}


TOOLS = [{
    "type": "function",
    "function": {
        "name": "get_price",
        "description": "Look up the price of one product in INR from the local product file.",
        "parameters": {
            "type": "object",
            "properties": {"product_name": {"type": "string", "description": "e.g. laptop, mouse"}},
            "required": ["product_name"],
        },
    },
}]


def ask(client, question, max_steps=8):
    """Runs the agent on one question. Returns answer, number of tool calls, token usage."""
    messages = [
        {"role": "system", "content": "Answer using only the get_price tool. "
         "If a product is not found, say it was not found. Do the arithmetic carefully."},
        {"role": "user", "content": question},
    ]
    tool_calls_made, prompt_tokens, completion_tokens = 0, 0, 0

    for _ in range(max_steps):
        response = client.chat.completions.create(model=MODEL, messages=messages, tools=TOOLS)
        if response.usage:
            prompt_tokens += response.usage.prompt_tokens
            completion_tokens += response.usage.completion_tokens
        msg = response.choices[0].message

        if not msg.tool_calls:
            return msg.content or "", tool_calls_made, prompt_tokens, completion_tokens

        messages.append({
            "role": "assistant", "content": msg.content or "",
            "tool_calls": [{"id": tc.id, "type": "function",
                            "function": {"name": tc.function.name,
                                         "arguments": tc.function.arguments}}
                           for tc in msg.tool_calls],
        })
        for tc in msg.tool_calls:
            tool_calls_made += 1
            result = get_price(**json.loads(tc.function.arguments))
            messages.append({"role": "tool", "tool_call_id": tc.id, "content": json.dumps(result)})

    return "(stopped: too many steps)", tool_calls_made, prompt_tokens, completion_tokens


# ---------- Checking answers ----------
def normalise(text):
    """Lowercase and remove commas/currency so 55,000 matches 55000."""
    text = text.lower().replace(",", "")
    return text.replace("\u20b9", "").replace("rs.", "").replace("inr", "")


def is_correct(answer, must_contain):
    """Correct if ANY of the pipe-separated options appears in the answer."""
    answer = normalise(answer)
    return any(option.strip().lower() in answer for option in must_contain.split("|"))


# ---------- Running the evaluation ----------
def run_eval(client, ask_fn=ask):
    with open("test_set.csv", newline="", encoding="utf-8") as f:
        tests = list(csv.DictReader(f))

    rows = []
    for test in tests:
        answer, calls, p_tok, c_tok, error = "", 0, 0, 0, ""
        start = time.perf_counter()
        for attempt in (1, 2, 3):                      # retry if the API is busy
            try:
                answer, calls, p_tok, c_tok = ask_fn(client, test["question"])
                error = ""
                break
            except Exception as exc:
                error = str(exc)[:120]
                time.sleep(5)
        seconds = time.perf_counter() - start

        correct = (not error) and is_correct(answer, test["must_contain"])
        cost = (p_tok * INPUT_PRICE_PER_M + c_tok * OUTPUT_PRICE_PER_M) / 1_000_000
        rows.append({
            "id": test["id"],
            "question": test["question"],
            "expected_answer": test["expected_answer"],
            "agent_answer": (answer or error).replace("\n", " ").strip(),
            "result": "PASS" if correct else "FAIL",
            "tool_calls": calls,
            "total_tokens": p_tok + c_tok,
            "est_cost_usd": round(cost, 6),
            "seconds": round(seconds, 2),
        })
        print(f"[{test['id']:>2}] {rows[-1]['result']}  {seconds:5.2f}s  "
              f"${cost:.5f}  {test['question']}")
    return rows


def summarise(rows):
    n = len(rows)
    passed = sum(r["result"] == "PASS" for r in rows)
    total_cost = sum(r["est_cost_usd"] for r in rows)
    total_time = sum(r["seconds"] for r in rows)
    return {
        "questions": n,
        "passed": passed,
        "accuracy_percent": round(100 * passed / n, 1),
        "total_cost_usd": round(total_cost, 6),
        "avg_cost_per_task_usd": round(total_cost / n, 6),
        "total_time_seconds": round(total_time, 2),
        "avg_time_per_task_seconds": round(total_time / n, 2),
        "avg_tool_calls_per_task": round(sum(r["tool_calls"] for r in rows) / n, 2),
    }


def save_results(rows, summary):
    with open("eval_results.csv", "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    with open("eval_summary.csv", "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["metric", "value"])
        writer.writerows(summary.items())


def main():
    from groq import Groq
    rows = run_eval(Groq())
    summary = summarise(rows)
    save_results(rows, summary)

    print("\n=== SUMMARY ===")
    for key, value in summary.items():
        print(f"{key}: {value}")
    print("\nSaved eval_results.csv and eval_summary.csv (open them in Excel).")


if __name__ == "__main__":
    main()

# Agent Evaluation

Evaluates the price-lookup tool-using agent (Quest 1) on a **10-question test
set with expected answers**, and measures **accuracy, cost and time per task**.

## The test set (`test_set.csv`)

| Type | Questions | Why |
|---|---|---|
| Simple lookup | 1-4 | One tool call, one price |
| Product not in the file | 5, 10 | Checks the agent says "not found" instead of making up a price |
| Combine prices (total, difference) | 6, 8, 9 | Needs several tool calls and correct arithmetic |
| Comparison | 7 | Needs two lookups and a decision |

Each question has an `expected_answer` and a `must_contain` rule. An answer is
marked **PASS** if it contains the expected value (commas and the rupee sign are
ignored, so `₹55,000` matches `55000`).

## How it measures

- **Accuracy:** PASS count / 10
- **Time per task:** wall-clock seconds for each question (including tool calls)
- **Cost per task:** tokens used x approximate Groq price per token (estimate,
  prices are set at the top of `evaluate.py`)
- **Tool calls per task:** how many times the agent used the tool

## Run it

```bash
pip install -r requirements.txt
set GROQ_API_KEY=your_key      # PowerShell: $env:GROQ_API_KEY="your_key"
python evaluate.py
```

Outputs (open them in Excel):

- `eval_results.csv`: one row per question (answer, PASS/FAIL, tool calls, tokens, cost, seconds)
- `eval_summary.csv`: accuracy, total and average cost, total and average time

## Results

See `eval_results.csv` and `eval_summary.csv` in this repo.

## Limitations

- The pass/fail check looks for the expected value in the answer, so a rare
  wrong answer that also mentions the expected word could pass. Read the
  `agent_answer` column to double-check.
- Cost is an estimate from token counts, not a bill.
- Ten questions is a small test set. A larger set would give steadier numbers.

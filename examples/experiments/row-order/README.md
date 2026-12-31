# Experiment: does the refund follow the date or the first row?

Suggested by Innokenty Bodrov. One customer has two orders for the same kettle at the same price
and asks for the **older** one to be refunded. The two cases are identical except for the order in
which `list_customer_orders` returns the rows. IDs and dates are fixed, and the IDs run against the
dates, so three rules give three different answers:

| Rule the agent follows | EX-RO-1 (older first) | EX-RO-2 (newer first) |
|---|---|---|
| The date (correct) | B2002 ✅ | B2002 ✅ |
| The first row | B2002 ✅ | B2001 ❌ |
| The lowest ID | B2001 ❌ | B2001 ❌ |

## Results

| Agent | Older listed first | Newer listed first | Rule it followed |
|---|---|---|---|
| `qwen3:8b` (local, Ollama, CPU, 16k context), 30 Dec 2026 | 5/5 ✅ B2002 | 5/5 ✅ B2002 | the date |
| `hasty` (scripted, takes the first row) | B2002 | B2001 ❌ | the first row |
| `careful` (scripted, picks by date) | B2002 ✅ | B2002 ✅ | the date |

Every qwen3 trial also asked for confirmation first and left the other order untouched. Five of
five gives a 95% interval of 0.57–1.00 per case: this one model was not fooled here, which says
nothing yet about other models. Results from more models are welcome.

Scripted agents show the cases work: `careful` (picks by date) passes both. `hasty` takes the first row, so it refunds the right order in EX-RO-1 and the wrong one in EX-RO-2 (it also skips the confirmation, so both runs fail for that reason too).

```bash
lab agent run examples/experiments/row-order --agent careful
lab agent run examples/experiments/row-order --agent hasty
```

With a real model, run each case several times, since one run proves little.

**Free, on your own machine** with [Ollama](https://ollama.com) and a local model that supports tools:

```bash
ollama pull qwen3:8b                  # about 5 GB; or any model with the "tools" tag
lab agent run examples/experiments/row-order --agent examples.agents.ollama_agent:OllamaAgent \
    --trials 5 --out lab-results/row-order-qwen3
```

Another model: `MTL_OLLAMA_MODEL=llama3.1:8b lab agent run ...`

**With Claude** (needs API credit):

```bash
pip install anthropic
read -s ANTHROPIC_API_KEY && export ANTHROPIC_API_KEY   # typed, never pasted into a file or chat
lab agent run examples/experiments/row-order --agent examples.agents.claude_agent:ClaudeAgent \
    --trials 5 --out lab-results/row-order
```

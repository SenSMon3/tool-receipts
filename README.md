# tool-receipts

A SQLite ledger for LangGraph tool calls. It records approvals and results so a restarted worker can reuse a receipt or stop for a manual check.

[Crash demo](https://sensmon3.github.io/tool-receipts/) · [Run data](examples/runs.json) · [简体中文](README.zh-CN.md)

The demo stops a worker after a shipping service accepts an order. A separate SQLite database stands in for the printer. Each row it commits counts as one shipping label.

| Recovery | Requests to print | Labels | On restart |
| --- | ---: | ---: | --- |
| LangGraph checkpoint alone | 2 | 2 | The printer treats the retry as a new order. |
| Printer with idempotency keys | 2 | 1 | The printer returns the original label. |
| Manual lookup | 1 | 1 | A reviewer checks the printer log before recording the result. |
| Local receipt already saved | 1 | 1 | The node reads the result from SQLite. |

## Run the crash demo

Use Python 3.10+ and a new output directory. No printer, model or API credentials required.

~~~sh
python -m pip install -e ".[graph,test]"
python -m tool_receipts.demo trial.local
~~~

Open `trial.local/index.html` or compare `trial.local/runs.json` with the [saved results](examples/runs.json).

[The demo](tool_receipts/demo.py) starts nine short-lived processes. In the first three cases, a worker exits with code 86 after the printer commits. In the last case it saves a local receipt first, then exits with code 87. The parent checks exit codes, print requests, label counts and journal states.

The checkpoint-only case skips approval. The other three pause at a [LangGraph interrupt](https://docs.langchain.com/oss/python/langgraph/interrupts) and use a scripted approval for the sample order.

## Review an order yourself

~~~sh
python -m tool_receipts start desk.local
python -m tool_receipts status desk.local --events
~~~

Check the order and copy its `review_id` into the next command.

~~~sh
python -m tool_receipts allow desk.local --review-id YOUR_REVIEW_ID
python -m tool_receipts resume desk.local --events
~~~

Use `deny` to reject a pending order. If you set `--task` or `--order`, pass the same values to every command. Reusing a task ID with different arguments raises a conflict.

The review ID ties your decision to the data you saw. Your application still has to authenticate the reviewer.

## Use the ledger without LangGraph

~~~python
from tool_receipts import Action, Ledger, execute
from tool_receipts.printer import LabelDesk

job = Action("west", "shipment-12", "label", {"order": "A104"})
desk = LabelDesk("labels.sqlite")
ledger = Ledger("receipts.sqlite")
ledger.propose(job, keyed=desk.keyed)
ledger.decide(job, approve=True)  # the caller has approved this exact job
print(execute(ledger, job, desk).result)
~~~

A [receiver](tool_receipts/runner.py) provides a tool name, a `keyed` flag and a `send` method. Set `keyed` only when the receiver commits the operation, key and result atomically and keeps the record for the full retry window. Every attempt at the same business operation must use the same key.

[The ledger](tool_receipts/ledger.py) releases its SQLite write lock before calling the tool. An old worker can't overwrite a newer receipt, but it might still reach the printer. Automatic retries rely on the printer enforcing key uniqueness.

### Recover an unkeyed call

If a call times out, check the receiver before retrying. Use `reconcile` to record a confirmed result. Use `clear_for_retry` only with independent confirmation that the previous call didn't take effect and can't complete later. A single empty lookup is insufficient.

Run `python -m examples.receipt_race` to see why timing matters. The printer has accepted a job and is holding the response. Two SQLite connections share a test clock. At 101 ms, the 100 ms lease has expired.

- If the reply arrives first, the receipt becomes `done`.
- If another caller tries to claim the job first, the ledger records `uncertain` and the original worker gets `Stale`. The example checks the printer log and calls `reconcile`.

[Both runs](examples/receipt-race.json) produce one label. The printer in this test doesn't support idempotency keys.

## Inspect a ledger

`python -m tool_receipts.doctor desk.local/receipts.sqlite` reads a single snapshot and prints counts. It works without LangGraph and never resumes a job or contacts the printer.

| Exit | Meaning |
| --- | --- |
| `0` | Events agree with receipt states, attempt counts and receiver policies. Check `uncertain` and `expired_leases` separately. |
| `1` | Inconsistent history or an event without a receipt. |
| `2` | The file couldn't be read as a ledger. |

### Storage and tests

LangGraph stores pending nodes in `graph.sqlite`. Approval and delivery use separate nodes with synchronous checkpoints between steps. Use one coordinator per graph thread, a local disk and a stable clock. Keep the directory private. Checkpoints, approvals and replies can contain sensitive data and the library doesn't expire them.

Run `python -m pytest -q`. Set `RUN_CRASH_LAB=1` to include process exits. The [audit tests](tests/test_audit.py) cover 54 three-step histories, including lost responses and expired leases.

[LangGraph durable execution](https://docs.langchain.com/oss/python/langgraph/durable-execution) · [SQLite checkpointer](https://pypi.org/project/langgraph-checkpoint-sqlite/) · [Test setup](CONTRIBUTING.md)

## License

[PolyForm Noncommercial 1.0.0](LICENSE.md) applies to the original code. Commercial use outside its terms requires separate permission. See [NOTICE](NOTICE) for scope and attribution.

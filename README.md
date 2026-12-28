# Tool Receipts

A SQLite ledger for Python tool calls. It records the approval, a fingerprint of the request and the result. A worker can reopen the ledger and return a saved result without calling the tool again.

[简体中文](README.zh-CN.md) · [Crash recovery demo](https://sensmon3.github.io/tool-receipts/) · [LangGraph example](tool_receipts/demo.py)

## Reuse a receipt

Run `python -m pip install .` from the checkout with Python 3.10+. Start in an empty directory. [LabelDesk](tool_receipts/printer.py) uses a second SQLite file to simulate a label printer.

```python
from tool_receipts import Action, Ledger, execute
from tool_receipts.printer import LabelDesk

job = Action("west", "shipment-12", "label", {"order": "A104"})
ledger = Ledger("receipts.sqlite")
printer = LabelDesk("labels.sqlite")

ledger.propose(job, keyed=printer.keyed)
ledger.decide(job, approve=True)

first = execute(ledger, job, printer)
again = execute(Ledger("receipts.sqlite"), job, printer)
assert first.result == again.result == {"label": 1}
assert len(printer.requests()) == 1
```

The printer received one request even though `execute` ran twice.

The pair `("west", "shipment-12")` identifies this operation. Reusing it with a different tool or different arguments raises `Conflict`. The example approves the request inline. In an application, wait for the reviewer's decision before calling `decide`.

## Recover an interrupted call

A tool can finish before the worker saves the receipt. Recovery depends on what the receiving service can verify.

- **With idempotency keys**, send the same key on every attempt. Only set `keyed=True` if the receiver commits the operation, key and result atomically and retains them throughout the retry window.
- **Without keys**, an uncertain call needs review. Check the receiver's records and use `reconcile` to save a confirmed result. Only use `clear_for_retry` if you know the previous request had no effect and cannot complete later. An empty lookup alone is insufficient.

The [ledger](tool_receipts/ledger.py) releases its write lock during I/O. An expired worker can still reach the service. Run `python -m examples.receipt_race` to compare [two orderings of a late reply and a new claim](examples/receipt-race.json). The second ordering leaves the call `uncertain` until a reviewer confirms the label.

## LangGraph

Run the crash test from the repository root with a fresh output directory. No API key is required.

```sh
python -m pip install ".[graph,test]"
python -m tool_receipts.demo trial.local
```

Open `trial.local/index.html` to inspect the run. The test stops each worker after the simulated printer commits. In the last case the worker also saves the receipt before exiting.

| Recovery method | Print requests | Labels |
| --- | ---: | ---: |
| Resume from the graph checkpoint alone | 2 | 2 |
| Retry with a key the printer recognizes | 2 | 1 |
| Check the printer log manually | 1 | 1 |
| Read the saved receipt | 1 | 1 |

[Recorded results](examples/runs.json) · [LangGraph interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts) · [Durable execution](https://docs.langchain.com/oss/python/langgraph/durable-execution)

### Review a pending order

```sh
python -m tool_receipts start desk.local
python -m tool_receipts status desk.local --events
```

Check the order and replace `YOUR_REVIEW_ID` with its `review_id`. Use `deny` in place of `allow` to reject it.

```sh
python -m tool_receipts allow desk.local --review-id YOUR_REVIEW_ID
python -m tool_receipts resume desk.local --events
python -m tool_receipts.doctor desk.local/receipts.sqlite
```

The ID binds a decision to the order shown. Your application must authenticate the reviewer. If you set `--order` or `--task`, use the same values throughout.

`doctor` opens a read-only snapshot. Exit code `0` means the event history is consistent. Check the `uncertain` and `expired_leases` counts separately. Exit code `1` means the history is inconsistent and `2` means the ledger could not be read.

Keep the SQLite files on a private local disk. Checkpoints, approvals and replies have no automatic expiry. Use one coordinator per graph thread and a stable clock.

## Tests

Run `python -m pytest -q`. Set `RUN_CRASH_LAB=1` to include the subprocess crash tests. See [CONTRIBUTING.md](CONTRIBUTING.md) for individual cases.

## License

[PolyForm Noncommercial 1.0.0](LICENSE.md) applies to the original code. Commercial use outside its terms requires separate permission. See [NOTICE](NOTICE) for scope and attribution.

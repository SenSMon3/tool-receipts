# tool-receipts

A SQLite receipt ledger for LangGraph tool calls. A shipping service accepts an order, then the worker dies before it can save the response. Does a restart print the label twice?

[Compare the four recoveries](https://sensmon3.github.io/tool-receipts/) · [Saved run](examples/runs.json) · [简体中文](README.zh-CN.md)

The test printer counts one committed row in a separate SQLite database as one label.

| Recovery path | Receiver calls | Labels | What happened |
| --- | ---: | ---: | --- |
| Graph only | 2 | 2 | A second delivery created a new job. |
| Receiver key | 2 | 1 | The service returned the original label. |
| Manual check | 1 | 1 | The retry stopped. A separate step looked up the label. |
| Saved receipt | 1 | 1 | The node returned the stored result. |

## Run the experiment

Use Python 3.10+ and a new output directory.

~~~sh
python -m pip install -e ".[graph,test]"
python -m tool_receipts.demo trial.local
~~~

[The experiment](tool_receipts/demo.py) runs nine short-lived worker processes on one machine. It needs no printer, model or credentials.

In the first three cases the child exits with 86 after the service commits. In the fourth it exits with 87 after the local receipt commits. The parent checks exit codes, counts and journal states. Compare `trial.local/runs.json` with the [saved run](examples/runs.json), or open `trial.local/index.html`.

The graph-only case isolates delivery without an approval node. The others use a LangGraph interrupt and a scripted yes for the example order.

## Review one request

~~~sh
python -m tool_receipts start desk.local
python -m tool_receipts status desk.local --events
~~~

Check the order, then copy the `review_id` from the prompt into the next command.

~~~sh
python -m tool_receipts allow desk.local --review-id YOUR_REVIEW_ID
python -m tool_receipts resume desk.local --events
~~~

Use `deny` to reject a pending request. Pass the same `--task` and `--order` to every command if you change the defaults. Reusing a task ID with different arguments is a conflict. The review ID binds the response to the displayed data. Authenticate the reviewer in your application.

## Use the ledger on its own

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

The [receiver protocol](tool_receipts/runner.py) has a tool name, a boolean `keyed` flag and a `send` method. Set the flag only if the receiver stores the key and result atomically with the effect and retains them for the entire retry window. The key must identify one business operation across all attempts.

## What if the receipt is just late?

Run `python -m examples.receipt_race` from the checkout. A fake printer accepts one label and holds its reply. Two SQLite connections share a controlled clock. At 101 ms the 100 ms lease has expired.

- Let the reply through and the ledger records `done`.
- Let a second caller try to claim the job first and the ledger records `uncertain`. The first worker gets `Stale`. After checking the printer log, the example calls `reconcile` to record the existing label.

The printer has no idempotency keys. Both paths [print exactly one label](examples/receipt-race.json). A second claim changes who can record the result.

## Check a whole ledger

`python -m tool_receipts.doctor desk.local/receipts.sqlite` reads one SQLite snapshot and prints counts. It never resumes a workflow or calls the printer. You can run it without LangGraph.

Exit code `0` means the recorded transitions agree with the receipt states, attempt counts and receiver policies. Check `uncertain` and `expired_leases` separately. Either can occur in a valid history. Exit `1` flags inconsistent histories or events with no receipt. Exit `2` means the file could not be read as a ledger.

A clean history cannot tell you whether the printer actually made a label. Check the receiver before clearing an uncertain call.

## Failure boundaries

- [LangGraph](https://docs.langchain.com/oss/python/langgraph/interrupts) keeps the pending node in `graph.sqlite`. Review and delivery run in different nodes. The worker waits for synchronous checkpoints between steps.
- [The ledger](tool_receipts/ledger.py) holds a write lock just long enough to claim a lease. Tool I/O happens outside it. A stale worker cannot overwrite a newer receipt. It could still reach the external service, so that service must enforce key uniqueness for automatic retries.
- After an unkeyed timeout, `reconcile` records a confirmed result. `clear_for_retry` requires independent confirmation that the old call never took effect and cannot do so later. An empty lookup alone is insufficient.
- This example assumes one coordinator per graph thread, local disks and a stable wall clock. Use a trusted directory. Checkpoints, review data and tool replies can contain private information. The core has no expiry or retention job.

Run `python -m pytest -q` for the fast suite. Set `RUN_CRASH_LAB=1` to include the process exits. [The state tests](tests/test_audit.py) also cover 54 three-step histories, including lost responses and lease expiry.

[Durable execution in LangGraph](https://docs.langchain.com/oss/python/langgraph/durable-execution) · [SQLite checkpointer](https://pypi.org/project/langgraph-checkpoint-sqlite/)

## License

[PolyForm Noncommercial 1.0.0](LICENSE.md) applies to the original code. Commercial use outside its terms requires separate permission. See [NOTICE](NOTICE) for scope and attribution.

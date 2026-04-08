# tool-receipts


A label service commits a print job. The worker dies before LangGraph saves the result. Does a restart print the label twice?

[Open the recovery log](https://sensmon3.github.io/tool-receipts/) or download the [offline page](docs/index.html).

[![The same key sent twice produced one label](docs/review.png)](https://sensmon3.github.io/tool-receipts/)

## Run the experiment

Use Python 3.10+ and a new output directory.

~~~sh
python -m pip install -e ".[graph,test]"
python -m tool_receipts.demo trial.local
~~~

Nine short-lived worker processes run four cases. A label is a committed row in a separate SQLite database. No printer, model, credentials or external service is needed.

| Recovery path | Receiver calls | Labels | What happened |
| --- | ---: | ---: | --- |
| Graph only | 2 | 2 | A second delivery created a new job. |
| Receiver key | 2 | 1 | The service returned the original label. |
| Manual check | 1 | 1 | The retry stopped. A separate step looked up the label. |
| Saved receipt | 1 | 1 | The node returned the stored result. |

In the first three cases the child exits with 86 after the service commits. In the fourth it exits with 87 after the local receipt commits. The parent checks exit codes, counts and journal states. Compare `trial.local/runs.json` with the [saved run](examples/runs.json), or open `trial.local/index.html`.

The graph-only case isolates delivery without an approval node. The others use a LangGraph interrupt and a scripted yes for the example order.

# Reproduce a lost receipt

Use a new Python 3.10+ virtual environment and run from the checkout.

~~~sh
python -m pip install ".[graph,test]"
python -m pytest -q tests/test_policy.py tests/test_doctor.py
RUN_CRASH_LAB=1 python -m pytest -q
~~~

In PowerShell set `$env:RUN_CRASH_LAB = '1'` before the last command.
The crash suite deliberately terminates child processes. It uses a temporary
SQLite printer and never contacts a shipping service.

For a retry change, record the number of calls **and** the number of labels.
Test a receiver with a durable key and one without it. Include a late reply
from the first attempt. A second key for the same order would hide a duplicate.

When adding a transition, update [replay](tool_receipts/audit.py) and test
which receiver policy allows it. Run the [read-only check](tool_receipts/doctor.py)
against a disposable ledger. Share counts and event kinds. Keep the databases,
operator notes and tool replies private.

import pytest
from tool_receipts import Action, Ledger, runner


class Spy:
    tool = "print"
    keyed = True

    def __init__(self):
        self.keys = []

    def send(self, action, *, key):
        self.keys.append(key)
        return {"copy": 7}


def test_adaptor():
    assert isinstance(Spy(), runner.Receiver)


def test_check_target():
    with pytest.raises(runner.Conflict):
        runner.validate(Action("shop", "a", "scan", {}), Spy())


def setup(folder, receiver):
    db = Ledger(folder / "box.db")
    action = Action("batch", "x", "print", {})
    db.propose(action, keyed=receiver.keyed)
    db.decide(action, approve=True)
    return db, action, receiver


def test_execute(tmp_path):
    db, req, spy = setup(tmp_path, Spy())
    first = runner.execute(db, req, spy)
    assert first == runner.execute(db, req, spy)
    assert spy.keys == [req.receiver_key]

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


@pytest.mark.parametrize("keyed,status", [(True, "approved"), (False, "uncertain")])
def test_timeout(tmp_path, keyed, status):
    class Lost(Spy):
        def send(self, action, *, key):
            self.keys.append(key)
            raise TimeoutError("reply lost")

    broken = Lost()
    broken.keyed = keyed
    db, req, _ = setup(tmp_path, broken)
    with pytest.raises(TimeoutError):
        runner.execute(db, req, broken)
    assert db.get(req).status == status
    assert broken.keys == [req.receiver_key if keyed else None]


def test_unusable_response(tmp_path):
    spy = Spy()
    spy.keyed = False
    spy.send = lambda action, key: {"bad": object()}
    db, req, _ = setup(tmp_path, spy)
    with pytest.raises(TypeError):
        runner.execute(db, req, spy)
    assert db.get(req).status == "uncertain"


def test_nested_request(tmp_path):
    db, req, spy = setup(tmp_path, Spy())
    db.db.timeout = 0.05
    other = Action("batch", "y", "print", {})

    def send(action, *, key):
        db.propose(other)
        return {}

    spy.send = send
    runner.execute(db, req, spy)
    assert db.get(other).status == "pending"

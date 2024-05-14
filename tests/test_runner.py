from tool_receipts import runner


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

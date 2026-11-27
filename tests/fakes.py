"""Testlerde kullanılan sahte Claude istemcisi ve hazır senaryolar."""

from types import SimpleNamespace as NS


def tool_use(id, name, **input):
    return NS(type="tool_use", id=id, name=name, input=input)


class FakeClient:
    """Sırayla önceden yazılmış yanıtları döner; gelen istekleri kaydeder."""

    def __init__(self, responses):
        self.responses = iter(responses)
        self.calls = []
        self.beta = NS(messages=NS(create=self._create))

    def _create(self, **kwargs):
        self.calls.append({**kwargs, "messages": list(kwargs["messages"])})  # o anki kopya
        r = next(self.responses)
        if not hasattr(r, "usage"):
            r.usage = NS(input_tokens=100, output_tokens=50,
                         cache_read_input_tokens=0, cache_creation_input_tokens=0)
        return r


def demo_fix_responses():
    """examples/demo_repo'daki iki hatayı düzelten ajan senaryosu."""
    fix_total = tool_use("t2", "edit_file", path="cart.py",
                         old="return subtotal - discount_percent",
                         new="return subtotal * (100 - discount_percent) / 100")
    fix_avg = tool_use("t3", "edit_file", path="cart.py",
                       old="    return sum(prices) / len(prices)",
                       new="    if not prices:\n        return 0\n    return sum(prices) / len(prices)")
    return [
        NS(stop_reason="tool_use", content=[tool_use("t1", "run_command", command="pytest -q")]),
        NS(stop_reason="tool_use", content=[fix_total, fix_avg]),  # paralel çağrı
        NS(stop_reason="tool_use", content=[tool_use("t4", "run_command", command="pytest -q")]),
        NS(stop_reason="tool_use", content=[tool_use("t5", "finish", status="fixed",
                                                      summary="Fixed discount and empty cart.")]),
    ]

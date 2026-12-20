"""In-memory HTTP fixture for browser tests, never starts real providers."""
import json
import time
from chatroom.engine import Rooms
from chatroom.providers import Reserved
from chatroom.server import Server


class Fake:
    status = "ready"

    def __init__(self, label, model_id, effort="", opts=None):
        self.label = label
        self.model_id = model_id
        self.effort = effort
        self._options = opts or []

    @property
    def model(self):
        return f"{self.model_id} · {self.effort}" if self.effort else self.model_id

    def options(self):
        return [dict(o, efforts=list(o["efforts"])) if "efforts" in o else dict(o) for o in self._options]

    def configure(self, model_id, effort=""):
        choice = next((o for o in self._options if o["id"] == model_id), None)
        if not choice:
            raise ValueError("不支持的模型")
        efforts = choice.get("efforts")
        if efforts:
            fallback = "high" if "high" in efforts else efforts[0]
            if not effort:
                chosen = self.effort if self.effort in efforts else fallback
            elif effort in efforts:
                chosen = effort
            elif model_id != self.model_id and effort == self.effort:
                chosen = fallback
            else:
                raise ValueError("不支持的推理强度")
            self.effort = chosen
        elif effort:
            raise ValueError("无需单独设置推理强度")
        self.model_id = model_id

    def ask(self, prompt, cancel, model=None, effort=None):
        if cancel.event.wait(.7):
            raise RuntimeError("cancelled")
        if "只返回一个JSON对象" in prompt:
            return json.dumps(dict(proposal="采用方案一", reason="实测收益更高", next="复核数据",
                                   open="", shared="同意", quote="实测收益更高", vote="A"))
        return "**测试回复**\n\n已收到问题。\n\n<img src=x onerror=alert(1)>"


if __name__ == "__main__":
    from chatroom import desktop
    desktop.choices = lambda: {"GPT":[{"id":"mock-codex","title":"模拟原会话"}],
                               "Gemini":[], "notice":""}
    desktop.ask = lambda *args:"模拟回执"
    gpt_opts = [
        {"id":"gpt-6.3-astra","label":"GPT-6.3-Astra","efforts":["low","medium","high","xhigh"]},
        {"id":"gpt-6.2-sol","label":"GPT-6.2-Sol","efforts":["low","medium","high"]},
    ]
    gem_opts = [
        {"id":"gemini-4-neon-high","label":"Gemini Neon (High)"},
        {"id":"gemini-helium-medium","label":"Gemini Helium (Medium)"},
    ]
    rooms = Rooms(":memory:", {"GPT":Fake("Codex", "gpt-6.3-astra", "high", gpt_opts),
                               "Gemini":Fake("Antigravity", "gemini-4-neon-high", "", gem_opts),
                               "Claude":Reserved("Claude Code"), "DSH":Reserved("DSH")})
    with Server(rooms) as server:
        print(server.url, flush=True)
        while time.monotonic() - server.last < 15:
            server.handle_request()
    rooms.close()

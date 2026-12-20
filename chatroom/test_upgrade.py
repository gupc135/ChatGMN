"""No network or application windows in these tests."""
import unittest
import os
from pathlib import Path
import subprocess
from unittest.mock import patch
from threading import Event, Thread
from types import SimpleNamespace
import http.client
import json
from tempfile import TemporaryDirectory
from . import __main__ as launcher
from . import desktop, providers
from .engine import Rooms
from .server import Server
from .test_rooms import Fake
import time


@unittest.skipUnless(os.name=="nt","Windows UI Automation adapter")
class BridgeGuards(unittest.TestCase):
    def test_real_draft_and_delayed_echo(self):
        net = Path(os.environ["WINDIR"])/"Microsoft.NET/Framework64/v4.0.30319"
        root = Path(__file__).parent
        program = root/"dev/BridgeProbe.exe"
        refs = [net/"WPF"/(name+".dll") for name in ("UIAutomationClient","UIAutomationTypes","WindowsBase")]
        subprocess.run([str(net/"csc.exe"),"/nologo","/codepage:65001","/main:BridgeChecks",
                        "/out:"+str(program),"/reference:System.Web.Extensions.dll",
                        *("/reference:"+str(lib) for lib in refs),
                        str(root/"windows/AntigravityBridge.cs"),str(root/"dev/BridgeChecks.cs")],
                       check=True,timeout=30)
        subprocess.run([str(program)],check=True,timeout=10)


class Upgrade(unittest.TestCase):
    def setUp(self):
        self.gpt = Fake(lambda *_: "先保留原始数据")
        self.gem = Fake(lambda *_: "独立测量")
        self.rooms = Rooms(":memory:", {"GPT":self.gpt,"Gemini":self.gem})
        self.addCleanup(self.rooms.close)

    def send(self, body="继续", **params):
        mid=self.rooms.send(1,body,**params)
        for i in range(300):
            if not self.rooms.state()["job"]:
                return mid
            time.sleep(.01)
        self.fail("timeout")

    def test_user_controls(self):
        self.send(target="GPT")
        qid=self.send("代价如何？",target="GPT",reply=2,challenge=True)
        q=self.rooms.state()["issues"][0]
        self.assertEqual((q["response"],q["status"]),(4,"待确认"))
        self.assertIn("代价如何",self.gpt.calls[-1])
        for action,status in [("close","用户结束"),("reopen","待回应"),("keep","保留分歧"),("accept","用户采纳回应")]:
            self.rooms.decision(1,qid,action)
            self.assertEqual(self.rooms.state()["issues"][0]["status"],status)
        with self.assertRaises(ValueError):
            self.rooms.decision(self.rooms.create("另一房间"),qid,"close")
        with self.assertRaises(ValueError):
            self.rooms.send(1,"test",target="Gemini",reply=2,challenge=True)

    def debate(self,confirmation,limit=5,quote="原始数据"):
        self.send(target="GPT")
        answers=iter(["@GPT 【质疑】「"+quote+"」如何复核？",confirmation,confirmation])
        self.gem.answer=lambda *_:next(answers)
        self.send(limit=limit)
        return self.rooms.state()["issues"]

    def test_two_exchanges_only(self):
        q=self.debate("【追问】还有哪些条件？")[0]
        self.assertEqual((q["status"],q["exchanges"]),("保留分歧",2))
        self.assertEqual(len(self.gem.calls),3)

    def test_recognition(self):
        q=self.debate("【认可】已解释清楚")[0]
        self.assertEqual((q["source"],q["status"],q["exchanges"]),(2,"发起方已认可",1))
        self.assertTrue(q["decision"])

    def test_skip_is_not_recognition(self):
        q=self.debate("【跳过】")[0]
        self.assertEqual(q["status"],"保留分歧")
        self.assertEqual(len(self.gem.calls),2)

    def test_no_make_believe_quotes(self):
        self.assertEqual(self.debate("【认可】",quote="这句不存在"),[])
        self.assertEqual(len(self.gpt.calls),2)

    def test_cap_is_not_recognition(self):
        self.assertEqual(self.debate("【认可】",limit=2)[0]["status"],"保留分歧")

    def test_closed_branch_stays_closed(self):
        self.send(target="GPT")
        start,done=Event(),Event()
        def answer(*_):
            start.set()
            done.wait(2)
            return "【回应】已处理"
        self.gpt.answer=answer
        mid=self.rooms.send(1,"请解释",target="GPT",reply=2,challenge=True)
        self.assertTrue(start.wait(1))
        self.rooms.decision(1,mid,"close")
        job=self.rooms.jobs[1]
        done.set()
        job.thread.join(2)
        self.assertEqual(self.rooms.state()["issues"][0]["status"],"用户结束")

    def test_desktop_binding(self):
        with patch.object(desktop,"choices",return_value={"GPT":[dict(id="uuid",title="测试")]}):
            self.rooms.bind(1,{"GPT":"uuid"})
            with self.assertRaises(ValueError):
                self.rooms.bind(self.rooms.create("其他"),{"GPT":"uuid"})
        with self.assertRaises(ValueError):
            self.rooms.send(1,"旧窗口")
        with patch.object(desktop,"ask",side_effect=RuntimeError("原会话离线")):
            self.send(target="GPT",sessions={"GPT":"uuid"})
        self.assertFalse(self.gpt.calls)
        self.assertIn("原会话离线",str(self.rooms.state()["messages"]))
        self.rooms.bind(1,{})
        self.send(target="GPT")
        self.assertEqual(len(self.gpt.calls),1)

    def test_receipt_isolation(self):
        r=desktop.Receipt("marker")
        def event(kind,turn):
            return r.feed(dict(type="event_msg",payload=dict(type=kind,turn_id=turn,last_agent_message="ok")))
        event("task_started","t1")
        self.assertIsNone(event("task_complete","t1"))
        event("task_started","t2")
        r.feed(dict(type="response_item",payload=dict(role="user",content=[{"text":"marker"}])))
        self.assertIsNone(event("task_complete","t3"))
        self.assertEqual(event("task_complete","t2"),"ok")
        self.assertEqual(desktop.extract("前文 hyBEGIN正文hyEND 后文","hy"),"正文")
        for bad in ("hyBEGIN正文","hyENDhyBEGIN","hyBEGINhyBEGINhyEND","otherBEGIN正文otherEND"):
            with self.assertRaises(RuntimeError):
                desktop.extract(bad,"hy")


class LauncherTests(unittest.TestCase):
    def test_show_prefers_native_exe(self):
        host = launcher.DATA.parents[1] / "ChatGMN.exe"
        if not host.is_file():
            self.skipTest("ChatGMN.exe not built")
        written = bytearray()
        class FakeStdin:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def write(self, data): written.extend(data); return len(data)
        server = SimpleNamespace(url="http://127.0.0.1:43210/#tok", last=0.0)
        with patch.object(launcher.subprocess, "Popen", return_value=SimpleNamespace(stdin=FakeStdin())) as popen:
            launcher.show(server, edge_only=False)
        popen.assert_called_once_with([str(host), "--window"], cwd=launcher.DATA.parents[1], stdin=subprocess.PIPE)
        self.assertEqual(bytes(written), b"http://127.0.0.1:43210/#tok\n")

    def test_show_edge_only_skips_native_exe(self):
        server = SimpleNamespace(url="http://127.0.0.1:43210/#tok", last=0.0)
        with patch.object(launcher.subprocess, "Popen") as popen, \
             patch.object(launcher, "Thread") as thread, \
             patch.object(launcher.webbrowser, "open") as browser_open, \
             patch.object(launcher.window_icon, "windows", return_value=set()):
            launcher.show(server, edge_only=True)
        if popen.called:
            args = popen.call_args[0][0]
            self.assertNotIn("--window", args)
            self.assertTrue(args[0].lower().endswith("msedge.exe"))
            self.assertIn("--app=" + server.url, args)
            thread.assert_called_once()
        else:
            browser_open.assert_called_once_with(server.url)

    @unittest.skipUnless(os.name == "nt", "Windows native launcher")
    def test_invalid_cli_arg_returns_2(self):
        host = launcher.DATA.parents[1] / "ChatGMN.exe"
        if not host.is_file():
            self.skipTest("ChatGMN.exe not built")
        proc = subprocess.run([str(host), "--invalid"], capture_output=True, timeout=5)
        self.assertEqual(proc.returncode, 2)


class ConfigurableFake:
    status = "ready"

    def __init__(self, label, model_id, effort="", opts=None):
        self.label = label
        self.model_id = model_id
        self.effort = effort
        self._options = opts or []
        self.calls = []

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
        self.calls.append((model, effort))
        return "收到"


class ModelSelectionTests(unittest.TestCase):
    def _make_agents(self):
        gpt_opts = [
            {"id": "gpt-a", "label": "GPT A", "efforts": ["low", "high", "persistent"]},
            {"id": "gpt-b", "label": "GPT B", "efforts": ["low", "medium", "high"]},
        ]
        gem_opts = [
            {"id": "gemini-4-neon-high", "label": "Gemini Neon (High)"},
            {"id": "gemini-helium-low", "label": "Gemini Helium (Low)"},
        ]
        return {
            "GPT": ConfigurableFake("Codex", "gpt-a", "persistent", gpt_opts),
            "Gemini": ConfigurableFake("Antigravity", "gemini-4-neon-high", "", gem_opts),
        }

    def test_set_model_and_persistence(self):
        with TemporaryDirectory() as tmp:
            db = Path(tmp) / "rooms.sqlite3"
            agents = self._make_agents()
            rooms = Rooms(db, agents)
            res_gpt = rooms.set_model("GPT", "gpt-b", "medium")
            self.assertEqual(res_gpt["model"], "gpt-b · medium")
            res_gem = rooms.set_model("Gemini", "gemini-helium-low", "")
            self.assertEqual(res_gem["model"], "gemini-helium-low")
            rooms.send(1, "@all 测试", limit=1)
            for _ in range(300):
                if not rooms.state()["job"]:
                    break
                time.sleep(.01)
            self.assertEqual(agents["GPT"].calls, [("gpt-b", "medium")])
            self.assertEqual(agents["Gemini"].calls, [("gemini-helium-low", "")])
            tags = {m["author"]: m["tag"] for m in rooms.state()["messages"]}
            self.assertIn("gpt-b · medium", tags["GPT"])
            self.assertIn("gemini-helium-low", tags["Gemini"])
            rooms.close()

            agents2 = self._make_agents()
            rooms2 = Rooms(db, agents2)
            try:
                by_name = {a["name"]: a for a in rooms2.state()["agents"]}
                self.assertEqual((by_name["GPT"]["model_id"], by_name["GPT"]["effort"]), ("gpt-b", "medium"))
                self.assertEqual(by_name["Gemini"]["model_id"], "gemini-helium-low")
            finally:
                rooms2.close()

    def test_effort_fallback_and_validation(self):
        agents = self._make_agents()
        rooms = Rooms(":memory:", agents)
        self.addCleanup(rooms.close)
        res = rooms.set_model("GPT", "gpt-b", "persistent")
        self.assertEqual((res["model_id"], res["effort"]), ("gpt-b", "high"))
        with self.assertRaises(ValueError):
            rooms.set_model("GPT", "nonexistent", "high")
        with self.assertRaises(ValueError):
            rooms.set_model("GPT", "gpt-b", "bogus")
        with self.assertRaises(ValueError):
            rooms.set_model("Gemini", "gemini-helium-low", "high")
        with Server(rooms) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                conn = http.client.HTTPConnection(server.host, timeout=2)
                try:
                    conn.request("POST", "/api/model",
                                 body=json.dumps({"name": "GPT", "model": "bad", "effort": "high"}),
                                 headers={"Content-Type": "application/json", "X-Room-Token": server.token})
                    self.assertEqual(conn.getresponse().status, 400)
                finally:
                    conn.close()
            finally:
                server.shutdown()
                thread.join()

    def test_desktop_binding_hides_options(self):
        agents = self._make_agents()
        rooms = Rooms(":memory:", agents)
        self.addCleanup(rooms.close)
        with patch.object(desktop, "choices", return_value={"GPT": [dict(id="uuid", title="原窗口")]}):
            rooms.bind(1, {"GPT": "uuid"})
        by_name = {a["name"]: a for a in rooms.state()["agents"]}
        self.assertEqual(by_name["GPT"]["options"], [])
        self.assertTrue(by_name["GPT"]["model"].startswith("桌面 · "))
        self.assertTrue(len(by_name["Gemini"]["options"]) > 0)

    def test_load_codex_models_filters_list(self):
        with TemporaryDirectory() as tmp:
            cache = Path(tmp) / "models_cache.json"
            cache.write_text(json.dumps({
                "models": [
                    {"slug": "gpt-6.3-astra", "display_name": "GPT-6.3-Astra", "visibility": "list",
                     "supported_reasoning_levels": [{"effort": "low"}, {"effort": "high"}]},
                    {"slug": "gpt-hidden", "display_name": "Hidden", "visibility": "hide",
                     "supported_reasoning_levels": [{"effort": "low"}]},
                ]
            }), encoding="utf-8")
            with patch.dict(os.environ, {"CODEX_HOME": tmp}):
                loaded = providers._load_codex_models()
        self.assertEqual([x["id"] for x in loaded], ["gpt-6.3-astra"])
        self.assertEqual(loaded[0]["efforts"], ["low", "high"])

    def test_parse_agy_models_filters_gemini(self):
        sample = "\n".join([
            "Fetching available models...",
            "gemini-4-neon-high\tGemini Neon (High)",
            "gemini-helium-medium\tGemini Helium (Medium)",
            "claude-opus-5-5-high\tClaude Opus 5.5 (High)",
            "gemini-4-neon-high\tDuplicate",
        ])
        parsed = providers._parse_agy_models(sample)
        self.assertEqual([x["id"] for x in parsed], ["gemini-4-neon-high", "gemini-helium-medium"])

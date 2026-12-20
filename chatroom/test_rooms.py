"""Local regression tests for routing, lifecycle and the HTTP boundary."""
import http.client
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, Event, Thread
import time
import unittest

from .engine import Rooms
from .providers import Reserved
from .server import Server


class Fake:
    status, label, model = "ready", "test", "local"

    def __init__(self, answer):
        self.answer = answer
        self.calls = []

    def ask(self, prompt, cancel):
        self.calls.append(prompt)
        return self.answer(prompt, cancel)


class ChatTests(unittest.TestCase):
    def setUp(self):
        self.gpt = Fake(lambda *_: "@Gemini 请接力")
        self.gem = Fake(lambda *_: "@GPT 已接力")
        self.agents = dict(GPT=self.gpt, Gemini=self.gem, Claude=Reserved("Claude"), DSH=Reserved("DSH"))
        self.rooms = Rooms(":memory:", self.agents)
        self.addCleanup(self.rooms.close)

    def wait(self, rid=1):
        end = time.monotonic() + 4
        while self.rooms.state(rid)["job"]:
            if time.monotonic() >= end:
                self.fail("job did not finish")
            time.sleep(.01)
        return self.rooms.state(rid)["messages"]

    def test_limit_and_replies(self):
        self.rooms.send(1, "@all 接力", limit=3)
        rows = self.wait()
        self.assertEqual((len(self.gpt.calls), len(self.gem.calls)), (3, 3))
        self.assertEqual(rows[-1]["author"], "系统")
        for row in rows[3:-1]:
            self.assertNotEqual(rows[row["reply"]-1]["author"], row["author"])

    def test_direct_and_reserved(self):
        self.rooms.send(1, "@gpt 问题中出现 @Gemini\n\n--- 附件 · x ---\n@all")
        self.wait()
        self.assertEqual((len(self.gpt.calls), len(self.gem.calls)), (1, 0))
        for name in ("Claude", "DSH", "Nobody"):
            with self.assertRaises(ValueError):
                self.rooms.send(1, f"@{name} test")
        with self.assertRaises(ValueError):
            self.rooms.send(1, "@GPT 一人", mode="round")

    def test_isolation(self):
        mid = self.rooms.send(1, "仅房间一可见", target="GPT")
        self.wait()
        rid = self.rooms.create("另一个房间")
        with self.assertRaises(ValueError):
            self.rooms.send(rid, "跨房间引用", reply=mid)
        self.rooms.send(rid, "另一个话题", target="Gemini")
        self.wait(rid)
        self.assertNotIn("仅房间一可见", self.gem.calls[0])

    def test_parallel_and_early_agreement(self):
        barrier = Barrier(2)
        def decision(prompt, cancel):
            barrier.wait(timeout=2)
            return json.dumps(dict(proposal="确定采用第一方案", reason="实测结果符合预期",
                                   quote="实测结果符合预期", shared="", open="", next="复核", vote="A"))
        self.gpt.answer = self.gem.answer = decision
        self.rooms.send(1, "二选一", mode="round")
        rows = self.wait()
        self.assertEqual(len(rows), 6)
        self.assertIn("已达成共识", rows[-1]["body"])
        self.assertNotIn("实测结果符合预期", self.gpt.calls[0])
        self.assertIn("实测结果符合预期", self.gpt.calls[1])
        self.assertNotIn("discussion.md", rows[-1]["body"])

    def test_interruption_waits_for_replies(self):
        started, release = Event(), Event()
        def hold(prompt, cancel):
            started.set()
            release.wait(2)
            return "@Gemini 这是延迟回复"
        self.gpt.answer = hold
        self.rooms.send(1, "初始", limit=5)
        self.assertTrue(started.wait(2))
        self.rooms.send(1, "@Gemini 插话问题")
        with self.assertRaises(ValueError):
            self.rooms.send(1, "再插话")
        release.set()
        self.wait()
        self.assertEqual(len(self.gpt.calls), 1)
        self.assertEqual(len(self.gem.calls), 2)
        self.assertIn("这是延迟回复", self.gem.calls[-1])
        self.assertEqual(self.gem.calls[-1].count("插话问题"), 1)

    def test_cancel_drops_pending(self):
        started = Event()
        def hold(prompt, cancel):
            started.set()
            cancel.event.wait(2)
            return "不应出现"
        self.gpt.answer = hold
        self.rooms.send(1, "@GPT 初始")
        self.assertTrue(started.wait(2))
        self.rooms.send(1, "@Gemini 等待")
        self.rooms.stop(1)
        rows = self.wait()
        self.assertEqual(len(self.gem.calls), 0)
        self.assertNotIn("不应出现", str(rows))
        self.assertIn("已停止", rows[-1]["body"])

    def test_failure_preserves_partner(self):
        def fail(*_):
            raise RuntimeError("模拟失败")
        self.gpt.answer = fail
        self.rooms.send(1, "失败测试", mode="round")
        rows = self.wait()
        self.assertIn("模拟失败", str(rows))
        self.assertEqual(sorted(m["author"] for m in rows), ["Gemini","我","系统"])

    def test_storage_and_recovery(self):
        with TemporaryDirectory() as path:
            db = Path(path) / "test.db"
            r = Rooms(db, self.agents)
            with r.db:
                r.log(1, "我", "保留记录")
                r.db.execute("UPDATE rooms SET active=1 WHERE id=1")
            r.close()
            r = Rooms(db, self.agents)
            try:
                state = r.state()
                self.assertFalse(state["rooms"][0]["active"])
                self.assertIn("保留记录", str(state))
                self.assertIn("未自动重发", str(state))
                self.assertFalse(self.gpt.calls or self.gem.calls)
            finally:
                r.close()

    def test_http_boundaries(self):
        with Server(self.rooms) as server:
            thread=Thread(target=server.serve_forever, daemon=True)
            thread.start()
            def status(path="/api/state", **headers):
                conn=http.client.HTTPConnection(server.host, timeout=2)
                try:
                    conn.request("GET", path, headers=headers)
                    return conn.getresponse().status
                finally:
                    conn.close()
            try:
                token={"X-Room-Token":server.token}
                self.assertEqual(status(),403)
                self.assertEqual(status(Host="invalid.local",**token),403)
                self.assertEqual(status(Origin="http://elsewhere.test",**token),403)
                self.assertEqual(status(**token),200)
                self.assertEqual(status("/favicon.ico"),200)
                self.assertEqual(status("/../roundtable.py",**token),404)
            finally:
                server.shutdown()
                thread.join()

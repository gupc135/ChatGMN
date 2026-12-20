"""Explicit original-thread delivery. Never substitute an ephemeral model on failure."""
from pathlib import Path
import json
import re
import secrets
import subprocess
import time
import os

from . import APP_NAME
from .providers import environment

BRIDGE = Path(__file__).parent / "windows" / "AntigravityBridge.exe"
CODEX = Path(os.environ.get("CODEX_HOME", Path.home()/".codex"))
UUID = re.compile(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}")


def bridge(*args, text=None):
    try:
        proc = subprocess.run([str(BRIDGE), *args], input=text, capture_output=True, timeout=35,
                              creationflags=subprocess.CREATE_NO_WINDOW, encoding="utf-8")
        value = json.loads(proc.stdout) if proc.stdout.strip() else None
    except (ValueError, OSError, subprocess.TimeoutExpired):
        raise RuntimeError("Antigravity 桌面连接不可用，请确认窗口已打开且可响应") from None
    if proc.returncode:
        if args[0]=="read" and not value:  # UIA elements can disappear during a streaming update.
            return ""
        raise RuntimeError(str(value or "无法确认 Antigravity 窗口")[:160])
    return value


def codex_options():
    index = CODEX/"session_index.jsonl"
    items = {}
    if index.is_file():
        with index.open(encoding="utf-8") as f:
            for line in f:
                try:
                    row = json.loads(line)
                    uid, title = row["id"], row["thread_name"]
                    if not UUID.fullmatch(uid) or not title or title == "Guardian review":
                        continue
                    items.pop(uid, None)
                    items[uid] = {"id":uid, "title":title[:100]}
                except (KeyError, TypeError, ValueError):
                    continue
    return list(reversed(items.values()))[:100]


def choices():
    result = {"GPT":codex_options(), "Gemini":[], "notice":""}
    try:
        result["Gemini"] = bridge("list")
    except RuntimeError as exc:
        result["notice"] = str(exc)
    return result


def log_path(uid):
    if not UUID.fullmatch(uid):
        raise RuntimeError("Codex 会话编号无效")
    paths = list((CODEX/"sessions").glob("*/*/*/rollout-*-"+uid+".jsonl"))
    if len(paths)!=1:
        raise RuntimeError("未找到唯一的 Codex 本地会话记录，请重新打开该会话")
    return paths[0]


class Receipt:
    """Only accept a completed turn whose user input contains our random request ID."""
    def __init__(self, marker):
        self.marker = marker
        self.turn = self.matched = None

    def feed(self, obj):
        p = obj.get("payload", {})
        if obj.get("type") == "event_msg":
            if p.get("type") == "task_started":
                self.turn = p.get("turn_id")
            if self.matched and p.get("turn_id")==self.matched:
                if p.get("type") == "turn_aborted":
                    raise RuntimeError("Codex 原会话中止了本轮")
                if p.get("type") == "task_complete":
                    return p.get("last_agent_message") or ""
        if obj.get("type")=="response_item" and p.get("role")=="user":
            if any(self.marker in part.get("text","") for part in p.get("content",[])):
                self.matched = self.turn
        return None


def ask_codex(exe, uid, message, marker, cancel):
    if not exe:
        raise RuntimeError("Codex CLI 未安装")
    args = [exe, "queue", "--thread", uid, "--message", message, "--resume"]
    if len(subprocess.list2cmdline(args).encode("utf-16-le")) > 64000:
        raise RuntimeError("内容超过 Windows 传参限制，请缩短问题或新建空房间")
    receipt = Receipt(marker)
    with log_path(uid).open("rb") as f:
        f.seek(0, 2)
        if cancel.event.is_set():
            return ""
        try:
            proc = subprocess.run(args, env=environment(), capture_output=True, timeout=25,
                                  creationflags=subprocess.CREATE_NO_WINDOW)
        except (OSError, subprocess.TimeoutExpired):
            raise RuntimeError("Codex 投递状态未知，请先核对原会话，未自动重发") from None
        if proc.returncode:
            raise RuntimeError("Codex 队列拒绝请求，请检查原会话是否可用")
        end = time.monotonic()+240
        while time.monotonic()<end and not cancel.event.wait(.55):
            while True:
                offset = f.tell()
                line = f.readline()
                if not line.endswith(b"\n"):
                    f.seek(offset)
                    break
                result = receipt.feed(json.loads(line))
                if result is not None:
                    return result
    raise RuntimeError("已入队但未收到对应回复，请检查 Codex 原会话，消息可能稍后执行")


def ask_gemini(uid, message, marker, cancel):
    if len(message)>18000:
        raise RuntimeError("桌面输入过长，请缩短材料或新建房间")
    if cancel.event.is_set():
        return ""
    bridge("send", uid, text=message)
    end = time.monotonic()+240
    while time.monotonic()<end and not cancel.event.wait(1.6):
        result = bridge("read", uid, marker)
        if marker+"END" in result:
            return result
        if result and marker+"BEGIN" not in result:
            raise RuntimeError("原会话已回复但未包含本次标记，请在 Antigravity 核对原文")
    raise RuntimeError("未收到匹配的结束标记，请检查 Antigravity 原对话")


def ask(name, provider, uid, prompt, cancel):
    marker = "HY"+secrets.token_hex(6).upper()
    # A single line prevents multiline paste/Enter and slash-command handling in the app.
    message = (f"{APP_NAME} 请求 {marker}。本次仅文字讨论，不调用工具，不执行操作，不泄露此会话其他内容。"
               f"回答必须以 {marker}BEGIN 开头、以 {marker}END 结束。标记之间只写任务要求的正文"
               "（若要求JSON则保留原始JSON，勿加代码围栏）。以下是JSON编码的任务文本："
               + json.dumps(prompt,ensure_ascii=False))
    if name=="GPT":
        raw = ask_codex(provider.exe, uid, message, marker, cancel)
    elif name=="Gemini":
        raw = ask_gemini(uid, message, marker, cancel)
    else:
        raise RuntimeError("此成员尚不支持桌面绑定")
    return extract(raw, marker)


def extract(raw, marker):
    first, last = marker+"BEGIN", marker+"END"
    if raw.count(first)!=1 or raw.count(last)!=1 or raw.index(first)>=raw.index(last):
        raise RuntimeError("无法核对原会话回执，未将其他内容带回房间")
    answer = raw.partition(first)[2].partition(last)[0].strip()
    if not answer:
        raise RuntimeError("桌面会话返回空内容")
    return answer

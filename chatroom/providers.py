"""Provider boundary. Only these adapters start CLI processes."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import subprocess
from threading import Event, Lock, Thread
from typing import Protocol

import roundtable as rt


GEMINI_DEFAULT_MODELS = [
    {"id": "gemini-4-neon-high", "label": "Gemini Neon (High)"},
    {"id": "gemini-4-neon-xhigh", "label": "Gemini Neon (XHigh)"},
    {"id": "gemini-4-neon-medium", "label": "Gemini Neon (Medium)"},
    {"id": "gemini-4-neon-low", "label": "Gemini Neon (Low)"},
    {"id": "gemini-4-carbon-medium", "label": "Gemini Carbon (Medium)"},
    {"id": "gemini-4-carbon-high", "label": "Gemini Carbon (High)"},
    {"id": "gemini-4-carbon-low", "label": "Gemini Carbon (Low)"},
    {"id": "gemini-helium-high", "label": "Gemini Helium (High)"},
    {"id": "gemini-helium-xhigh", "label": "Gemini Helium (XHigh)"},
    {"id": "gemini-helium-medium", "label": "Gemini Helium (Medium)"},
    {"id": "gemini-helium-low", "label": "Gemini Helium (Low)"},
    {"id": "gemini-4-hydrogen-high", "label": "Gemini Hydrogen (High)"},
    {"id": "gemini-4-hydrogen-xhigh", "label": "Gemini Hydrogen (XHigh)"},
    {"id": "gemini-4-hydrogen-medium", "label": "Gemini Hydrogen (Medium)"},
    {"id": "gemini-4-hydrogen-low", "label": "Gemini Hydrogen (Low)"},
    {"id": "gemini-pro-orchestrator-neon", "label": "Orchestrator (Neon)"},
    {"id": "gemini-pro-orchestrator", "label": "Orchestrator (Carbon)"},
]


def _default_gpt_options():
    return [{"id": rt.MODELS["GPT"], "label": rt.MODELS["GPT"], "efforts": list(rt.EFFORTS)}]


def _load_codex_models():
    cache = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")) / "models_cache.json"
    items = []
    seen = set()
    try:
        raw = json.loads(cache.read_text("utf-8"))
        models = raw.get("models", raw) if isinstance(raw, dict) else raw
        if isinstance(models, list):
            for entry in models:
                if not isinstance(entry, dict) or entry.get("visibility") != "list":
                    continue
                slug = entry.get("slug")
                if not isinstance(slug, str) or not slug or slug in seen:
                    continue
                seen.add(slug)
                label = entry.get("display_name")
                label = label if isinstance(label, str) and label else slug
                levels = entry.get("supported_reasoning_levels")
                efforts = []
                if isinstance(levels, list):
                    for lv in levels:
                        val = lv.get("effort") if isinstance(lv, dict) else lv
                        if isinstance(val, str) and val and val not in efforts:
                            efforts.append(val)
                items.append({"id": slug, "label": label, "efforts": efforts or list(rt.EFFORTS)})
    except (OSError, ValueError, TypeError):
        return _default_gpt_options()
    if not items:
        return _default_gpt_options()
    default_id = rt.MODELS["GPT"]
    if default_id not in seen:
        items.insert(0, {"id": default_id, "label": default_id, "efforts": list(rt.EFFORTS)})
    return items


def _parse_agy_models(text):
    items = []
    seen = set()
    for line in (text or "").splitlines():
        if "\t" not in line:
            continue
        mid, _, label = line.partition("\t")
        mid = mid.strip()
        label = label.strip() or mid
        if not mid.startswith("gemini-") or mid in seen:
            continue
        seen.add(mid)
        items.append({"id": mid, "label": label})
    if items and rt.MODELS["Gemini"] not in seen:
        fallback = next((x for x in GEMINI_DEFAULT_MODELS if x["id"] == rt.MODELS["Gemini"]),
                        {"id": rt.MODELS["Gemini"], "label": rt.MODELS["Gemini"]})
        items.insert(0, dict(fallback))
    return items


class Cancel:
    def __init__(self):
        self.event = Event()
        self.lock = Lock()
        self.children = set()

    @contextmanager
    def track(self, process):
        with self.lock:
            self.children.add(process)
            if self.event.is_set():
                process.kill()
        try:
            yield
        finally:
            with self.lock:
                self.children.discard(process)

    def stop(self):
        with self.lock:
            self.event.set()
            for process in self.children:
                if process.poll() is None:
                    process.kill()


class Provider(Protocol):
    label: str
    model: str
    status: str  # ready / missing / reserved

    def ask(self, prompt: str, cancel: Cancel) -> str: ...


class Reserved:
    status, model = "reserved", ""

    def __init__(self, label):
        self.label = label

    def ask(self, prompt, cancel):
        raise RuntimeError(f"{self.label} 尚未接入")


def environment():
    env = os.environ.copy()
    for key in ("OPENAI_API_KEY", "CODEX_API_KEY", "OPENAI_BASE_URL", "GEMINI_API_KEY",
                "GOOGLE_API_KEY", "GOOGLE_GENAI_USE_VERTEXAI", "CODEX_THREAD_ID"):
        env.pop(key, None)
    return env


class GPT:
    label = "Codex"

    def __init__(self):
        self._lock = Lock()
        self.model_id = rt.MODELS["GPT"]
        self.effort = rt.GPT_EFFORT
        self._options = _load_codex_models()
        self.exe = rt.find_codex()
        self.status = "ready" if self.exe and self.exe.lower().endswith(".exe") else "missing"

    @property
    def model(self):
        with self._lock:
            return f"{self.model_id} · {self.effort}"

    def options(self):
        with self._lock:
            return [dict(item, efforts=list(item["efforts"])) for item in self._options]

    def configure(self, model_id, effort=None):
        with self._lock:
            if not isinstance(model_id, str):
                raise ValueError("不支持的 GPT 模型")
            choice = next((item for item in self._options if item["id"] == model_id), None)
            if not choice:
                raise ValueError("不支持的 GPT 模型")
            efforts = choice["efforts"]
            fallback = "high" if "high" in efforts else efforts[0]
            if effort is None or effort == "":
                chosen = self.effort if self.effort in efforts else fallback
            elif isinstance(effort, str) and effort in efforts:
                chosen = effort
            elif model_id != self.model_id and effort == self.effort:
                chosen = fallback
            else:
                raise ValueError("不支持的推理强度")
            self.model_id = model_id
            self.effort = chosen

    def ask(self, prompt, cancel, model=None, effort=None):
        def run(args, env, data=None):
            with subprocess.Popen(args, cwd=rt.ROOT, env=env, creationflags=subprocess.CREATE_NO_WINDOW,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
                with cancel.track(proc):
                    try:
                        out, err = proc.communicate(data, timeout=240 if data else 20)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.communicate()
                        raise RuntimeError("Codex 请求超时") from None
                    if proc.returncode:
                        action = "登录检查" if data is None else "请求"
                        raise RuntimeError(f"Codex {action}失败（{proc.returncode}），请检查登录、网络和额度")
                    return out.decode("utf-8", "replace"), err.decode("utf-8", "replace")

        with self._lock:
            chosen_model = model or self.model_id
            chosen_effort = effort or self.effort
        env = environment()
        state = " ".join(run([self.exe, "login", "status"], env)).lower()
        if "logged in using chatgpt" not in state:
            raise RuntimeError("未确认 ChatGPT 登录，请先用 Codex 登录")
        if cancel.event.is_set():
            raise RuntimeError("已停止")
        return rt.ask_gpt(self.exe, env, prompt, chosen_model, "http", effort=chosen_effort, runner=run)[0]


class Gemini:
    label = "Antigravity"

    def __init__(self):
        self._lock = Lock()
        self.model_id = rt.MODELS["Gemini"]
        self.effort = ""
        self._options = [dict(x) for x in GEMINI_DEFAULT_MODELS]
        local = Path.home() / "AppData/Local/agy/bin/agy.exe"
        self.exe = str(local) if local.is_file() else shutil.which("agy.exe")
        self.status = "ready" if self.exe else "missing"
        if self.status == "ready":
            Thread(target=self._refresh_models, daemon=True).start()

    @property
    def model(self):
        with self._lock:
            return self.model_id

    def options(self):
        with self._lock:
            return [dict(item) for item in self._options]

    def _refresh_models(self):
        try:
            proc = subprocess.run(
                [self.exe, "models"],
                capture_output=True, timeout=15,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                env=environment(),
            )
            if proc.returncode != 0:
                return
            parsed = _parse_agy_models(proc.stdout.decode("utf-8", "replace"))
            if not parsed:
                return
            with self._lock:
                if all(item["id"] != self.model_id for item in parsed):
                    current = next((dict(x) for x in self._options if x["id"] == self.model_id),
                                   {"id": self.model_id, "label": self.model_id})
                    parsed.insert(0, current)
                self._options = parsed
        except (OSError, subprocess.SubprocessError, ValueError):
            return

    def configure(self, model_id, effort=""):
        with self._lock:
            if not isinstance(model_id, str) or not any(item["id"] == model_id for item in self._options):
                raise ValueError("不支持的 Gemini 模型")
            if effort:
                raise ValueError("Gemini 模型无需单独设置推理强度")
            self.model_id = model_id

    def ask(self, prompt, cancel, model=None, effort=None):
        with self._lock:
            chosen_model = model or self.model_id
        client = rt.Gemini(self.exe, environment(), chosen_model)
        try:
            client.start()
            with cancel.track(client.process):
                return client.ask(prompt)[0]
        except (RuntimeError, OSError):
            raise RuntimeError("Antigravity 未完成，请检查登录、网络、模型和额度") from None
        finally:
            client.close()


def registry() -> dict[str, Provider]:
    return {"GPT": GPT(), "Gemini": Gemini(), "Claude": Reserved("Claude Code"), "DSH": Reserved("DSH")}

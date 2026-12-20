"""Offline tests. No external CLI or account is used."""
import io
import json
from contextlib import redirect_stdout
from threading import Barrier
import unittest
from unittest.mock import patch

import roundtable as r
from verify import usage_totals
from consensus import outcome, parse, render, report


class ConsensusTests(unittest.TestCase):
    def example(self, **changes):
        turns = []
        for n in (1, 2):
            for name in r.SPEAKERS:
                row = dict(proposal="同意按时交付", reason=f"{name}给出依据", shared="达标",
                           vote="A" if n == 2 else "NO", open="", next="核验",
                           quote=("GPT给出依据" if name=="Gemini" else "Gemini给出依据") if n==2 else "")
                if n == 2 and name == "GPT":
                    row.update(changes)
                turns.append(dict(round=n, speaker=name, raw=json.dumps(row), decision=row,
                                  text=render(row), seconds=1.0))
        return dict(topic="验收", early_stop=True, rounds=3, turns=turns)

    def test_early_stop_and_resume(self):
        state = self.example()
        result = outcome(state, r.validate(state))
        self.assertTrue(result["early"])
        self.assertEqual(result["saved_calls"], 2)
        with patch.object(r,"clients",side_effect=AssertionError), redirect_stdout(io.StringIO()):
            r.run(None, state)
        state["early_stop"] = False
        self.assertIsNone(outcome(state, r.validate(state)))

    def test_no_premature_consensus(self):
        for change in (dict(open="仍有成本风险"),dict(vote="B"),dict(quote="并不存在的引用"),
                       dict(proposal="延期交付"),dict(quote="共同点 · 达标"),dict(vote="NO")):
            with self.subTest(change=change):
                state = self.example(**change)
                self.assertIsNone(outcome(state,r.validate(state)))
        for keep in (2,3):
            state = self.example()
            state["turns"] = state["turns"][:keep]
            self.assertIsNone(outcome(state,r.validate(state)))

    def test_report_preserves_dissent(self):
        state = self.example(open="仍缺失关键实测", vote="NO", proposal="先测后定")
        state["rounds"] = 2
        index = r.validate(state)
        result = outcome(state,index)
        self.assertFalse(result["agreed"])
        self.assertIn("仍缺失关键实测",report(state,index,result))
        self.assertIn("先测后定",report(state,index,result))

    def test_unstructured_fallback(self):
        state = self.example()
        turn = state["turns"][-1]
        turn.update(raw="格式错误",text="格式错误",decision=parse("格式错误"))
        self.assertIsNone(outcome(state,r.validate(state)))
        self.assertIsNone(parse('{"vote":"A"}'))
        turn["text"] = "已被修改"
        with self.assertRaises(ValueError):
            r.validate(state)


class DiscussionTests(unittest.TestCase):
    def simulate(self, state, fail=None):
        prompts = {s: [] for s in r.SPEAKERS}
        barrier = Barrier(2, timeout=3)
        first = len(state["turns"]) // 2 + 1
        partial = len(state["turns"]) % 2
        already_done = state["turns"][-1]["speaker"] if partial else None

        def respond(name, prompt):
            n = first + len(prompts[name])
            if already_done == name:
                n += 1
            prompts[name].append(prompt)
            if n != first or not partial:
                barrier.wait()
            if (n, name) == fail:
                raise RuntimeError("模拟失败")
            return f"{name}-answer-{n}", {}, {}

        class FakeGemini:
            def __init__(self, *args):
                self.warm = False

            def ask(self, prompt):
                result = respond("Gemini", prompt)
                self.warm = True
                return result

            def close(self):
                pass

        def gpt(exe, env, prompt, model, transport, effort):
            return respond("GPT", prompt)

        def ordered(folder, state):
            state["turns"].sort(key=lambda t: (t["round"], r.SPEAKERS.index(t["speaker"])))

        with (patch.object(r, "clients", return_value=(r.MODELS, {})),
              patch.object(r, "Gemini", FakeGemini), patch.object(r, "ask_gpt", gpt),
              patch.object(r, "save", ordered), redirect_stdout(io.StringIO())):
            r.run(None, state)
        return prompts

    def test_parallel_and_isolated(self):
        for rounds in range(1, 6):
            state = {"topic": "test", "turns": [], "rounds": rounds}
            prompts = self.simulate(state)
            self.assertEqual(len(state["turns"]), 2*rounds)
            for i, speaker in enumerate(r.SPEAKERS):
                other = r.SPEAKERS[1-i]
                for n, prompt in enumerate(prompts[speaker], 1):
                    self.assertNotIn(f"{other}-answer-{n}", prompt)
                    if n > 1:
                        self.assertIn(f"{other}-answer-{n-1}", prompt)
                        if speaker == "Gemini":
                            self.assertNotIn("题面", prompt)

    def test_recovery_from_either_failure(self):
        for speaker in r.SPEAKERS:
            state = {"topic": "test", "turns": []}
            with self.assertRaisesRegex(RuntimeError, "模拟失败"):
                self.simulate(state, fail=(2, speaker))
            self.assertEqual(len(state["turns"]), 3)
            prompts = self.simulate(state)
            self.assertEqual(sum(map(len, prompts.values())), 3)
            self.assertIn("test", prompts[speaker][0])
            self.assertEqual(len(r.validate(state)), 6)
            self.assertEqual(sum(map(len, self.simulate(state).values())), 0)

    def test_cumulative_and_reset(self):
        turns = [{"warm": warm, "usage": {"input_tokens": count}}
                 for warm, count in [(False, 18), (True, 21), (False, 19), (True, 23)]]
        self.assertEqual(usage_totals(turns)["input_tokens"], 44)
        self.assertEqual(usage_totals([{"usage": {"input_tokens": 7}}]*3)["input_tokens"], 21)

    def test_saved_runs(self):
        for path in (r.ROOT / "runs").glob("*/record.json"):
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(len(r.validate(data)), len(data["turns"]))

    def test_no_provider_override_in_default_mode(self):
        mock_event = '{"type":"item.completed","item":{"type":"agent_message","text":"ok"}}\n'
        mock_event += '{"type":"turn.completed"}'
        with patch.object(r, "invoke", return_value=(mock_event, "")) as call:
            for mode in ("default", "http"):
                r.ask_gpt("codex", {}, "test", "model", mode)
                args = call.call_args.args[0]
                self.assertEqual(r.HTTP[-1] in args, mode == "http")
                self.assertIn("read-only", args)
                self.assertNotIn("base_url", " ".join(args))

    def test_high_defaults_and_cli_arguments(self):
        with (patch.object(r.sys, "argv", ["roundtable.py", "--demo"]),
              patch.object(r.Path, "mkdir"), patch.object(r, "save"),
              patch.object(r, "run") as run, redirect_stdout(io.StringIO())):
            r.main()
        state = run.call_args.args[1]
        self.assertEqual(state["gpt_effort"], "high")
        self.assertEqual(state["models"], {"GPT":"gpt-6.3-astra","Gemini":"gemini-4-neon-high"})
        with patch.object(r.subprocess, "Popen") as popen, patch.object(r, "Thread"):
            r.Gemini("agy", {}, state["models"]["Gemini"]).start()
            args = popen.call_args.args[0]
            self.assertEqual(args[args.index("--model")+1], "gemini-4-neon-high")
        with patch.object(r, "invoke", side_effect=RuntimeError("offline")) as invoke:
            for level in ("high", "low"):
                with self.assertRaisesRegex(RuntimeError, "offline"):
                    r.ask_gpt("codex", {}, "test", state["models"]["GPT"], "http", level)
                args = invoke.call_args.args[0]
                self.assertIn(f'model_reasoning_effort="{level}"', args)
                self.assertEqual(args[args.index("-m")+1], "gpt-6.3-astra")

    def test_cli_file_and_model_selection(self):
        argv = ["roundtable.py", "--topic-file", str(r.ROOT / "README.md"),
                "--rounds", "2", "--gemini-model", "gemini-test", "--gpt-model", "gpt-test"]
        with (patch.object(r.sys, "argv", argv), patch.object(r.Path, "mkdir"),
              patch.object(r, "save"), patch.object(r, "run") as run, redirect_stdout(io.StringIO())):
            r.main()
            _, state, mode = run.call_args.args
            self.assertEqual(state["topic"], (r.ROOT / "README.md").read_text(encoding="utf-8").strip())
            self.assertEqual(state["rounds"], 2)
            self.assertEqual(state["models"], {"GPT": "gpt-test", "Gemini": "gemini-test"})
            self.assertEqual(mode, "http")

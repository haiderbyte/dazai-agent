import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dazai_agent.v050 import runtime as v050_runtime
from dazai_agent.v050.engine_runner import (
    DEFAULT_SUBAGENT_TOOLS,
    apply_selfcheck_to_answer,
    build_engine_runner,
    configure_engine,
    deliver_ready_message,
    filter_child_tools,
    resolve_tool_whitelist,
)
from dazai_agent.v050.runtime import DazaiRuntime, set_runtime
from dazai_agent.v050.subagents import SubAgentPool


class _FakeProc:
    def __init__(self, returncode: int, stdout: str = "", stderr: str = ""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


class _FakeChild:
    last = None

    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.tools = [
            {"type": "function", "function": {"name": "terminal"}},
            {"type": "function", "function": {"name": "web_search"}},
            {"type": "function", "function": {"name": "read_file"}},
            {"type": "function", "function": {"name": "write_file"}},
        ]
        self.valid_tool_names = ["terminal", "web_search", "read_file", "write_file"]
        self.closed = False
        self.queries = []
        _FakeChild.last = self

    def run_conversation(self, goal):
        self.queries.append(goal)
        callback = self.kwargs.get("tool_progress_callback")
        if callable(callback):
            callback("subagent.tool", "أقرأ الملفات")
        return {"final_response": f"نتيجة:{goal}", "completed": True}

    def close(self):
        self.closed = True


class _FakeAgent:
    model = "mock-model"
    provider = "mock"
    base_url = "http://127.0.0.1:9/v1"
    api_key = "test-key"
    api_mode = "chat_completions"
    cwd = None

    def __init__(self):
        self.steered = []

    def steer(self, text):
        self.steered.append(text)


class _FakeCtx:
    def __init__(self, tools):
        self.tools = tools
        self.messages = []
        self.notes = []

    def progress(self, message):
        self.messages.append(message)

    def note(self, text):
        self.notes.append(text)

    def allows(self, name):
        return name in self.tools


class RunnerWiringTests(unittest.TestCase):
    def test_whitelist_aliases_shell_web_and_file_read(self):
        self.assertEqual(
            resolve_tool_whitelist(["shell", "web", "file read"]),
            ["terminal", "web_search", "read_file"],
        )
        self.assertEqual(resolve_tool_whitelist("shell,web"), ["terminal", "web_search"])
        self.assertEqual(resolve_tool_whitelist([]), list(DEFAULT_SUBAGENT_TOOLS))
        self.assertEqual(resolve_tool_whitelist(["read_file", "read"]), ["read_file"])

    def test_runner_uses_main_provider_model_and_whitelist(self):
        agent = _FakeAgent()
        runner = build_engine_runner(lambda: agent, child_factory=lambda **kw: _FakeChild(**kw))
        ctx = _FakeCtx(["shell", "file read"])

        out = runner("راجع الملفات", ctx)

        child = _FakeChild.last
        self.assertEqual(out, "نتيجة:راجع الملفات")
        self.assertEqual(child.kwargs["model"], "mock-model")
        self.assertEqual(child.kwargs["provider"], "mock")
        self.assertEqual(child.kwargs["base_url"], "http://127.0.0.1:9/v1")
        self.assertEqual(child.kwargs["api_key"], "test-key")
        self.assertEqual(child.kwargs["platform"], "subagent")
        self.assertTrue(child.kwargs["side_agent"])
        self.assertTrue(child.kwargs["quiet_mode"])
        self.assertTrue(child.kwargs["skip_context_files"])
        self.assertTrue(child.kwargs["skip_memory"])
        self.assertTrue(child.kwargs["session_id"].startswith("v050-sub-"))
        self.assertIn("راجع الملفات", child.queries)
        names = [tool["function"]["name"] for tool in child.tools]
        self.assertEqual(sorted(names), ["read_file", "terminal"])
        self.assertEqual(sorted(child.valid_tool_names), ["read_file", "terminal"])
        self.assertTrue(child.closed)
        self.assertIn("أبدأ المهمة", ctx.messages)
        self.assertTrue(any("subagent.tool" in message or "أقرأ الملفات" in message for message in ctx.messages))

    def test_runner_filters_child_tools_directly(self):
        child = _FakeChild()
        kept = filter_child_tools(child, ["web_search"])
        self.assertEqual(kept, ["web_search"])
        self.assertEqual([tool["function"]["name"] for tool in child.tools], ["web_search"])
        self.assertEqual(child.valid_tool_names, ["web_search"])

    def test_runner_failure_becomes_failed_task(self):
        agent = _FakeAgent()

        def boom(**kwargs):
            raise RuntimeError("no credentials")

        pool = SubAgentPool(max_workers=1)
        runner = build_engine_runner(lambda: agent, child_factory=boom)
        task = pool.spawn("افشل", runner, tools=["read_file"], timeout=5)
        pool.wait(task.id, timeout=5)
        result = pool.result(task.id)
        self.assertEqual(result["state"], "failed")
        self.assertIn("no credentials", result["error"])

    def test_configure_engine_wires_runtime_and_ready_message_reaches_main(self):
        from dazai_agent.v050 import labels

        tmp = tempfile.TemporaryDirectory()
        old_state_dir = v050_runtime.state_dir
        v050_runtime.state_dir = lambda: Path(tmp.name)
        old_runtime = v050_runtime.get_runtime()
        try:
            agent = _FakeAgent()
            runtime = configure_engine(agent, child_factory=lambda **kw: _FakeChild(**kw))
            self.assertIs(v050_runtime.get_runtime(), runtime)
            self.assertIsNotNone(runtime.runner)

            spawned = runtime.dispatch("spawn_subagent", {"goal": "افحص البريد", "tools": ["read_file"]})
            self.assertIn("id", spawned)
            runtime.agents.wait(spawned["id"], timeout=5)

            followup = runtime.dispatch("sessions_status", {})
            joined = " ".join(followup.get("subagent_messages", []))
            self.assertIn(spawned["id"], joined)
            self.assertIn("نتيجة:افحص البريد", joined)
            self.assertTrue(any("افحص البريد" in text for text in agent.steered))
            self.assertTrue((Path(tmp.name) / "v050-state.json").exists())

            import json

            stored = json.loads((Path(tmp.name) / "v050-state.json").read_text(encoding="utf-8"))
            self.assertEqual(stored["version"], labels.VERSION)
            self.assertEqual(stored["agents"][0]["result"], "نتيجة:افحص البريد")

            again = configure_engine(agent, child_factory=lambda **kw: _FakeChild(**kw))
            self.assertIs(again, runtime)
        finally:
            v050_runtime.state_dir = old_state_dir
            set_runtime(old_runtime)
            tmp.cleanup()

    def test_deliver_ready_message_uses_host_steer(self):
        from dazai_agent.v050 import engine_runner

        agent = _FakeAgent()
        previous = engine_runner._HOST.get("agent")
        engine_runner._HOST["agent"] = agent
        try:
            self.assertTrue(deliver_ready_message("خلص الوكيل"))
            self.assertEqual(agent.steered, ["خلص الوكيل"])
        finally:
            engine_runner._HOST["agent"] = previous


class AnswerFlowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "tests").mkdir()
        self.calls = []

        def runner(cmd, root, timeout):
            self.calls.append((cmd, timeout))
            return _FakeProc(0, "2 passed")

        self.runtime = DazaiRuntime(
            state_path=self.root / "v050-state.json",
            project_root=self.root,
            test_runner=runner,
        )
        self.previous = v050_runtime.get_runtime()
        set_runtime(self.runtime)

    def tearDown(self):
        set_runtime(self.previous)
        self.tmp.cleanup()

    def test_selfcheck_appends_test_result_after_edits_once(self):
        agent = _FakeAgent()
        agent.cwd = str(self.root)
        self.assertEqual(apply_selfcheck_to_answer("جواب عادي", agent), "جواب عادي")
        self.assertEqual(self.calls, [])

        runtime = v050_runtime.get_runtime()
        runtime.selfcheck.note_edit("app/main.py")
        answer = apply_selfcheck_to_answer("عدلت الملف", agent)
        self.assertIn("عدلت الملف", answer)
        self.assertIn("الفحص الذاتي", answer)
        self.assertIn("نجحت", answer)
        self.assertEqual(len(self.calls), 1)

        again = apply_selfcheck_to_answer("عدلت الملف", agent)
        self.assertEqual(len(self.calls), 1)
        self.assertNotIn("الفحص الذاتي", again)

    def test_new_edit_runs_check_again(self):
        runtime = v050_runtime.get_runtime()
        runtime.selfcheck.note_edit("a.py")
        apply_selfcheck_to_answer("جواب", None)
        runtime.selfcheck.note_edit("b.py")
        out = apply_selfcheck_to_answer("جواب ثاني", None)
        self.assertIn("الفحص الذاتي", out)
        self.assertEqual(len(self.calls), 2)


if __name__ == "__main__":
    unittest.main()

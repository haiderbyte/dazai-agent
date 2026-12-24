import json
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dazai_agent.v050 import labels
from dazai_agent.v050.goals import GoalTracker, evaluate
from dazai_agent.v050.runtime import DazaiRuntime, configure, handle_tool_call, note_file_edit, set_runtime
from dazai_agent.v050.selfcheck import SelfCheckPass, detect_test_command, run_checks
from dazai_agent.v050.sessions import LazyContext, LazyToolCatalog, SessionRegistry
from dazai_agent.v050.subagents import MiniContext, SubAgentLimitError, SubAgentPool, ToolNotAllowed
from dazai_agent.v050.todos import SELF_CHECK_PROMPT, ConfidenceTodoList


class _FakeProc:
    def __init__(self, returncode: int, stdout: str = "", stderr: str = ""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


class SubAgentTests(unittest.TestCase):
    def test_three_workers_run_concurrently_and_return_results(self):
        pool = SubAgentPool(max_workers=4)
        barrier = threading.Barrier(3, timeout=5)

        def runner(goal, ctx):
            ctx.progress("بدأت")
            barrier.wait()
            return f"done:{goal}"

        ids = [pool.spawn(f"g{i}", runner).id for i in range(3)]
        results = pool.wait(timeout=5)
        self.assertEqual({item["id"] for item in results}, set(ids))
        self.assertEqual({item["state"] for item in results}, {"done"})
        self.assertEqual({item["result"] for item in results}, {"done:g0", "done:g1", "done:g2"})
        self.assertEqual({item["state_label"] for item in results}, {"خلّص"})
        self.assertTrue(all("بدأت" in item["progress"] for item in results))

    def test_four_run_and_a_fifth_is_rejected_then_slot_frees(self):
        pool = SubAgentPool(max_workers=4)
        gate = threading.Event()

        def runner(goal, ctx):
            gate.wait(5)
            return goal

        for i in range(4):
            pool.spawn(f"g{i}", runner)
        with self.assertRaises(SubAgentLimitError):
            pool.spawn("g4", runner)
        gate.set()
        pool.wait(timeout=5)
        again = pool.spawn("later", lambda goal, ctx: "ok")
        pool.wait(again.id, timeout=5)
        self.assertEqual(pool.result(again.id)["state"], "done")

    def test_running_label_whitelist_and_timeout(self):
        pool = SubAgentPool(max_workers=2)
        started = threading.Event()
        release = threading.Event()

        def watcher(goal, ctx):
            ctx.progress("نصف الطريق")
            started.set()
            release.wait(5)
            return "ok"

        task = pool.spawn("watch", watcher, tools=["read_file"])
        self.assertTrue(started.wait(5))
        running = [item for item in pool.list() if item["id"] == task.id][0]
        self.assertEqual(running["state"], "running")
        self.assertEqual(running["state_label"], "يعمل")
        release.set()
        pool.wait(task.id, timeout=5)

        def slow(goal, ctx):
            time.sleep(2)
            return "late"

        timed = pool.spawn("slow", slow, timeout=0.15)
        pool.wait(timed.id, timeout=5)
        result = pool.result(timed.id)
        self.assertEqual(result["state"], "failed")
        self.assertEqual(result["state_label"], "فشل")
        self.assertIn("timeout", result["error"])

        ctx = MiniContext("goal", ["read_file"], lambda message: None)
        self.assertTrue(ctx.allows("read_file"))
        self.assertFalse(ctx.allows("terminal"))
        with self.assertRaises(ToolNotAllowed):
            ctx.call("terminal", {})


class LightweightSessionTests(unittest.TestCase):
    def test_lazy_tool_catalog_defers_until_loaded(self):
        catalog = LazyToolCatalog(core_tools=("read_file", "write_file"))
        catalog.register({"name": "read_file", "description": "read"})
        catalog.register({"name": "web_search", "description": "search"})
        catalog.register({"name": "send_email", "description": "mail"})
        self.assertEqual(catalog.visible_names(), ["read_file"])
        self.assertEqual(catalog.deferred_names(), ["send_email", "web_search"])
        outcome = catalog.load(["web_search"])
        self.assertEqual(outcome["loaded"], ["web_search"])
        self.assertEqual(outcome["missing"], [])
        self.assertIn("web_search", catalog.visible_names())
        self.assertEqual(catalog.deferred_names(), ["send_email"])
        self.assertEqual(catalog.load(["nope"])["missing"], ["nope"])

    def test_lazy_context_loads_small_now_and_big_on_demand(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            small = root / "small.txt"
            big = root / "big.txt"
            small.write_text("صغير", encoding="utf-8")
            big.write_text("x" * 40_000, encoding="utf-8")
            context = LazyContext(max_inline_bytes=1024)
            context.register_path("small", small)
            context.register_path("big", big)
            self.assertEqual(context.preload_small(), ["small"])
            self.assertEqual(context.loaded_names(), ["small"])
            self.assertIn("big", context.pending_names())
            self.assertEqual(len(context.load("big")), 40_000)
            self.assertGreater(context.loaded_bytes(), 40_000)

    def test_session_registry_counts_and_status(self):
        registry = SessionRegistry(idle_after_s=10)
        registry.touch("s1", title="محادثة", loaded_tools=["read_file"], context_bytes=12)
        registry.touch("s2", title="ثانية")
        registry.close("s2")
        snapshot = registry.snapshot()
        self.assertEqual(snapshot["count"], 2)
        self.assertEqual(snapshot["active"], 1)
        by_id = {item["id"]: item for item in snapshot["items"]}
        self.assertEqual(by_id["s1"]["status_label"], "نشطة")
        self.assertEqual(by_id["s2"]["status_label"], "مغلقة")
        registry._sessions["s1"].last_active -= 100
        self.assertEqual(registry.mark_idle(), ["s1"])
        self.assertEqual(registry.snapshot()["idle"], 1)


class ConfidenceTodoTests(unittest.TestCase):
    def test_arabic_confidence_labels(self):
        self.assertEqual(labels.CONFIDENCE_LABELS["speculative"], "تخميني")
        self.assertEqual(labels.CONFIDENCE_LABELS["plausible"], "محتمل")
        self.assertEqual(labels.CONFIDENCE_LABELS["validated"], "متحقق جزئيًا")
        self.assertEqual(labels.CONFIDENCE_LABELS["verified"], "مؤكد")

    def test_jump_straight_to_verified_asks_for_self_check(self):
        todos = ConfidenceTodoList()
        item = todos.add("أضف زر الحفظ", "speculative")
        outcome = todos.complete(item.id, "verified")
        self.assertFalse(outcome["done"])
        self.assertTrue(outcome["needs_selfcheck"])
        self.assertEqual(outcome["prompt"], SELF_CHECK_PROMPT)
        self.assertEqual(outcome["item"]["confidence_label"], "مؤكد")
        confirmed = todos.confirm_selfcheck(item.id)
        self.assertEqual(confirmed.status, "done")
        self.assertTrue(confirmed.selfcheck_done)

    def test_stepped_verified_closes_without_extra_check(self):
        todos = ConfidenceTodoList()
        item = todos.add("رتّب الاختبارات", "plausible")
        todos.set_confidence(item.id, "validated")
        outcome = todos.complete(item.id, "verified")
        self.assertTrue(outcome["done"])
        self.assertFalse(outcome["needs_selfcheck"])

    def test_lower_confidence_closes(self):
        todos = ConfidenceTodoList()
        item = todos.add("جرّب الفكرة", "speculative")
        outcome = todos.complete(item.id)
        self.assertTrue(outcome["done"])
        self.assertEqual(outcome["item"]["confidence_label"], "تخميني")

    def test_unknown_confidence_is_rejected(self):
        todos = ConfidenceTodoList()
        with self.assertRaises(ValueError):
            todos.add("مهمة", "certain")


class GoalTests(unittest.TestCase):
    def test_open_ended_goal_gets_a_measurable_objective_and_check(self):
        evaluation = evaluate("خلّي التطبيق أسرع")
        self.assertFalse(evaluation.measurable)
        self.assertIn("أسرع", evaluation.objective)
        self.assertIn(evaluation.check.kind, ("command", "test", "metric"))
        self.assertTrue(evaluation.check.value)

    def test_measurable_goal_is_kept(self):
        evaluation = evaluate("خلّي الاختبارات تنجح تحت 5 ثواني")
        self.assertTrue(evaluation.measurable)
        self.assertEqual(evaluation.goal, "خلّي الاختبارات تنجح تحت 5 ثواني")

    def test_tracker_tracks_best_and_improvement(self):
        tracker = GoalTracker()
        payload = tracker.set_goal("قلل زمن البناء", target=100)
        self.assertEqual(payload["evaluation"]["goal"], "قلل زمن البناء")
        first = tracker.record(40)
        self.assertTrue(first["improved"])
        second = tracker.record(60)
        self.assertTrue(second["improved"])
        self.assertEqual(second["best"], 60)
        third = tracker.record(50)
        self.assertFalse(third["improved"])
        self.assertEqual(third["best"], 60)
        self.assertEqual(third["steps"], 3)
        self.assertEqual(third["progress_pct"], 60.0)


class SelfCheckTests(unittest.TestCase):
    def test_detect_test_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertIsNone(detect_test_command(root))
            (root / "package.json").write_text(json.dumps({"scripts": {"test": "node -e 0"}}), encoding="utf-8")
            self.assertEqual(detect_test_command(root), ["npm", "test", "--silent"])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tests").mkdir()
            self.assertEqual(detect_test_command(root), ["python", "-m", "pytest", "-q"])

    def test_finish_runs_tests_only_after_edits(self):
        calls = []

        def runner(cmd, root, timeout):
            calls.append((cmd, timeout))
            return _FakeProc(0, "2 passed")

        with tempfile.TemporaryDirectory() as tmp:
            check = SelfCheckPass(root=Path(tmp), runner=runner)
            self.assertEqual(check.finish("الجواب"), "الجواب")
            self.assertEqual(calls, [])
            check.note_edit("app/main.py")
            answer = check.finish("عدلت الملف", command=["python", "-m", "pytest", "-q"])
            self.assertIn("عدلت الملف", answer)
            self.assertIn("نجحت", answer)
            self.assertEqual(len(calls), 1)

    def test_failing_tests_and_timeout_are_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            failing = SelfCheckPass(root=Path(tmp), runner=lambda cmd, root, timeout: _FakeProc(1, "", "boom"))
            failing.note_edit("a.py")
            out = failing.finish("تم", command=["python", "-m", "pytest", "-q"])
            self.assertIn("فشلت", out)

            def boom(cmd, root, timeout):
                raise subprocess.TimeoutExpired(cmd, timeout)

            timed = SelfCheckPass(root=Path(tmp), runner=boom)
            timed.note_edit("a.py")
            result = timed.run(command=["python", "-m", "pytest", "-q"])
            self.assertFalse(result.passed)
            self.assertIn("المهلة", result.summary)


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.runtime = DazaiRuntime(
            state_path=self.root / "v050-state.json",
            runner=lambda goal, ctx: f"خلصت:{goal}",
            project_root=self.root,
            test_runner=lambda cmd, root, timeout: _FakeProc(0, "ok"),
        )
        self.previous = None
        set_runtime(self.runtime)

    def tearDown(self):
        set_runtime(self.previous)
        self.tmp.cleanup()

    def test_subagent_todo_goal_flow(self):
        spawned = self.runtime.dispatch("spawn_subagent", {"goal": "راجع الملفات", "tools": ["read_file"]})
        self.assertIn("id", spawned)
        self.runtime.agents.wait(spawned["id"], timeout=5)
        result = self.runtime.dispatch("agent_result", {"id": spawned["id"]})
        self.assertEqual(result["state_label"], "خلّص")
        self.assertEqual(result["result"], "خلصت:راجع الملفات")

        todo = self.runtime.dispatch("todo_add", {"text": "اكتب الاختبار", "confidence": "plausible"})
        todo_id = todo["item"]["id"]
        closed = self.runtime.dispatch("todo_complete", {"id": todo_id, "confidence": "verified"})
        self.assertTrue(closed["needs_selfcheck"])
        self.assertIn("فحص", closed["prompt"])

        goal = self.runtime.dispatch("goal_set", {"goal": "حسّن الأداء"})
        self.assertFalse(goal["evaluation"]["measurable"])
        self.assertTrue(goal["goal"]["objective"])

        self.runtime.tools.register({"name": "web_search", "description": "search"})
        loaded = self.runtime.dispatch("load_tools", {"names": ["web_search"]})
        self.assertEqual(loaded["loaded"], ["web_search"])

        snapshot = self.runtime.snapshot()
        self.assertEqual(snapshot["version"], "0.5.2")
        self.assertEqual(snapshot["sessions"]["count"], 1)
        self.assertTrue((self.root / "v050-state.json").exists())

    def test_handle_tool_call_and_note_file_edit(self):
        note_file_edit({"path": "src/app.py"}, session_id="s1")
        self.assertIn("src/app.py", self.runtime.selfcheck.edited_files)
        note_file_edit({"patch": "--- a/x\n+++ b/src/b.py\n"}, session_id="s1")
        self.assertIn("src/b.py", self.runtime.selfcheck.edited_files)
        payload = json.loads(handle_tool_call("sessions_status", {}, session_id="s1"))
        self.assertGreaterEqual(payload["count"], 1)
        answer = json.loads(handle_tool_call("finish_answer", {"answer": "خلصت"}, session_id="s1"))
        self.assertIn("الفحص الذاتي", answer["answer"])


if __name__ == "__main__":
    unittest.main()

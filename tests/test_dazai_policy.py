import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import dazai_policy  # noqa: E402


class DazaiPolicyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.config_file = Path(self.tmp.name) / "dazai-companion.json"
        os.environ["DAZAI_COMPANION_CONFIG"] = str(self.config_file)
        os.environ.pop("DAZAI_APPROVAL_PROMPT", None)
        dazai_policy._config_cache["key"] = None
        self.write({"capabilities": {"shell": True}, "guardbox": {"preset": "balanced"}})

    def tearDown(self):
        os.environ.pop("DAZAI_COMPANION_CONFIG", None)
        self.tmp.cleanup()

    def write(self, raw):
        self.config_file.write_text(json.dumps(raw), encoding="utf-8")

    def test_shell_capability_off_by_default(self):
        self.write({})
        cfg = dazai_policy.load_config()
        self.assertFalse(cfg["capabilities"]["shell"])
        refusal = dazai_policy.guard_tool_call("terminal", {"command": "ls"})
        self.assertIsNotNone(refusal)
        self.assertIn("أوامر النظام", refusal)

    def test_pattern_normalization(self):
        self.assertEqual(dazai_policy.normalize_pattern("  npm   install left-pad "), "npm install")
        self.assertEqual(dazai_policy.normalize_pattern("ls /tmp"), "ls")
        self.assertEqual(dazai_policy.normalize_pattern("C:\\Windows\\curl.exe https://x"), "curl.exe")

    def test_strict_blocks_network_and_outside_cwd(self):
        self.write({"capabilities": {"shell": True}, "guardbox": {"preset": "strict"}})
        cfg = dazai_policy.load_config()
        result = dazai_policy.evaluate_command(cfg, "curl https://example.com", os.getcwd())
        self.assertEqual(result["decision"], "deny")

    def test_allow_list_skips_approval(self):
        self.write({"capabilities": {"shell": True}, "approvals": {"allow": ["ls"]}})
        cfg = dazai_policy.load_config()
        result = dazai_policy.evaluate_command(cfg, "ls -la")
        self.assertEqual(result["decision"], "allow")

    def test_prompt_without_desktop_bridge_is_left_to_hermes(self):
        refusal = dazai_policy.guard_tool_call("terminal", {"command": "echo hi"})
        self.assertIsNone(refusal)

    def _answer_bridge(self, choice):
        approvals = Path(self.tmp.name) / "dazai-approvals"
        pending = approvals / "pending"
        pending.mkdir(parents=True, exist_ok=True)
        (approvals / dazai_policy.DESKTOP_MARKER_NAME).write_text("1", encoding="utf-8")

        def answer():
            deadline = time.time() + 5
            while time.time() < deadline:
                requests = list(pending.glob("*.request.json"))
                if requests:
                    req = json.loads(requests[0].read_text(encoding="utf-8"))
                    (pending / f"{req['id']}.decision.json").write_text(
                        json.dumps({"choice": choice}), encoding="utf-8")
                    return
                time.sleep(0.05)

        return threading.Thread(target=answer)

    def test_file_bridge_approval_once(self):
        thread = self._answer_bridge("once")
        thread.start()
        refusal = dazai_policy.guard_tool_call("terminal", {"command": "echo hi"})
        thread.join()
        self.assertIsNone(refusal)

    def test_file_bridge_deny(self):
        thread = self._answer_bridge("deny")
        thread.start()
        refusal = dazai_policy.guard_tool_call("terminal", {"command": "echo hi"})
        thread.join()
        self.assertIsNotNone(refusal)
        self.assertIn("رفض", refusal)

    def test_always_choice_persists_allow(self):
        thread = self._answer_bridge("always")
        thread.start()
        refusal = dazai_policy.guard_tool_call("terminal", {"command": "echo hi"})
        thread.join()
        self.assertIsNone(refusal)
        saved = json.loads(self.config_file.read_text(encoding="utf-8"))
        self.assertIn("echo hi", saved["approvals"]["allow"])
        dazai_policy._config_cache["key"] = None
        self.assertEqual(dazai_policy.evaluate_command(dazai_policy.load_config(), "echo hi")["decision"], "allow")

    def test_disabled_capability_refuses_browser_and_camera(self):
        self.write({})
        self.assertIn("المتصفح", dazai_policy.guard_tool_call("browser_navigate", {}))
        self.assertIn("الكاميرا", dazai_policy.guard_tool_call("camera_capture", {}))
        self.assertIsNone(dazai_policy.guard_tool_call("read_file", {"path": "x"}))


if __name__ == "__main__":
    unittest.main()

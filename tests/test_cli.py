"""Exercise the standalone launchers without touching a real Docker daemon."""
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]

MOCK_DOCKER = """#!/usr/bin/env python3
import json, os, sys
a = sys.argv[1:]
with open(os.environ["DOCKER_CALLS"], "a") as f:
    f.write(json.dumps(a) + "\\n")
if a[:2] == ["container", "inspect"]:
    sys.exit(0 if os.environ.get("CONTAINER_EXISTS") else 1)
if a[:2] == ["network", "inspect"]:
    if "--format" in a:
        print(os.environ.get("NETWORK_MATCH", ""))
    else:
        sys.exit(0 if os.environ.get("NETWORK_MATCH") else 1)
"""

class LaunchScripts(unittest.TestCase):
    def launch(self, script, mac=False, confirmation="yes", **extra):
        with TemporaryDirectory() as td:
            root = Path(td)
            docker = root / "docker"
            docker.write_text(MOCK_DOCKER)
            docker.chmod(0o755)
            calls = root / "calls"
            config = root / "chosen config"
            env = {**os.environ, "PATH": str(root) + os.pathsep + os.environ["PATH"],
                   "DOCKER_CALLS": str(calls), "PUID": "1000", "PGID": "100", **extra}
            for key in ("DISPLAY", "WAYLAND_DISPLAY", "SSH_CONNECTION"):
                env.pop(key, None)
            answers = [str(config), "192.0.2.2", "", ""]
            if mac:
                answers += ["eth0", "192.0.2.0/24", "192.0.2.1", "192.0.2.10", "", "", confirmation]
            else:
                answers += ["8090"]
            result = subprocess.run(["bash", str(ROOT / script)], input="\n".join(answers) + "\n",
                                    text=True, capture_output=True, env=env, timeout=15)
            commands = [json.loads(line) for line in calls.read_text().splitlines()]
            return result, commands, str(config)

    def test_bridge(self):
        result, commands, config = self.launch("docker-run.sh")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        run = next(c for c in commands if c[0] == "run")
        self.assertIn("bridge", run)
        self.assertIn("8090:8080", run)
        self.assertIn(config + ":/config", run)
        self.assertIn("lamb0985/ocd:latest", run)
        self.assertIn("SHOW_ORIGINAL_BEFORE_SWITCH=False", run)

    def test_macvlan(self):
        result, commands, config = self.launch("docker-run-macvlan.sh", mac=True)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        create = next(c for c in commands if c[:2] == ["network", "create"])
        self.assertIn("parent=eth0", create)
        self.assertIn("192.0.2.0/24", create)
        run = next(c for c in commands if c[0] == "run")
        self.assertIn("ocd_network", run)
        self.assertIn("192.0.2.10", run)
        self.assertIn(config + ":/config", run)
        self.assertNotIn("--publish", run)

    def test_macvlan_requires_confirmation(self):
        result, commands, _ = self.launch("docker-run-macvlan.sh", mac=True, confirmation="no")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(any(c[0] == "run" or c[:2] == ["network", "create"] for c in commands))

    def test_macvlan_reuses_matching_network(self):
        result, commands, _ = self.launch("docker-run-macvlan.sh", mac=True,
                                           NETWORK_MATCH="macvlan|eth0|192.0.2.0/24|192.0.2.1")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertFalse(any(c[:2] == ["network", "create"] for c in commands))
        self.assertTrue(any(c[0] == "run" for c in commands))

    def test_macvlan_rejects_mismatched_network(self):
        result, commands, _ = self.launch("docker-run-macvlan.sh", mac=True,
                                           NETWORK_MATCH="bridge||192.0.2.0/24|192.0.2.1")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(any(c[0] == "run" or c[:2] == ["network", "create"] for c in commands))

    def test_existing_container_is_not_replaced(self):
        for script in ("docker-run.sh", "docker-run-macvlan.sh"):
            result, commands, _ = self.launch(script, CONTAINER_EXISTS="1")
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(commands, [["info"], ["container", "inspect", "ocd"]])

if __name__ == "__main__":
    unittest.main()

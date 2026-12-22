"""Exercise the standalone launchers without touching a real Docker daemon."""
import json
import os
import re
from xml.etree import ElementTree as ET
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
STANDARD_ENV = {
    "PUID": "1000", "PGID": "100", "UMASK": "002", "TZ": "UTC",
    "ONKYO_IP": "", "WEBUI_PORT": "8080", "REQUIRE_AUTH": "True",
    "AUTH_USER": "admin", "AUTH_PSWD": "admin",
}

def run_environment(args):
    return dict(args[i + 1].split("=", 1) for i, arg in enumerate(args) if arg == "--env")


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
    def launch(self, script, mac=False, confirmation="yes", receiver="192.0.2.2", **extra):
        with TemporaryDirectory() as td:
            root = Path(td)
            docker = root / "docker"
            docker.write_text(MOCK_DOCKER)
            docker.chmod(0o755)
            calls = root / "calls"
            config = root / "chosen config"
            env = {**os.environ, "PATH": str(root) + os.pathsep + os.environ["PATH"],
                   "DOCKER_CALLS": str(calls), **STANDARD_ENV, **extra}
            for key in ("DISPLAY", "WAYLAND_DISPLAY", "SSH_CONNECTION"):
                env.pop(key, None)
            answers = [str(config), receiver, "", ""]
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
        self.assertEqual(run_environment(run), {**STANDARD_ENV, "ONKYO_IP": "192.0.2.2"})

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
        self.assertEqual(run_environment(run), {**STANDARD_ENV, "ONKYO_IP": "192.0.2.2"})

    def test_template_environment_parity(self):
        for name in ("compose.yaml", "compose.macvlan.yaml"):
            contents = (ROOT / name).read_text()
            values = dict(re.findall(r'^      ([A-Z_]+): "([^"]*)"', contents, re.M))
            self.assertEqual(values, STANDARD_ENV)
        unraid = ET.parse(ROOT / "ocd.xml").getroot()
        values = {item.attrib["Target"]: item.attrib["Default"]
                  for item in unraid.findall("Config") if item.attrib["Type"] == "Variable"}
        self.assertEqual(values, {**STANDARD_ENV, "PUID": "99"})

    def test_cli_runtime_overrides_and_blank_receiver(self):
        for script, mac in (("docker-run.sh", False), ("docker-run-macvlan.sh", True)):
            overrides = {"UMASK": "027", "TZ": "UTC0", "WEBUI_PORT": "8181",
                         "REQUIRE_AUTH": "False", "AUTH_USER": "tester", "AUTH_PSWD": "test-only"}
            result, commands, _ = self.launch(script, mac=mac, receiver="", **overrides)
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            run = next(c for c in commands if c[0] == "run")
            self.assertEqual(run_environment(run), {**STANDARD_ENV, **overrides})
            if not mac: self.assertIn("8090:8181", run)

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

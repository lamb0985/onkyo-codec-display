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

    def test_missing_docker_declined_without_installing(self):
        for script in ("docker-run.sh", "docker-run-macvlan.sh"):
            with TemporaryDirectory() as td:
                # Restrict PATH to the tools needed for logging: even if Docker is
                # installed on the test runner, the test can never invoke it.
                root = Path(td)
                for name in ("tee", "mktemp", "rm"):
                    from shutil import which
                    (root / name).symlink_to(which(name))
                env = {**os.environ, "PATH": str(root)}
                result = subprocess.run(["/bin/bash", str(ROOT / script)], input="no\n",
                                        text=True, capture_output=True, env=env, timeout=10)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("Docker installation declined", result.stdout)
                self.assertIn("No changes made", result.stdout)

    def test_missing_docker_opt_in_with_simulated_installer(self):
        from shutil import which
        for script, mac in (("docker-run.sh", False), ("docker-run-macvlan.sh", True)):
            with TemporaryDirectory() as td:
                root = Path(td)
                bin_dir = root / "bin"
                bin_dir.mkdir()
                for name in ("tee", "mktemp", "rm", "mkdir", "uname", "sh", "python3", "cp"):
                    (bin_dir / name).symlink_to(which(name))
                def fake(name, body):
                    p = bin_dir / name
                    p.write_text("#!/bin/sh\n" + body + "\n")
                    p.chmod(0o755)
                mock = root / "mock-docker"
                mock.write_text(MOCK_DOCKER)
                mock.chmod(0o755)
                fake("sudo", 'if [ "$1" = -v ]; then exit 0; fi; exec "$@"')
                fake("grep", "exit 1")
                fake("systemctl", 'echo "$*" > "$SYSTEMCTL_CALLS"')
                fake("curl", 'for last do :; done; cp "$MOCK_INSTALLER" "$last"')
                installer = root / "installer"
                installer.write_text('cp "$MOCK_DOCKER" "$MOCK_BIN/docker"\n')
                # Replace only system-platform probes in the temporary copy;
                # no real installer, service manager or sudo will be invoked.
                os_release = root / "os-release"
                os_release.write_text("ID=debian\n")
                launcher = root / script
                launcher.write_text((ROOT / script).read_text()
                    .replace("/etc/os-release", str(os_release))
                    .replace("/run/systemd/system", str(root))
                    .replace("/run/ostree-booted", str(root / "not-present")))
                config, calls, service = root / "config", root / "calls", root / "service"
                env = {**os.environ, **STANDARD_ENV, "PATH": str(bin_dir),
                       "DOCKER_CALLS": str(calls), "SYSTEMCTL_CALLS": str(service),
                       "MOCK_DOCKER": str(mock), "MOCK_BIN": str(bin_dir), "MOCK_INSTALLER": str(installer)}
                answers = ["yes", str(config), "", "", ""]
                answers += ["eth0", "192.0.2.0/24", "192.0.2.1", "192.0.2.10", "", "", "yes"] if mac else ["8080"]
                result = subprocess.run(["/bin/bash", str(launcher)], input="\n".join(answers)+"\n",
                                        env=env, text=True, capture_output=True, timeout=10)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(service.read_text().strip(), "enable --now docker")
                commands = [json.loads(x) for x in calls.read_text().splitlines()]
                self.assertTrue(any(x[0] == "run" for x in commands))

    def test_windows_environment_parity(self):
        script = (ROOT / "docker-run.ps1").read_text()
        for name in STANDARD_ENV:
            self.assertIn(name + "=", script)
        self.assertIn("Docker.DockerDesktop", script)
        self.assertIn("Confirm-Yes", script)
        self.assertIn("Set-Clipboard", script)
        self.assertIn("clip.exe", script)
        self.assertIn("'--network','bridge'", script)
        self.assertIn(":/config", script)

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

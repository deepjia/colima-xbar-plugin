import contextlib
import fcntl
import io
import json
import os
import shlex
import socket
import sys
import tempfile
import unittest
from importlib.machinery import SourceFileLoader
from importlib.util import spec_from_loader, module_from_spec
from pathlib import Path
from unittest.mock import patch, call
from urllib.parse import urlsplit

loader = SourceFileLoader(
    "colima", str(Path(__file__).resolve().parents[1] / "colima-plugin.30s.py")
)
spec = spec_from_loader(loader.name, loader)
if spec is None:
    raise ImportError(loader.path)
plugin = module_from_spec(spec)
loader.exec_module(plugin)
STOP = {"name": "work", "status": "Stopped"}
UP = dict(STOP, status="Running", runtime="docker+k3s")
OTHER = dict(UP, name="default")
LIST = call("colima", "list", "--json")


class TestPlugin(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.detect = self.mock(
            patch.object(plugin, "system_chinese", return_value=False)
        )
        self.mock(patch.object(plugin, "CHINESE", False))
        self.mock(patch.object(plugin, "LANGUAGE", "auto"))
        self.script = str(self.home / "Application Support/colima-plugin.30s.py")
        self.mock(
            patch.dict(
                os.environ, HOME=temp.name, COLIMA_XBAR_DOCKER="1", COLIMA_HOME=""
            )
        )
        self.run_cmd = self.mock(patch.object(plugin, "run"))
        self.report = self.mock(patch.object(plugin, "report"))
        self.ask = self.mock(patch.object(plugin, "dialog"))
        self.mock(patch.object(plugin.time, "sleep"))

    def mock(self, p):
        self.addCleanup(p.stop)
        return p.start()

    def invoke(self, *args, code=0):
        out = io.StringIO()
        with (
            patch.object(sys, "argv", [self.script, *args]),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            self.assertEqual(plugin.main(), code)
        return out.getvalue()

    def vm(self, action, **kw):
        return self.invoke("--vm", "work", "--vm-action", action, **kw)

    def click(self, line, **kw):
        fields = dict(s.split("=", 1) for s in shlex.split(line.split("|", 1)[1]))
        self.assertEqual(fields["bash"], self.script)
        self.assertEqual(fields["refresh"], "true")
        args = [fields[f"param{i}"] for i in range(1, len(fields) - 2)]
        return self.invoke(*args, **kw)

    def test_language_switch_and_stopped_button(self):
        self.run_cmd.return_value = json.dumps(dict(STOP, status=" Stopped "))
        menu = self.invoke()
        self.click(next(s for s in menu.splitlines() if "--简体中文 |" in s))
        chinese = self.invoke()
        self.assertIn("work · 设置与诊断", chinese)
        self.assertIn("--✓ 简体中文", chinese)
        line = next(s for s in chinese.splitlines() if s.startswith("启动 work |"))
        self.run_cmd.side_effect = [json.dumps(STOP), "", json.dumps(UP)]
        self.click(line)
        self.assertEqual(self.run_cmd.call_args_list[-2].args[1], "start")
        self.run_cmd.side_effect = None
        self.click(next(s for s in chinese.splitlines() if "--English |" in s))
        self.assertIn("Start work |", self.invoke())
        self.assertEqual(plugin.read_language(), "en")

    def test_system_language_and_override(self):
        self.detect.return_value = True
        self.run_cmd.return_value = json.dumps(STOP)
        self.assertIn("创建并启动实例", self.invoke())
        self.invoke("--language", "en")
        self.assertIn("Create and start profile", self.invoke())
        self.invoke("--language", "auto")
        self.assertIn("创建并启动实例", self.invoke())

    def test_language_available_without_colima(self):
        self.run_cmd.side_effect = plugin.Error("no executable")
        self.assertIn("Language / 简体中文", self.invoke())
        self.invoke("--language", "zh-Hans")
        self.assertIn("语言 / Language", self.invoke())

    def test_chinese_docker_menu_depth(self):
        self.invoke("--language", "zh-Hans")
        self.run_cmd.side_effect = [json.dumps(UP), "", ""]
        lines = self.invoke().splitlines()
        self.assertIn("--Docker 上下文 · colima-work", lines)
        self.assertIn("--容器（0/0 运行中）", lines)
        self.assertIn("--镜像（0）", lines)

    def test_chinese_disk_warning(self):
        self.invoke("--language", "zh-Hans")
        self.run_cmd.return_value = json.dumps(dict(STOP, disk=20 * 2**30))
        self.ask.side_effect = plugin.Cancelled()
        values = dict(cpu="", memory="", disk="60")
        with patch.object(plugin, "resource_form", return_value=values):
            self.vm("edit")
        message = self.ask.call_args.args[0]
        self.assertIn("无法原地缩小", message)
        self.assertIn("20 GiB → 60 GiB", message)

    def test_roundtrip(self):
        for verb, before, after in [
            ("start", STOP, UP),
            ("stop", UP, STOP),
            ("restart", UP, UP),
        ]:
            with self.subTest(verb=verb):
                state = json.dumps(before)
                self.run_cmd.side_effect = [state, "", ""]
                lines = self.invoke().splitlines()
                prefix = "Start work " if verb == "start" else "--" + verb.title() + " "
                line = next(s for s in lines if s.startswith(prefix))
                self.run_cmd.reset_mock()
                self.run_cmd.side_effect = [state, "", json.dumps(after)]
                self.assertEqual(self.click(line), "")
                self.assertEqual(
                    self.run_cmd.call_args_list,
                    [
                        LIST,
                        call("colima", verb, "--profile", "work", timeout=600),
                        LIST,
                    ],
                )

    def test_context_and_paused(self):
        paused = json.dumps(dict(Names="web", State="paused", ID="ab12"))
        self.run_cmd.side_effect = [
            json.dumps(UP) + "\n" + json.dumps(OTHER),
            "",
            "",
            paused,
            "",
        ]
        menu = self.invoke()
        self.assertNotIn("------Start", menu)
        self.assertEqual(
            [c.args[2] for c in self.run_cmd.call_args_list[1:]],
            ["colima"] * 2 + ["colima-work"] * 2,
        )
        self.run_cmd.side_effect = [json.dumps(UP), ""]
        self.click(next(s for s in menu.splitlines() if "------Unpause" in s))
        self.run_cmd.assert_called_with(
            "docker",
            "--context",
            "colima-work",
            "container",
            "unpause",
            "ab12",
            timeout=600,
        )

    def test_tagged_and_dangling(self):
        rows = [
            dict(Repository="registry:5000/team/app", Tag="v2"),
            dict(Repository="<none>", Tag="<none>", ID="abcd"),
        ]
        self.run_cmd.side_effect = [json.dumps(UP), "", json.dumps(rows)]
        menu = self.invoke()
        self.assertEqual(menu.count("------Pull"), 1)
        self.run_cmd.side_effect = [json.dumps(UP), ""]
        self.click(next(s for s in menu.splitlines() if "------Pull" in s))
        self.assertEqual(self.run_cmd.call_args.args[-1], "registry:5000/team/app:v2")

    def test_stale_and_missing(self):
        for state in [UP, None, dict(STOP, status="Starting")]:
            self.run_cmd.reset_mock()
            self.run_cmd.side_effect = [json.dumps(state) if state else ""]
            self.vm("start", code=1)
            self.assertEqual(self.run_cmd.call_args_list, [LIST])

    def test_cancel_delete(self):
        self.run_cmd.return_value = json.dumps(STOP)
        self.ask.side_effect = plugin.Cancelled()
        self.vm("delete")
        self.assertEqual(self.run_cmd.call_args_list, [LIST])
        self.report.assert_not_called()

    def test_profile_changed_during_prompt(self):
        self.run_cmd.side_effect = [json.dumps(STOP), json.dumps(UP)]
        self.vm("delete", code=1)
        self.assertEqual(self.run_cmd.call_args_list, [LIST, LIST])

    def test_edit_without_rosetta(self):
        form = dict(cpu="4", memory="", disk="")
        self.run_cmd.side_effect = [json.dumps(STOP)] * 2 + ["", json.dumps(UP)]
        with patch.object(plugin, "resource_form", return_value=form):
            self.vm("edit")
        self.ask.assert_not_called()
        self.assertEqual(
            self.run_cmd.call_args_list[2],
            call("colima", "start", "--profile", "work", "--cpu", "4", timeout=600),
        )

    def test_stepwise_edit_from_menu(self):
        stopped = json.dumps(dict(STOP, cpus=2, memory=2**30, disk=40 * 2**30))
        self.run_cmd.side_effect = [stopped, stopped, stopped, "", json.dumps(UP)]
        line = next(s for s in self.invoke().splitlines() if "Edit and start" in s)
        self.ask.side_effect = ["4", "2.5", "40"]
        with patch.object(
            plugin, "resource_form", side_effect=lambda v: dict(v, stepwise=True)
        ):
            self.click(line)
        self.assertEqual([c.args[1] for c in self.ask.call_args_list], ["2", "1", "40"])
        self.assertEqual(
            self.run_cmd.call_args_list[-2],
            call(
                "colima",
                "start",
                "--profile",
                "work",
                "--cpu",
                "4",
                "--memory",
                "2.5",
                timeout=600,
            ),
        )

    def test_stepwise_cancel_never_starts(self):
        self.run_cmd.return_value = json.dumps(STOP)
        self.ask.side_effect = ["4", plugin.Cancelled()]
        with patch.object(
            plugin, "resource_form", side_effect=lambda v: dict(v, stepwise=True)
        ):
            self.vm("edit")
        self.assertEqual(self.run_cmd.call_args_list, [LIST])

    def test_create(self):
        self.run_cmd.side_effect = ["", "", "", json.dumps(UP)]
        self.mock(patch.object(plugin, "translation_default", return_value=True))
        with patch.object(
            plugin, "resource_form", side_effect=lambda values: values
        ) as form:
            self.vm("create")
        form.assert_called_once()
        self.ask.assert_not_called()
        self.assertIn("--vz-rosetta", self.run_cmd.call_args_list[2].args)

    def test_expand_requires_confirmation(self):
        stopped = json.dumps(dict(STOP, disk=40 * 2**30))
        self.run_cmd.return_value = stopped
        self.ask.side_effect = plugin.Cancelled()
        values = dict(cpu="4", memory="2.5", disk="80")
        with patch.object(plugin, "resource_form", return_value=values):
            self.vm("edit")
        message = self.ask.call_args.args[0]
        self.assertIn("40 GiB → 80 GiB", message)
        self.assertIn("cannot be undone", message)
        self.assertEqual(self.run_cmd.call_args_list, [LIST])

    def test_shrink_and_invalid_input_retain_fields(self):
        item = dict(STOP, disk=64 * 2**30, cpus=2, memory=2**30)
        seen = []

        def respond(values):
            seen.append(values.copy())
            if len(seen) == 1:
                return dict(values, cpu="4", disk="20")
            if len(seen) == 2:
                return dict(values, disk="80", memory="-5")
            return dict(values, memory="2.5")

        with patch.object(plugin, "resource_form", side_effect=respond):
            name, flags = plugin.configure("work", item)
        self.assertEqual(name, "work")
        self.assertEqual(seen[0]["disk"], "64")
        self.assertIn("cannot shrink", seen[1]["error"])
        self.assertEqual(seen[1]["cpu"], "4")
        self.assertIn("Invalid memory", seen[2]["error"])
        self.assertEqual(flags, ["--cpu", "4", "--memory", "2.5", "--disk", "80"])
        self.ask.assert_called_once()

    def test_form_translation_opt_out(self):
        self.mock(patch.object(plugin, "translation_default", return_value=True))
        with patch.object(
            plugin, "resource_form", side_effect=lambda v: dict(v, translation=False)
        ):
            self.assertEqual(plugin.configure("work"), ("work", ["--vz-rosetta=false"]))

    def test_cancel_form(self):
        self.run_cmd.return_value = "cancel"
        self.vm("create")
        self.assertEqual(self.run_cmd.call_args.args[0], "/usr/bin/osascript")
        self.assertEqual(self.run_cmd.call_count, 1)

    def test_failure(self):
        self.run_cmd.side_effect = [json.dumps(UP), plugin.Error("stop failed")]
        self.vm("stop", code=1)
        self.report.assert_called_once_with("stop failed", alert=True)

    def test_no_false_success(self):
        self.run_cmd.return_value = json.dumps(UP)
        self.vm("stop", code=1)
        self.assertTrue(self.report.call_args.kwargs["alert"])

    def test_busy(self):
        folder = self.home / "Library/Caches/colima-xbar"
        folder.mkdir(parents=True)
        with (folder / "work.lock").open("a") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            self.vm("start", code=1)
            self.run_cmd.assert_not_called()

    def test_themes(self):
        self.run_cmd.return_value = json.dumps([dict(UP, runtime="containerd")])
        with patch.object(plugin, "IN_SWIFTBAR", False):
            for theme in ("default", "sf_simple", "text"):
                self.script = f"colima-plugin.{theme}.30s.py"
                expected = "Colima ●" if theme == "text" else "⬢"
                self.assertEqual(self.invoke().splitlines()[0], expected)
        self.assertEqual(self.run_cmd.call_args_list, [LIST] * 3)

    def test_invalid_json(self):
        self.run_cmd.return_value = "invalid"
        self.assertIn("Invalid JSON", self.invoke())

    def test_bad_docker(self):
        self.run_cmd.side_effect = [
            json.dumps(UP),
            plugin.Error("not ready\n| bash=bad"),
        ]
        menu = self.invoke()
        self.assertIn("--Stop", menu)
        self.assertNotIn("| bash=bad", menu)

    def test_environment(self):
        with patch.dict(
            os.environ,
            DOCKER_HOST="remote",
            DOCKER_CONTEXT="other",
            COLIMA_PROFILE="other",
        ):
            self.assertFalse(
                set(plugin.environment())
                & {"DOCKER_CONTEXT", "DOCKER_HOST", "COLIMA_PROFILE"}
            )

    def test_reject_options(self):
        self.assertFalse(plugin.valid_target("--all"))
        self.invoke("--vm", "bad|value", "--vm-action", "stop", code=1)
        self.run_cmd.assert_not_called()

    def test_stopped_polls_only_colima(self):
        self.run_cmd.return_value = json.dumps(STOP)
        menu = self.invoke()
        self.assertIn("Start work |", menu)
        self.assertNotIn("Images", menu)
        self.assertEqual(self.run_cmd.call_args_list, [LIST])

    def test_ports(self):
        loopback = socket.inet_ntoa(socket.INADDR_LOOPBACK.to_bytes(4, "big"))
        bindings = (
            f"0.0.0.0:8080->80/tcp, [::]:8080->80/tcp, {loopback}:9090->90/tcp, 53/udp"
        )
        self.assertEqual(plugin.local_ports(bindings), [8080, 9090])
        self.assertEqual(plugin.local_ports("10.0.0.5:2222->22/tcp"), [])

    def test_browser_only_opens_local_ports(self):
        args = ("--vm", "work", "--tool", "browser", "--target")
        self.run_cmd.return_value = json.dumps(UP)
        self.invoke(*args, "8080")
        executable, address = self.run_cmd.call_args.args
        self.assertEqual(executable, "/usr/bin/open")
        url = urlsplit(address)
        self.assertEqual(
            socket.inet_aton(url.hostname or ""),
            socket.INADDR_LOOPBACK.to_bytes(4, "big"),
        )
        self.assertEqual((url.scheme, url.port), ("http", 8080))
        for invalid in ("0", "65536", "80@example.org"):
            self.run_cmd.reset_mock()
            self.invoke(*args, invalid, code=1)
            self.assertEqual(self.run_cmd.call_args_list, [LIST])

    def test_cache_and_reload(self):
        self.run_cmd.side_effect = [json.dumps(UP), "", "[]", json.dumps(UP), ""]
        menu = self.invoke()
        self.invoke()
        self.assertEqual(self.run_cmd.call_count, 5)
        self.run_cmd.side_effect = [json.dumps(UP)]
        self.click(next(s for s in menu.splitlines() if "Reload images" in s))
        self.assertFalse(plugin.cache_path("work", "images").exists())

    def test_swiftbar_refresh_with_changing_profile_and_docker_children(self):
        def indent(line):
            return len(line) - len(line.lstrip("-"))

        web = json.dumps(dict(Names="web", State="running", ID="ab12"))
        image = json.dumps(dict(Repository="demo", Tag="latest"))
        for version in ("2.1.0", "2.1.1"):
            with (
                self.subTest(version=version),
                patch.object(plugin, "IN_SWIFTBAR", True),
                patch.dict(os.environ, SWIFTBAR_VERSION=version),
            ):
                self.invoke("--language", "zh-Hans")
                self.run_cmd.side_effect = [
                    json.dumps(STOP),
                    json.dumps(UP),
                    web,
                    image,
                    json.dumps(UP),
                    "",
                    json.dumps(STOP),
                ]
                stopped, running, empty, again = [self.invoke() for _ in range(4)]
                self.assertEqual(stopped, again)
                self.assertIn("work · 设置与诊断 | fold=true", stopped)
                self.assertIn("work · 运行中 docker+k3s | fold=true", running)
                self.assertIn("--停止 |", running)
                self.assertIn("--容器（0/0 运行中）\n", empty)
                for menu in (stopped, running, empty):
                    lines = menu.splitlines()
                    for parent, child in zip(lines, lines[1:]):
                        if "---" in (parent, child):
                            continue
                        if indent(child) > indent(parent):
                            self.assertTrue(parent.endswith(" | fold=true"), parent)

    def test_native_submenus_and_manual_fold(self):
        self.run_cmd.return_value = json.dumps(STOP)
        with patch.dict(os.environ, SWIFTBAR_VERSION="2.1.2"):
            with patch.object(plugin, "IN_SWIFTBAR", True):
                self.assertNotIn("fold=true", self.invoke())
                self.script = self.script.replace(".30s.", ".30s.fold.")
                self.assertIn(
                    "work · Settings and diagnostics | fold=true", self.invoke()
                )
            with patch.object(plugin, "IN_SWIFTBAR", False):
                self.assertNotIn("fold=true", self.invoke())

    def test_swiftbar_symbol(self):
        with patch.object(plugin, "IN_SWIFTBAR", True):
            self.run_cmd.return_value = json.dumps(STOP)
            menu = self.invoke()
            self.assertEqual(menu.splitlines()[0], " | sfimage=cube")
            self.assertNotIn("color=", menu)
            self.assertNotIn("sfconfig=", menu)
            self.run_cmd.return_value = json.dumps([STOP, dict(OTHER, runtime="none")])
            menu = self.invoke()
            self.assertEqual(menu.splitlines()[0], " | sfimage=cube.fill")
            self.assertNotIn("color=", menu)

    def test_empty_menu_is_neutral(self):
        self.run_cmd.return_value = ""
        with patch.object(plugin, "IN_SWIFTBAR", False):
            self.assertEqual(self.invoke().splitlines()[0], "⬡")
            self.script = "colima-plugin.30s.text.py"
            self.assertEqual(self.invoke().splitlines()[0], "Colima ○")

    def test_logs_scoped(self):
        self.run_cmd.return_value = json.dumps(UP)
        with patch.object(plugin, "terminal") as term:
            self.invoke("--vm", "work", "--tool", "logs", "--target", "abcdef")
            term.assert_called_once_with(
                "docker",
                "--context",
                "colima-work",
                "logs",
                "--tail",
                "150",
                "--follow",
                "abcdef",
            )

    def test_prune_cancelled(self):
        socket = "unix://" + str(self.home / ".colima/work/docker.sock")
        self.run_cmd.side_effect = [json.dumps(UP), socket, "sha256:123"]
        self.ask.side_effect = plugin.Cancelled()
        self.invoke("--vm", "work", "--tool", "prune")
        self.assertEqual(self.run_cmd.call_count, 3)

    def test_prune_refuses_other_endpoint(self):
        self.run_cmd.side_effect = [json.dumps(UP), "ssh://other"]
        self.invoke("--vm", "work", "--tool", "prune", code=1)
        self.ask.assert_not_called()

    def test_prune_drift(self):
        socket = "unix://" + str(self.home / ".colima/work/docker.sock")
        self.run_cmd.side_effect = [json.dumps(UP), socket, "a", socket, "a\nb"]
        self.invoke("--vm", "work", "--tool", "prune", code=1)
        self.assertEqual(self.run_cmd.call_count, 5)

    def test_prune_is_limited_to_dangling(self):
        socket = "unix://" + str(self.home / ".colima/work/docker.sock")
        self.run_cmd.side_effect = [
            json.dumps(UP),
            socket,
            "a",
            socket,
            "a",
            "Reclaimed 1MB",
        ]
        self.invoke("--vm", "work", "--tool", "prune")
        self.ask.assert_called_once()
        self.run_cmd.assert_called_with(
            "docker",
            "--context",
            "colima-work",
            "image",
            "prune",
            "--force",
            timeout=600,
        )

    def test_verbose_menu_keeps_saved_options(self):
        self.run_cmd.return_value = json.dumps(STOP)
        menu = self.invoke()
        line = next(s for s in menu.splitlines() if "Start with verbose" in s)
        self.run_cmd.side_effect = [json.dumps(STOP), "", json.dumps(UP)]
        self.click(line)
        args = self.run_cmd.call_args_list[-2].args
        self.assertEqual(
            args, ("colima", "start", "--profile", "work", "--very-verbose")
        )

    def test_translation_toggle(self):
        for action, value in [("enable", "true"), ("disable", "false")]:
            stopped = json.dumps(STOP)
            self.run_cmd.side_effect = [stopped, stopped, "", json.dumps(UP)]
            with patch.object(plugin, "translation_status", return_value="available"):
                self.vm(action)
            self.assertIn("--vz-rosetta=" + value, self.run_cmd.call_args_list[-2].args)
        self.assertEqual(self.ask.call_count, 2)

    def test_toggle_cancel(self):
        self.run_cmd.return_value = json.dumps(STOP)
        self.ask.side_effect = plugin.Cancelled()
        self.vm("disable")
        self.run_cmd.assert_called_once_with("colima", "list", "--json")

    def test_toggle_stale(self):
        self.run_cmd.side_effect = [json.dumps(STOP), json.dumps(UP)]
        self.vm("disable", code=1)
        self.assertEqual(self.run_cmd.call_count, 2)

    def test_probe_only(self):
        with patch.object(sys, "platform", "darwin"):
            self.run_cmd.side_effect = ["tools", "available"]
            self.invoke("--diagnostic", "probe")
        self.assertIn("Apple reports", self.report.call_args.args[0])
        self.assertIn("VZLinuxRosettaDirectoryShare", self.run_cmd.call_args.args[-1])

    def test_probe_unavailable(self):
        with patch.object(sys, "platform", "darwin"):
            self.run_cmd.side_effect = plugin.Error("No toolchain")
            self.assertIn("unknown", plugin.translation_status())

    def test_success_with_warning_is_quiet(self):
        warning = "Unable to enable Rosetta: Rosetta2 is not installed"
        self.run_cmd.side_effect = [json.dumps(STOP), warning, json.dumps(UP)]
        with patch.object(plugin, "translation_status") as probe:
            self.vm("start")
        self.report.assert_not_called()
        probe.assert_not_called()

    def test_progress_during_commands(self):
        for action, before, after, phase in [
            ("start", STOP, UP, "Starting"),
            ("stop", UP, STOP, "Stopping"),
            ("restart", UP, UP, "Restarting"),
        ]:
            self.run_cmd.side_effect = [json.dumps(before), "", json.dumps(after)]
            with patch.object(plugin, "request_refresh") as refresh:
                refresh.side_effect = lambda: self.assertEqual(
                    plugin.active_phases(), {"work": phase}
                )
                self.vm(action)
                refresh.assert_called_once()
            self.assertEqual(plugin.active_phases(), {})
        self.report.assert_not_called()

    def test_busy_overrides_stale_stopped_state(self):
        with patch.object(plugin, "active_phases", return_value={"work": "Starting"}):
            self.run_cmd.return_value = json.dumps(STOP)
            with patch.object(plugin, "IN_SWIFTBAR", True):
                menu = self.invoke()
            self.assertTrue(menu.startswith("Starting… | sfimage=hourglass"))
            self.assertIn("work · Starting", menu)
            self.assertNotIn("--vm-action start ", menu)
            self.assertNotIn("--vm-action delete ", menu)
            self.run_cmd.assert_called_once_with("colima", "list", "--json")

    def test_progress_before_new_vm_is_listed(self):
        with patch.object(plugin, "active_phases", return_value={"fresh": "Starting"}):
            self.run_cmd.side_effect = plugin.Error("temporarily unavailable")
            self.assertIn("fresh · Starting", self.invoke())

    def test_swiftbar_refresh_by_name(self):
        with (
            patch.object(plugin, "IN_SWIFTBAR", True),
            patch.object(sys, "platform", "darwin"),
            patch.object(sys, "argv", ["colima-plugin.sf_simple.10s"]),
        ):
            plugin.request_refresh()
        self.assertEqual(
            self.run_cmd.call_args.args[-1],
            "swiftbar://refreshplugin?name=colima-plugin",
        )

    def test_macos_27_default(self):
        with (
            patch.object(sys, "platform", "darwin"),
            patch.object(plugin.platform, "machine", return_value="arm64"),
            patch.object(plugin.platform, "mac_ver", return_value=("27.0.1",)),
        ):
            self.assertIs(plugin.translation_default(), True)
        self.ask.assert_not_called()

    def test_intel_does_not_enable_vz_translation(self):
        self.run_cmd.return_value = "0"
        with (
            patch.object(sys, "platform", "darwin"),
            patch.object(plugin.platform, "machine", return_value="x86_64"),
            patch.object(plugin.platform, "mac_ver", return_value=("27.1",)),
        ):
            self.assertIsNone(plugin.translation_default())
        self.ask.assert_not_called()

    def test_older_macos_offers_choice(self):
        with (
            patch.object(sys, "platform", "darwin"),
            patch.object(plugin.platform, "machine", return_value="arm64"),
            patch.object(plugin.platform, "mac_ver", return_value=("26.0",)),
        ):
            self.assertIs(plugin.translation_default(), False)
        self.ask.assert_not_called()

    def test_view_log_without_profile(self):
        plugin.save_log("work", ["colima", "start"], "info", "ok")
        self.invoke("--vm", "work", "--diagnostic", "latest")
        self.run_cmd.assert_called_once_with(
            "/usr/bin/open", "-t", str(plugin.log_path("work"))
        )

    def test_shrink_recovery(self):
        plugin.save_log("work", ["colima", "start"], SHRINK, "exited 1")
        stopped = json.dumps(STOP)
        self.run_cmd.side_effect = [stopped, stopped, stopped, "", json.dumps(UP)]
        line = next(s for s in self.invoke().splitlines() if "Keep 150 GiB" in s)
        self.click(line)
        self.ask.assert_called_once()
        args = self.run_cmd.call_args_list[-2].args
        self.assertIn("--root-disk", args)
        self.assertEqual(args[args.index("--root-disk") + 1], "150")
        self.assertNotIn("--disk", args)
        self.assertNotIn("delete", args)

    def test_recovery_cancel(self):
        plugin.save_log("work", ["colima", "start"], SHRINK, "exited 1")
        self.run_cmd.return_value = json.dumps(STOP)
        self.ask.side_effect = plugin.Cancelled()
        self.vm("keep-root")
        self.assertEqual(self.run_cmd.call_args_list, [LIST])

    def test_detect_real_failure(self):
        error = plugin.startup_error("work", "exited 1", SHRINK, "log")
        self.assertIn("disk shrinking is not supported", str(error))
        self.assertNotIn("Rosetta", str(error))
        self.assertIn("--root-disk 150", str(error))

    def test_reject_mismatched_instance_or_growth(self):
        self.assertIsNone(plugin.shrink_sizes("default", SHRINK))
        self.assertIsNone(plugin.shrink_sizes("work", SHRINK.replace("150", "10")))
        ambiguous = SHRINK + SHRINK.replace("150", "80")
        self.assertIsNone(plugin.shrink_sizes("work", ambiguous))

    def test_failure_releases_lock_before_alert(self):
        def check_unlocked(*args, **kwargs):
            self.assertEqual(plugin.active_phases(), {})

        self.report.side_effect = check_unlocked
        self.run_cmd.side_effect = [json.dumps(STOP), plugin.Error("failure")]
        self.vm("start", code=1)
        self.report.assert_called_once()


SHRINK = (
    "level=warning Unable to enable Rosetta\n"
    "Resize instance colima-work's disk from 150GiB to 20GiB\n"
    "level=fatal disk shrinking is not supported\n"
    "level=fatal error starting vm: error at 'starting': exit status 1\n"
)


class TestLogCapture(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        env = patch.dict(os.environ, HOME=folder.name, COLIMA_HOME="")
        self.addCleanup(env.stop)
        env.start()
        self.args = ("colima", "start", "--profile", "work")

    def test_full_output_and_failure_summary(self):
        output = (
            "early details " + "a" * 2200 + "\n"
            "level=warning Unable to enable Rosetta: Rosetta2 is not installed\n"
            "level=fatal error starting vm\n"
            "other follow-up output\n"
        )
        with patch.object(plugin.subprocess, "run") as proc:
            proc.return_value.stdout = output
            proc.return_value.returncode = 1
            with patch.object(plugin, "translation_status", return_value="available"):
                with self.assertRaises(plugin.Error) as caught:
                    plugin.run(*self.args)
        self.assertEqual(proc.call_args.kwargs["stderr"], plugin.subprocess.STDOUT)
        self.assertIn("error starting vm", str(caught.exception))
        self.assertIn("is available", str(caught.exception))
        path = plugin.log_path("work")
        self.assertTrue(path.read_text().endswith(output))
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_timeout_retains_partial_log(self):
        error = plugin.subprocess.TimeoutExpired(self.args, 1, output=b"partial")
        with patch.object(plugin.subprocess, "run", side_effect=error):
            with self.assertRaisesRegex(plugin.Error, "timed out"):
                plugin.run(*self.args)
        self.assertIn("partial", plugin.log_path("work").read_text())

    def test_rotate_per_profile(self):
        for value in ("first", "second", "last"):
            plugin.save_log("work", self.args, value, "ok")
        path = plugin.log_path("work")
        self.assertIn("last", path.read_text())
        self.assertIn("second", path.with_suffix(".previous.log").read_text())
        self.assertFalse(plugin.log_path("default").exists())
        self.assertEqual(plugin.lima_path("work").parent.name, "colima-work")
        self.assertEqual(plugin.lima_path("default").parent.name, "colima")

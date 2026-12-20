#!/usr/bin/env python3
#
# Colima xbar/SwiftBar plugin, adapted by deepjia
#
# Copyright 2021-2024, Joe Block <jpb@unixorn.net>
#
# <xbar.title>Colima Control</xbar.title>
# <xbar.version>v2.4.2</xbar.version>
# <xbar.author>deepjia, Joe Block</xbar.author>
# <xbar.author.github>deepjia,unixorn</xbar.author.github>
# <xbar.desc>Control Colima VM</xbar.desc>
# <xbar.dependencies>python3,colima,docker</xbar.dependencies>
# <xbar.abouturl>https://github.com/deepjia/colima-xbar-plugin/</xbar.abouturl>
# <swiftbar.runInBash>false</swiftbar.runInBash>
#

import argparse
import platform
from urllib.parse import urlencode, urlunsplit
import fcntl
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import socket
import tempfile

# Launch Colima and Docker directly with argument vectors.
import subprocess  # nosec B404
import sys
import time

VERSION = "2.4.2"
IN_SWIFTBAR = "SWIFTBAR" in os.environ

# Let the host choose the foreground in both light and dark mode.
SYMBOLS = {
    "start": "sfimage=play",
    "stop": "sfimage=stop",
    "restart": "sfimage=arrow.clockwise",
    "edit": "sfimage=gear",
    "delete": "sfimage=trash",
    "ssh": "sfimage=terminal",
}


def menu_title(theme, running):
    if theme == "text":
        return "Colima ●" if running else "Colima ○"
    if IN_SWIFTBAR:
        return " | sfimage=cube.fill" if running else " | sfimage=cube"
    return "⬢" if running else "⬡"


class Error(Exception):
    """A failure that belongs in the menu or an action dialog."""


class Cancelled(Exception):
    pass


LANGUAGES = ("auto", "zh-Hans", "en")
LANGUAGE = "auto"
CHINESE = False


def preference():
    return Path.home() / "Library/Application Support/ColimaControl/language"


def read_language():
    try:
        value = preference().read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError):
        return "auto"
    return value if value in LANGUAGES else "auto"


def write_language(value):
    if value not in LANGUAGES:
        raise Error("Unsupported language")
    path = preference()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as f:
        f.write(value)
    os.replace(f.name, path)


def system_chinese():
    tag = os.getenv("LC_ALL") or os.getenv("LANG") or ""
    if sys.platform == "darwin":
        try:
            languages = run(
                "/usr/bin/defaults", "read", "-g", "AppleLanguages", timeout=2
            )
            first = re.search(r"[A-Za-z]{2,3}(?:[-_][A-Za-z0-9]+)*", languages)
            if first:
                tag = first.group()
        except Error:
            pass
    return tag.lower().replace("_", "-").split(".")[0].split("-")[0] == "zh"


def choose(english, chinese):
    return chinese if CHINESE else english


LABELS = {
    "unsupported": "不支持",
    "not installed": "未安装",
    "Starting": "启动中",
    "Start": "启动",
    "Stop": "停止",
    "Restart": "重启",
    "Kill": "强制终止",
    "Pause": "暂停",
    "Unpause": "恢复",
    "Rm": "删除",
    "Pull": "拉取",
    "Stopping": "停止中",
    "Restarting": "重启中",
    "Deleting": "删除中",
    "Stopped": "已停止",
    "Running": "运行中",
    "Unknown": "未知",
    "Broken": "异常",
    "Paused": "已暂停",
    "Created": "已创建",
    "Exited": "已退出",
    "Dead": "已失效",
    "Removing": "删除中",
    "Absent": "不存在",
    "Run command…": "执行命令…",
    "Edit and start…": "编辑并启动…",
    "Delete profile…": "删除实例…",
    "SSH in Terminal": "在终端中连接实例",
    "Check Linux x86_64 translation…": "检查 Linux x86_64 转译能力…",
    "Start with verbose logging": "启动并记录详细日志",
    "Enable VZ translation and start…": "开启 VZ 转译并启动…",
    "Disable VZ translation and start…": "关闭 VZ 转译并启动…",
    "Latest Colima log": "最近一次 Colima 日志",
    "Previous Colima log": "上一次 Colima 日志",
    "Lima host log": "Lima 宿主机日志",
    "Shell (sh)": "进入容器终端 (sh)",
    "Logs in Terminal": "在终端中查看日志",
    "Inspect": "查看详情",
    "Pull new image…": "拉取新镜像…",
    "Reload images": "刷新镜像列表",
    "Copy reference": "复制镜像引用",
    "Remove…": "删除…",
    "Disk usage…": "磁盘占用…",
    "Clean dangling images…": "清理悬空镜像…",
    "Create and start profile…": "创建并启动实例…",
    "Show Colima Control logs": "打开插件日志目录",
    "GiB RAM": "GiB 内存",
    "GiB data disk": "GiB 数据盘",
    "Enable": "开启",
    "Disable": "关闭",
    "Containers": "容器",
    "Images": "镜像",
    "container": "容器",
    "image": "镜像",
    "cpu": "CPU 核数",
    "memory": "内存",
    "disk": "数据盘容量",
}


def localized(text):
    return LABELS.get(text, text) if CHINESE else text


def group(label, has_children=True):
    # SwiftBar #515 clears the action of reused native submenu parents.
    # Inline folds use a separate click handler, including after a refresh.
    version = os.getenv("SWIFTBAR_VERSION", "").strip()
    affected = re.match(r"^v?2\.1\.[01](?!\d)", version)
    force_fold = "fold" in Path(sys.argv[0]).name.split(".")[1:]
    if IN_SWIFTBAR and has_children and (affected or force_fold):
        label += " | fold=true"
    print(label)


def language_menu():
    group(choose("Language / 简体中文", "语言 / Language"))
    for code, title in zip(
        LANGUAGES, (choose("System default", "跟随系统"), "简体中文", "English")
    ):
        mark = "✓ " if code == LANGUAGE else ""
        button(mark + title, 1, "default", "--language", code)
    print(choose("Refresh", "刷新") + " | refresh=true")


def environment():
    env = os.environ.copy()
    extra = [
        "/opt/homebrew/bin",
        "/usr/local/bin",
        "/opt/local/bin",
        "/usr/bin",
        "/bin",
        str(Path.home() / "bin"),
        str(Path.home() / "homebrew/bin"),
    ]
    paths = env.get("PATH", "").split(":") + extra
    env["PATH"] = ":".join(dict.fromkeys(p for p in paths if p))
    for key in (
        "COLIMA_PROFILE",
        "LIMA_INSTANCE",
        "DOCKER_CONTEXT",
        "DOCKER_HOST",
        "DOCKER_TLS_VERIFY",
        "DOCKER_CERT_PATH",
    ):
        env.pop(key, None)
    return env


ROSETTA_WARNING = "Unable to enable Rosetta"
PROBE = """
import Virtualization
#if arch(arm64)
if #available(macOS 13.0, *) {
    switch VZLinuxRosettaDirectoryShare.availability {
    case .installed: print("available")
    case .notInstalled: print("not installed")
    case .notSupported: print("unsupported")
    @unknown default: print("unknown")
    }
} else {
    print("unsupported")
}
#else
print("unsupported")
#endif
"""


def translation_status():
    """Query the host on demand only. Never install software or start a guest."""
    if sys.platform != "darwin":
        return "unsupported"
    try:
        run("/usr/bin/xcode-select", "-p", timeout=3)
        result = run("/usr/bin/xcrun", "swift", "-e", PROBE, timeout=45)
        if result in ("available", "unsupported", "not installed"):
            return result
    except Error:
        pass
    return "unknown"


def translation_note():
    status = translation_status()
    if status == "available":
        return choose(
            "Apple reports Linux x86_64 translation is available. "
            "Colima may still skip it. This check does not verify guest activation.",
            "Apple 报告宿主机支持 Linux x86_64 转译。Colima 可能跳过启用，仍需在虚拟机内确认。",
        )
    if status == "unknown":
        return choose(
            "Host check unavailable. The probe needs Swift command line tools. "
            "On Apple silicon, macOS 27 includes Linux translation.",
            "无法检测宿主机能力。检测需要 Swift 命令行工具。Apple 芯片 Mac 从 macOS 27 起内置 Linux 转译。",
        )
    return choose(
        f"Apple reports Linux x86_64 translation: {status}.",
        f"Linux x86_64 转译状态：{localized(status)}。",
    )


def log_dir():
    return Path.home() / "Library/Logs/ColimaControl"


def log_path(vm):
    return log_dir() / (profile(vm) + ".log")


def lima_path(vm):
    root = Path(os.getenv("COLIMA_HOME") or Path.home() / ".colima")
    return root / "_lima" / context(vm) / "ha.stderr.log"


def save_log(vm, args, output, outcome):
    path = log_path(vm)
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, delete=False
        ) as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S %z')}  {outcome}\n")
            f.write(shlex.join(args) + "\n\n" + output)
        if path.exists():
            path.replace(path.with_suffix(".previous.log"))
        os.replace(f.name, path)
        return choose(f"Log: {path}", f"日志：{path}")
    except OSError as exc:
        return choose(f"Cannot save log: {exc}", f"无法保存日志：{exc}")


def shrink_sizes(vm, output):
    """Accept only a single unambiguous Lima resize on the matching instance."""
    if "disk shrinking is not supported" not in output:
        return None
    pattern = (
        r"Resize instance "
        + re.escape(context(vm))
        + r"'s disk from ([1-9][0-9]{0,5})GiB to ([1-9][0-9]{0,5})GiB\b"
    )
    matches = set(re.findall(pattern, output))
    if len(matches) == 1:
        old, new = map(int, matches.pop())
        if old > new:
            return old, new
    return None


def recent_shrink(vm):
    try:
        with log_path(vm).open("rb") as f:
            f.seek(max(0, os.fstat(f.fileno()).st_size - 32768))
            return shrink_sizes(vm, f.read().decode(errors="replace"))
    except OSError:
        return None


def root_options(vm):
    sizes = recent_shrink(vm)
    if not sizes:
        raise Error(
            choose(
                "No shrink error in the latest log. Try verbose startup.",
                "最新日志里没有匹配的缩盘错误，请先尝试启动并记录详细日志。",
            )
        )
    old, new = sizes
    dialog(
        choose(
            f"{vm}: Lima refused to shrink the root disk from {old} to {new} GiB.\n"
            f"Start with --root-disk {old} to keep its existing size? "
            "Colima may persist this setting. The data disk setting is unchanged.",
            f"{vm} 的根盘无法从 {old} GiB 缩至 {new} GiB。\n按原容量启动（--root-disk {old}）？"
            "Colima 可能保存此设置。数据盘容量不变。",
        )
    )
    if recent_shrink(vm) != sizes:
        raise Error(
            choose(
                "Startup log changed. Review the latest log first.",
                "启动日志有变化，请重新查看最新日志。",
            )
        )
    return ["--root-disk", str(old), "--very-verbose"]


def startup_error(vm, outcome, output, location):
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    fatal = [line for line in lines if re.search(r"level=(fatal|error)\b", line)]
    other = [line for line in lines if "rosetta" not in line.lower()]
    specific = [line for line in fatal if "error starting vm: error at" not in line]
    reason = (
        specific or fatal or other or [choose("See log for details.", "请查看日志。")]
    )[-1]
    parts = [
        choose(f"{vm}: Colima {outcome}", f"{vm}：Colima {outcome}"),
        reason[-600:],
    ]
    sizes = shrink_sizes(vm, output)
    if sizes:
        old, new = sizes
        parts.append(
            choose(
                f"Lima cannot shrink the root disk from {old} to {new} GiB. "
                f"Use Diagnostics → Keep {old} GiB root disk and start, "
                f"or run colima start --profile {vm} --root-disk {old}.",
                f"根盘无法从 {old} GiB 缩至 {new} GiB。请在“诊断”中选择“保留 {old} GiB 根盘并启动”，"
                f"或运行 colima start --profile {vm} --root-disk {old}。",
            )
        )
    elif ROSETTA_WARNING in output:
        parts.append(
            choose("Separate Rosetta warning. ", "另有 Rosetta 警告。")
            + translation_note()
        )
    if lima_path(vm).is_file():
        parts.append(
            choose(
                "See Diagnostics → Lima host log for the VM error.",
                "可在“诊断 → Lima 宿主机日志”中查看虚拟机错误。",
            )
        )
    parts.append(location)
    return Error("\n\n".join(parts))


def run(executable, *params, timeout=8):
    args = (executable, *params)
    vm = None
    if executable == "colima" and len(params) >= 3:
        action, option, name, *_ = params
        if option == "--profile" and action in ("start", "restart", "stop", "delete"):
            vm = name
    try:
        # Callers select the executable. No shell interprets user arguments.
        result = subprocess.run(  # nosec B603
            args,
            env=environment(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT if vm is not None else subprocess.PIPE,
            text=True,
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        if vm is not None:
            output = exc.stdout or ""
            if isinstance(output, bytes):
                output = output.decode(errors="replace")
            outcome = choose(
                f"timed out after {timeout}s. Check status before retrying.",
                f"{timeout} 秒后超时，请检查状态再重试。",
            )
            raise startup_error(
                vm, outcome, output, save_log(vm, args, output, outcome)
            )
        raise Error(
            choose(
                f"{executable} timed out after {timeout}s. Check status first.",
                f"{executable} 在 {timeout} 秒后超时。请检查状态再重试。",
            )
        )
    except OSError as exc:
        raise Error(f"{executable}: {exc}")
    if vm is not None:
        outcome = choose(
            f"exited {result.returncode}", f"已退出，退出码 {result.returncode}"
        )
        location = save_log(vm, args, result.stdout, outcome)
        if result.returncode:
            raise startup_error(vm, outcome, result.stdout, location)
    elif result.returncode:
        detail = "\n".join(filter(None, [result.stdout, result.stderr])).strip()
        raise Error(
            choose(
                f"{executable} exited {result.returncode}: {detail[-700:]}",
                f"{executable} 已退出，退出码 {result.returncode}：{detail[-700:]}",
            )
        )
    return result.stdout.strip()


def diagnostics(vm, action):
    if action == "probe":
        report(translation_note(), alert=True)
        return
    if action == "folder":
        log_dir().mkdir(mode=0o700, parents=True, exist_ok=True)
        return run("/usr/bin/open", str(log_dir()))
    if action == "lima-log":
        path = lima_path(vm)
    else:
        path = log_path(vm)
        if action == "previous":
            path = path.with_suffix(".previous.log")
    if not path.is_file():
        raise Error(choose(f"No log yet: {path}", f"暂无日志：{path}"))
    run("/usr/bin/open", "-t", str(path))


def diagnostic_menu(vm, stopped):
    group(choose("--Diagnostics", "--诊断"))
    button("Check Linux x86_64 translation…", 2, vm, "--diagnostic", "probe")
    if stopped:
        sizes = recent_shrink(vm)
        if sizes:
            button(
                choose(
                    f"Keep {sizes[0]} GiB root disk and start…",
                    f"保留 {sizes[0]} GiB 根盘并启动…",
                ),
                2,
                vm,
                "--vm-action",
                "keep-root",
            )
        button("Start with verbose logging", 2, vm, "--vm-action", "verbose")
        button("Enable VZ translation and start…", 2, vm, "--vm-action", "enable")
        button("Disable VZ translation and start…", 2, vm, "--vm-action", "disable")
    for label, action in (
        ("Latest Colima log", "latest"),
        ("Previous Colima log", "previous"),
        ("Lima host log", "lima-log"),
    ):
        button(label, 2, vm, "--diagnostic", action)


def rows(raw):
    if not raw:
        return []
    try:
        records = (
            json.loads(raw)
            if raw.startswith("[")
            else [json.loads(line) for line in raw.splitlines() if line.strip()]
        )
    except ValueError as exc:
        raise Error(choose(f"Invalid JSON: {exc}", f"JSON 格式错误：{exc}"))
    if not all(isinstance(item, dict) for item in records):
        raise Error(choose("Expected JSON objects", "预期返回 JSON 对象"))
    return records


def profile(name):
    if (
        not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", name)
        or name == "colima"
        or name.startswith("colima-")
    ):
        raise Error(
            choose(
                "Use a short Colima profile name, e.g. default or work.",
                "请使用简短的 Colima 实例名，例如 default 或 work。",
            )
        )
    return name


def instances():
    result = {}
    for item in rows(run("colima", "list", "--json")):
        name = profile(str(item.get("name") or ""))
        result[name] = item
    return result


def state(item):
    return str(item.get("status") or "unknown").strip().lower()


def docker_enabled(item):
    return str(item.get("runtime") or "docker").lower().split("+")[0] == "docker"


def docker(vm, *args, timeout=4):
    return run("docker", "--context", context(vm), *args, timeout=timeout)


# Data goes through argv, never through AppleScript source or a host shell.
def dialog(message, initial=None):
    script = """
    on run argv
        try
            if (count argv) is 2 then
                set reply to display dialog (item 1 of argv) ¬
                    default answer (item 2 of argv) with title "Colima"
                return "OK:" & (text returned of reply)
            else
                display dialog (item 1 of argv) ¬
                    buttons {"Cancel", "Continue"} default button "Cancel" ¬
                    cancel button "Cancel" with title "Colima" with icon caution
                return "OK:"
            end if
        on error number -128
            return "CANCEL"
        end try
    end run
    """
    if CHINESE:
        script = script.replace('"Cancel"', '"取消"').replace('"Continue"', '"继续"')
    args = [] if initial is None else [initial]
    value = run("/usr/bin/osascript", "-e", script, "--", message, *args, timeout=300)
    if not value.startswith("OK:"):
        raise Cancelled()
    return value[3:].strip()


def report(message, alert=False):
    verb = (
        'display alert "Colima" message (item 1 of argv)'
        if alert
        else 'display notification (item 1 of argv) with title "Colima"'
    )
    try:
        run(
            "/usr/bin/osascript",
            "-e",
            f"on run argv\n{verb}\nend run",
            "--",
            message[:1800],
            timeout=120,
        )
    except Error:
        print(message, file=sys.stderr)


# AppKit is built into macOS. Only JSON data crosses the process boundary.
FORM = r"""
ObjC.import('AppKit')
function run(argv) {
    const config = JSON.parse(argv[0])
    const t = (en, zh) => config.chinese ? zh : en
    const app = $.NSApplication.sharedApplication
    // osascript may start as a background process under a menu bar host.
    app.setActivationPolicy(1)
    app.finishLaunching
    const alert = $.NSAlert.alloc.init
    alert.messageText = config.create
        ? t('Create Colima profile', '创建 Colima 实例')
        : t('Edit ', '编辑实例 ') + config.name
    alert.informativeText = config.error || (config.create
        ? t('Leave resource fields blank to use Colima defaults.',
            '资源参数留空时使用 Colima 默认值。')

        : t('Blank fields keep their current values.', '留空表示保留原值。'))
    const panel = $.NSView.alloc.initWithFrame($.NSMakeRect(0, 0, 360, 218))
    function label(text, x, y, w) {
        const field = $.NSTextField.labelWithString(text)
        field.frame = $.NSMakeRect(x, y, w, 20)
        field.textColor = $.NSColor.secondaryLabelColor
        panel.addSubview(field)
        return field
    }
    const controls = {}
    const editable = []
    function row(key, title, y, hint, unit) {
        label(title, 0, y + 1, 105)
        if (key === 'name' && !config.create) {
            label(config.name, 108, y + 1, 245)
            return
        }
        const field = $.NSTextField.alloc.initWithFrame($.NSMakeRect(108, y, 245, 24))
        field.stringValue = config[key]
        field.placeholderString = hint
        field.enabled = true
        field.selectable = true
        field.editable = true
        editable.push(field)
        if (unit) {
            field.frame = $.NSMakeRect(108, y, 162, 24)
            label(unit, 280, y + 1, 76)
        }
        controls[key] = field
        panel.addSubview(field)
    }
    row('name', t('Profile', '实例名称'), 190, 'default', '')
    row('cpu', 'CPU', 155, t('Default', '默认'), t('cores', '核'))
    row('memory', t('Memory', '内存'), 120, t('Default', '默认'), 'GiB')
    row('disk', t('Data disk', '数据盘'), 85, t('Default', '默认'), 'GiB')
    const warning = label(
        t('The data disk can grow but cannot shrink in place.',
          '数据盘可以扩容，扩容后无法原地缩小。'), 0, 55, 360)
    warning.font = $.NSFont.systemFontOfSize(12)
    let box
    if (config.translation !== null) {
        box = $.NSButton.alloc.initWithFrame($.NSMakeRect(0, 16, 360, 24))
        box.setButtonType(3)
        box.title = t('Enable x86_64 Linux translation (VZ)', '启用 x86_64 Linux 转译（VZ）')
        box.state = config.translation ? 1 : 0
        panel.addSubview(box)
        editable.push(box)
    } else {
        label(t('Root disk settings are unchanged.', '根盘设置保持不变。'), 0, 16, 360)
    }
    for (let i = 1; i < editable.length; i++) {
        editable[i - 1].nextKeyView = editable[i]
    }
    alert.accessoryView = panel
    alert.addButtonWithTitle(config.create
        ? t('Create & Start', '创建并启动')
        : t('Apply & Start', '应用并启动'))
    alert.addButtonWithTitle(t('Cancel', '取消'))
    alert.addButtonWithTitle(t('Step by step…', '分步输入…'))
    // NSAlert attaches its accessory controls when it lays out the panel.
    alert.layout
    const win = alert.window
    win.becomesKeyOnlyIfNeeded = false
    win.initialFirstResponder = editable[0]
    win.makeKeyAndOrderFront(null)
    $.NSRunningApplication.currentApplication.activateWithOptions(3)
    // Activation completes on the main run loop, after the menu closes.
    for (let i = 0; i < 30 && !win.isKeyWindow; i++) {
        if (i % 5 === 0) {
            app.activateIgnoringOtherApps(true)
            win.makeKeyAndOrderFront(null)
        }
        $.NSRunLoop.currentRunLoop.runUntilDate(
            $.NSDate.dateWithTimeIntervalSinceNow(0.05))
    }
    if (!win.isKeyWindow) win.makeKeyWindow
    win.makeFirstResponder(editable[0])
    editable[0].selectText(null)
    const ready = win.isKeyWindow && !editable[0].currentEditor.isNil()
    if (config.check) {
        if (editable[0].currentEditor.isNil()) {
            throw Error('No initial editor, key=' + win.isKeyWindow + ', active=' + app.isActive)
        }
        config.focus = {key: win.isKeyWindow, active: app.isActive}
        // CI edits the actual AppKit field editor, not the model values.
        for (const key of Object.keys(config.check)) {
            const field = controls[key]
            if (!win.makeFirstResponder(field)) throw Error('Focus failed: ' + key)
            field.selectText(null)
            const editor = field.currentEditor
            if (!editor || editor.isNil()) {
                throw Error('Missing editor: ' + key + ', key=' + win.isKeyWindow
                    + ', active=' + app.isActive + ', visible=' + win.isVisible
                    + ', attached=' + !field.window.isNil() + ', first='
                    + ObjC.unwrap(win.firstResponder.className))
            }
            editor.insertTextReplacementRange($(config.check[key]), editor.selectedRange)
        }
    } else if (!ready) {
        // Never leave the user at a visible but unresponsive form.
        config.stepwise = true
    } else {
        const result = alert.runModal
        if (result === 1002) config.stepwise = true
        else if (result !== 1000) return 'cancel'
    }
    win.makeFirstResponder(win)
    win.orderOut(null)
    for (const key of Object.keys(controls)) {
        config[key] = ObjC.unwrap(controls[key].stringValue).trim()
    }
    if (box) config.translation = Number(box.state) === 1
    return JSON.stringify(config)
}
"""


def resource_form(values):
    result = run(
        "/usr/bin/osascript",
        "-l",
        "JavaScript",
        "-e",
        FORM,
        "--",
        json.dumps(dict(values, chinese=CHINESE)),
        timeout=600,
    )
    if result == "cancel":
        raise Cancelled()
    fields = json.loads(result)
    fields.pop("chinese", None)
    return fields


def stepwise_form(values):
    fields = values.copy()
    error = fields.pop("error", "")
    prompts = {
        "cpu": choose("CPU cores", "CPU 核数"),
        "memory": choose("Memory (GiB)", "内存（GiB）"),
        "disk": choose("Data disk (GiB, cannot shrink)", "数据盘（GiB，无法缩小）"),
    }
    if fields["create"]:
        prompts = {"name": choose("Profile name", "实例名称"), **prompts}
    for key, title in prompts.items():
        prefix = error + "\n" if error else ""
        fields[key] = dialog(prefix + title, fields[key])
        error = ""
    return fields


def configure(vm, item=None):
    creating = item is None
    current = item or {}
    units = {"cpu": ("cpus", 1), "memory": ("memory", 2**30), "disk": ("disk", 2**30)}
    original = {}
    for field, (key, scale) in units.items():
        value = current.get(key)
        original[field] = (
            f"{value / scale:g}" if isinstance(value, (int, float)) else ""
        )
    default = translation_default() if creating else None
    form = dict(original, name=vm, create=creating, translation=default)
    while True:
        if not form.get("stepwise"):
            form = resource_form(form)
        if form.get("stepwise"):
            form = stepwise_form(form)
        options = []
        growth = None
        try:
            name = profile(form["name"] or "default") if creating else vm
            for field in units:
                raw = form[field]
                if not raw or raw == original[field]:
                    continue
                pattern = r"[0-9]+(?:\.[0-9]+)?" if field == "memory" else r"[0-9]+"
                if len(raw) > 12 or not re.fullmatch(pattern, raw) or float(raw) <= 0:
                    kind = "正数" if field == "memory" else "正整数"
                    raise Error(
                        choose(
                            f"Invalid {field}. Enter a positive "
                            + ("number." if field == "memory" else "whole number."),
                            f"{localized(field)}输入无效。请填写{kind}。",
                        )
                    )
                if field == "disk" and not creating:
                    old = current.get("disk")
                    if not isinstance(old, (int, float)) or old <= 0:
                        raise Error(
                            choose(
                                "Size unknown. Leave Data disk blank.",
                                "当前容量未知，请将数据盘留空以保持原值。",
                            )
                        )
                    if int(raw) * 2**30 < old:
                        raise Error(
                            choose(
                                "Data disk cannot shrink. Keep or increase it.",
                                "数据盘无法缩小，请保留原容量或扩容。",
                            )
                        )
                    if int(raw) * 2**30 == old:
                        continue
                    growth = f"{old / 2**30:g} GiB → {int(raw)} GiB"
                options.extend(["--" + field, raw])
        except Error as exc:
            form["error"] = str(exc)
            continue
        if growth:
            dialog(
                choose(
                    f"{vm} · Expand data disk?\n{growth}\n"
                    "This cannot be undone in place. Shrinking later requires "
                    "migrating your data to another disk. Continue and start?",
                    f"{vm} · 确认扩容数据盘？\n{growth}\n扩容后无法原地缩小。如需缩小，必须将数据迁移到其他磁盘。继续扩容并启动吗？",
                )
            )
        if creating and default is not None:
            if form["translation"]:
                options.extend(["--vm-type=vz", "--vz-rosetta"])
            elif default:
                options.append("--vz-rosetta=false")
        return name, options


def context(vm):
    return "colima" if vm == "default" else "colima-" + profile(vm)


def cache_path(vm, key):
    base = Path.home() / "Library/Caches/colima-xbar"
    return base / (profile(vm) + "." + key + ".json")


def invalidate(vm):
    try:
        cache_path(vm, "images").unlink(missing_ok=True)
    except OSError:
        pass


def image_inventory(vm):
    path = cache_path(vm, "images")
    try:
        age = time.time() - path.stat().st_mtime
        if 0 <= age < 120:
            return rows(path.read_text())
    except (OSError, Error, UnicodeError):
        pass
    data = rows(docker(vm, "image", "ls", "--format", "{{json .}}"))
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as f:
            json.dump(data, f)
        os.replace(f.name, path)
    except OSError:
        pass  # A read-only cache must not break the menu.
    return data


def terminal(*args):
    exe = shutil.which(args[0], path=environment()["PATH"])
    if not exe:
        raise Error(choose(f"Cannot find {args[0]}", f"找不到 {args[0]}"))
    # Use the resolved executable even if Terminal has a different search path.
    command = shlex.join([exe, *args[1:]])
    script = """on run argv
        tell application "Terminal"
            activate
            do script (item 1 of argv)
        end tell
    end run"""
    run("/usr/bin/osascript", "-e", script, "--", command, timeout=30)


def clean_dangling(vm):
    ctx = context(vm)

    # Restrict bulk cleanup to the expected local Colima socket.
    def candidates():
        endpoint = run(
            "docker",
            "context",
            "inspect",
            ctx,
            "--format",
            "{{.Endpoints.docker.Host}}",
        )
        root = Path(os.getenv("COLIMA_HOME") or Path.home() / ".colima")
        sockets = [root / vm / "docker.sock"]
        if vm == "default":
            sockets.append(root / "docker.sock")
        if endpoint not in {"unix://" + str(path) for path in sockets}:
            raise Error(
                choose(
                    f"Unexpected socket for {ctx}. Cleanup cancelled.",
                    f"{ctx} 的连接地址与预期不符，清理已取消。",
                )
            )
        ids = docker(vm, "image", "ls", "--filter", "dangling=true", "--no-trunc", "-q")
        return sorted(set(ids.split()))

    before = candidates()
    if not before:
        report(choose(f"{ctx}: no dangling images.", f"{ctx} 没有悬空镜像。"))
        return
    preview = ", ".join(i.split(":")[-1][:12] for i in before[:8])
    if len(before) > 8:
        preview += ", …"
    dialog(
        choose(
            f"Context: {ctx}\n{len(before)} dangling candidates: {preview}\n"
            "Remove all unused dangling images at execution time?\n"
            "Tagged images, containers and volumes are excluded.\n"
            f"docker --context {ctx} image prune",
            f"Docker 上下文：{ctx}\n发现 {len(before)} 个候选镜像：{preview}\n确认清理执行时所有未使用的悬空镜像？"
            f"带标签的镜像、容器和数据卷将保留。\ndocker --context {ctx} image prune",
        )
    )
    if before != candidates():
        raise Error(
            choose(
                "Image list changed. Review the candidates again.",
                "镜像列表发生变化，请重新确认。",
            )
        )
    result = docker(vm, "image", "prune", "--force", timeout=600)
    report(
        f"{ctx}: "
        + (result.splitlines() or [choose("Cleanup finished", "清理完成")])[-1],
        alert=True,
    )


def tools_action(vm, cli):
    task = cli.tool
    if task == "prune":
        return clean_dangling(vm)
    if task == "refresh":
        return
    if task == "disk":
        report(f"{context(vm)}\n" + docker(vm, "system", "df", timeout=30), alert=True)
        return
    if task == "ssh":
        return terminal("colima", "ssh", "--profile", vm)
    if task == "browser":
        port = cli.target or ""
        if not port.isascii() or not port.isdigit() or not 0 < int(port) <= 65535:
            raise Error(choose("Invalid local TCP port.", "本地 TCP 端口无效。"))
        host = socket.inet_ntoa(socket.INADDR_LOOPBACK.to_bytes(4, "big"))
        # Only the numeric port varies. The service is on the local machine.
        url = urlunsplit(("http", f"{host}:{int(port)}", "/", "", ""))
        return run("/usr/bin/open", url)
    if not valid_target(cli.target):
        raise Error(choose("Invalid target.", "操作目标无效。"))
    if task == "copy":
        # A fixed executable reads the image reference on stdin.
        subprocess.run(  # nosec B603
            ["/usr/bin/pbcopy"], input=cli.target, text=True, check=True, timeout=5
        )
        return
    args = {
        "logs": ("logs", "--tail", "150", "--follow", cli.target),
        "shell": ("exec", "-it", cli.target, "sh"),
        "inspect": ("container", "inspect", cli.target),
        "image-info": ("image", "inspect", cli.target),
    }[task]
    terminal("docker", "--context", context(vm), *args)


def local_ports(raw):
    # Only HTTP shortcuts for loopback or wildcard IPv4 TCP bindings.
    ports = re.findall(r"(?:^|,\s*)(?:127\.0\.0\.1|0\.0\.0\.0):(\d+)->\d+/tcp", raw)
    return sorted({int(p) for p in ports if 0 < int(p) <= 65535})


PHASES = {
    "start": "Starting",
    "restart": "Restarting",
    "stop": "Stopping",
    "delete": "Deleting",
}


def request_refresh():
    """Best effort only. The normal refresh=true callback still runs on completion."""
    if sys.platform != "darwin":
        return
    script = Path(sys.argv[0])
    if IN_SWIFTBAR:
        name = script.name.split(".")[0]
        url = "swiftbar://refreshplugin?" + urlencode({"name": name})
    elif "XBAR" in os.environ or "XBARDarkMode" in os.environ:
        url = "xbar://app.xbarapp.com/refreshPlugin?" + urlencode({"path": script.name})
    else:
        return
    try:
        run("/usr/bin/open", "-g", url, timeout=3)
    except Error:
        pass


def active_phases():
    """Use the process lock as the lifetime of a transient menu state."""
    result = {}
    base = Path.home() / "Library/Caches/colima-xbar"
    for path in base.glob("*.lock"):
        try:
            with path.open() as f:
                try:
                    fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
                except BlockingIOError:
                    phase = f.read(200).splitlines()
                    if len(phase) == 2 and phase[1] in PHASES.values():
                        result[profile(path.stem)] = phase[1]
        except (OSError, ValueError, Error):
            continue
    return result


def translation_default():
    """Only new Apple silicon profiles receive a default. Never edit an existing VM."""
    if sys.platform != "darwin":
        return None
    major = platform.mac_ver()[0].partition(".")[0]
    if not major.isdecimal() or int(major) < 13:
        return None
    if platform.machine() != "arm64":
        try:
            if run("/usr/sbin/sysctl", "-n", "hw.optional.arm64") != "1":
                return None
        except Error:
            return None
    return int(major) >= 27


def operate(cli):
    vm = profile(cli.vm)
    action = cli.vm_action
    if cli.diagnostic:
        return diagnostics(vm, cli.diagnostic)
    modes = {"verbose", "enable", "disable"}
    if action in modes or action == "keep-root":
        action = "start"
    creation_flags = []
    if action == "create":
        vm, creation_flags = configure(vm)
    # One advisory lock per user/profile, automatically released on exit.
    base = Path.home() / "Library/Caches/colima-xbar"
    base.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (base / (vm + ".lock")).open("a+") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            lock.seek(0)
            owner = clean(lock.read(120)) or "another plugin action"
            raise Error(
                choose(
                    f"{vm}: {owner} is still active. Check for an open dialog "
                    "or wait for completion. The lock releases when the action exits.",
                    f"{vm} 正在执行 {owner}。请查看是否有待处理的对话框，或等待操作结束。操作结束后锁会自动释放。",
                )
            )
        lock.seek(0)
        lock.truncate()
        label = (
            cli.vm_action
            or cli.tool
            or cli.container_action
            or cli.image_action
            or "pull"
        )
        lock.write(f"{label} (PID {os.getpid()}, since {time.strftime('%H:%M:%S')})")
        lock.flush()
        item = instances().get(vm)
        if action == "create":
            if item is not None:
                raise Error(choose(f"{vm} already exists.", f"实例 {vm} 已存在。"))
        elif item is None:
            raise Error(
                choose(
                    f"Profile {vm} no longer exists. Refresh the menu.",
                    f"实例 {vm} 已不存在，请刷新菜单。",
                )
            )
        elif state(item) != (
            "stopped" if action in ("start", "edit", "delete") else "running"
        ):
            raise Error(
                choose(
                    f"{vm} is {state(item)}. Refresh the menu.",
                    f"{vm} 当前状态为{localized(state(item).title())}，请刷新菜单。",
                )
            )
        invalidate(vm)
        if cli.tool and (cli.tool == "ssh" or docker_enabled(item)):
            try:
                return tools_action(vm, cli)
            finally:
                invalidate(vm)
        if not action:
            if not docker_enabled(item):
                raise Error(
                    choose("This profile is not using Docker.", "此实例未使用 Docker。")
                )
            try:
                return docker_action(vm, cli)
            finally:
                invalidate(vm)
        if action in ("ssh", "lima"):
            command = shlex.split(
                dialog(
                    choose(
                        f"Command in {vm} (non-interactive)",
                        f"在 {vm} 中执行命令（非交互式）",
                    ),
                    "",
                )
            )
            if not command:
                raise Cancelled()
            output = run("colima", "ssh", "--profile", vm, "--", *command, timeout=120)
            report(output or choose("Command completed", "命令已完成"), alert=True)
            return
        flags = root_options(vm) if cli.vm_action == "keep-root" else []
        if cli.vm_action in modes:
            flags.append("--very-verbose")
            if cli.vm_action != "verbose":
                enable = cli.vm_action == "enable"
                note = (
                    translation_note()
                    if enable
                    else choose(
                        "AMD64 workloads may use emulation.",
                        "AMD64 程序可能改用其他模拟方式。",
                    )
                )
                dialog(
                    choose(
                        f"{cli.vm_action.title()} VZ translation for {vm} and start? "
                        f"Colima may save this option. Requires VZ.\n{note}",
                        f"确认{localized(cli.vm_action.title())} {vm} 的 VZ 转译并启动？"
                        f"需要已有的 VZ 实例，Colima 可能保存此设置。\n{note}",
                    )
                )
                flags.append("--vz-rosetta=" + str(enable).lower())
        if action in ("edit", "create"):
            if action == "create":
                flags = creation_flags
            else:
                _, flags = configure(vm, item)
                if not flags:
                    raise Cancelled()
            action = "start"
        elif action == "delete":
            dialog(
                choose(
                    f"Delete {vm}? Settings and local data may be lost.",
                    f"确认删除已停止的实例 {vm}？配置和本地数据可能丢失。",
                )
            )
            flags = [
                "--force"
            ]  # Replace Colima's interactive prompt only after confirmation.
        if (
            cli.vm_action
            in ("create", "edit", "delete", "enable", "disable", "keep-root")
            and instances().get(vm) != item
        ):
            raise Error(
                choose(
                    f"{vm}: profile changed during confirmation. Refresh the menu.",
                    f"确认期间实例 {vm} 发生了变化，请刷新菜单。",
                )
            )
        lock.write("\n" + PHASES[action])
        lock.flush()
        request_refresh()
        run("colima", action, "--profile", vm, *flags, timeout=600)
        expected = {"delete": "absent", "stop": "stopped"}.get(action, "running")
        actual = "unknown"
        for attempt in range(4):
            if attempt:
                time.sleep(1)
            current = instances().get(vm)
            actual = "absent" if current is None else state(current)
            if actual == expected:
                # The host refreshes after return. Warnings stay in the log.
                return
        raise Error(
            choose(
                f"{vm}: expected {expected}, observed {actual}. Refresh to check.",
                f"{vm} 预期状态为{localized(expected.title())}，"
                f"实际为{localized(actual.title())}。请刷新查看。",
            )
        )


def docker_action(vm, cli):
    kind = "container" if cli.container_action else "image"
    action = cli.container_action or cli.image_action or "pull"
    target = (
        dialog(choose("Pull image into ", "将镜像拉取到 ") + vm, "")
        if cli.pull_new_image
        else cli.target
    )
    if not target and cli.pull_new_image:
        raise Cancelled()
    if not valid_target(target):
        raise Error(
            choose("Missing or invalid Docker target.", "Docker 操作目标无效或缺失。")
        )
    if action in ("rm", "kill"):
        dialog(
            choose(
                f"{action.title()} {kind} {target} in {vm}?",
                f"确认在 {vm} 中{localized(action.title())}{localized(kind)} {target}？",
            )
        )
    docker(vm, kind, action, target, timeout=600)
    report(
        choose(
            f"{vm}: {kind} {action} {target} completed",
            f"{vm} 已完成{localized(kind)}操作：{localized(action.title())} {target}",
        )
    )


def valid_target(value):
    return isinstance(value, str) and re.fullmatch(
        r"[a-zA-Z0-9_\[][a-zA-Z0-9_./:@+\[\]-]*", value
    )


def clean(value):
    return " ".join(str(value).replace("|", "¦").replace("\\", "／").split())[:180]


def button(label, depth, vm, *args, icon=""):
    path = os.path.abspath(sys.argv[0])
    if any(ch in path for ch in '"\n\r|'):
        raise Error(
            choose(
                "Unsupported character in plugin path.", "插件路径包含不支持的字符。"
            )
        )
    label = localized(label)
    values = ("--vm", profile(vm), *args)
    params = " ".join(f"param{i}={v}" for i, v in enumerate(values, 1))
    icon = icon + " " if icon else ""
    print(
        f'{"--" * depth}{label} | {icon}bash="{path}" {params} '
        "terminal=false refresh=true"
    )


def resources(item):
    parts = []
    for key, title, scale in (
        ("cpus", "CPU", 1),
        ("memory", "GiB RAM", 2**30),
        ("disk", "GiB data disk", 2**30),
    ):
        value = item.get(key)
        if isinstance(value, (int, float)):
            parts.append(f"{value / scale:g} {localized(title)}")
    return " · ".join(parts)


def containers(vm):
    items = rows(
        docker(vm, "container", "ls", "-a", "--no-trunc", "--format", "{{json .}}")
    )
    count = sum(str(i.get("State")).lower() == "running" for i in items)
    group(
        choose(
            f"--Containers ({count}/{len(items)} running)",
            f"--容器（{count}/{len(items)} 运行中）",
        ),
        has_children=bool(items),
    )
    choices = {
        "running": ("stop", "restart", "pause", "kill"),
        "paused": ("unpause", "stop"),
        "created": ("start", "rm"),
        "exited": ("start", "rm"),
        "dead": ("rm",),
        "restarting": ("stop",),
    }
    for row in items:
        cid = row.get("ID")
        status = str(row.get("State") or "unknown").strip().lower()
        ports = local_ports(str(row.get("Ports") or ""))
        hint = " ".join(f":{port}" for port in ports[:3])
        status_text = choose(clean(status), localized(clean(status).title()))
        group(
            f"----{clean(row.get('Names') or cid)} · {status_text} {hint}".rstrip(),
            has_children=bool(valid_target(cid)),
        )
        if valid_target(cid):
            if row.get("Image"):
                print(choose("------Image · ", "------镜像 · ") + clean(row["Image"]))
            if status == "running":
                for port in ports:
                    button(
                        choose(
                            f"Open local port {port} (HTTP)",
                            f"打开本机端口 {port}（HTTP）",
                        ),
                        3,
                        vm,
                        "--tool",
                        "browser",
                        "--target",
                        str(port),
                    )
                button("Shell (sh)", 3, vm, "--tool", "shell", "--target", cid)
            button("Logs in Terminal", 3, vm, "--tool", "logs", "--target", cid)
            button("Inspect", 3, vm, "--tool", "inspect", "--target", cid)
            for verb in choices.get(status, ()):
                button(verb.title(), 3, vm, "--container-action", verb, "--target", cid)


def images(vm):
    items = image_inventory(vm)
    group(choose(f"--Images ({len(items)})", f"--镜像（{len(items)}）"))
    button("Pull new image…", 2, vm, "--pull-new-image")
    button("Reload images", 2, vm, "--tool", "refresh")
    for row in items:
        repo, tag = row.get("Repository"), row.get("Tag")
        tagged = repo and tag and "<none>" not in (repo, tag)
        ref = f"{repo}:{tag}" if tagged else row.get("ID")
        if not valid_target(ref):
            continue
        size = clean(row.get("Size") or "")
        group(f"----{clean(ref)}  {size}")
        button("Copy reference", 3, vm, "--tool", "copy", "--target", ref)
        button("Inspect", 3, vm, "--tool", "image-info", "--target", ref)
        if tagged:
            button("Pull", 3, vm, "--image-action", "pull", "--target", ref)
        button("Remove…", 3, vm, "--image-action", "rm", "--target", ref)


def menu():
    phases = active_phases()
    try:
        data = instances()
    except Error:
        if not phases:
            raise
        data = {}
    for vm, phase in phases.items():
        data[vm] = dict(data.get(vm, {}), status=phase)
    theme = next(
        (
            v
            for v in Path(sys.argv[0]).name.split(".")[1:]
            if v in ("default", "sf_simple", "text")
        ),
        "default",
    )
    style = SYMBOLS if IN_SWIFTBAR and theme != "text" else {}
    busy = [
        state(i).title() for i in data.values() if state(i).title() in PHASES.values()
    ]
    if busy:
        title = (
            localized(busy[0])
            if len(busy) == 1
            else choose(f"{len(busy)} active", f"{len(busy)} 个操作进行中")
        )
        if style:
            print(title + "… | sfimage=hourglass")
        else:
            print("Colima " + title + "…")
    else:
        print(
            menu_title(theme, any(state(item) == "running" for item in data.values()))
        )
    print("---")
    for vm, item in sorted(data.items()):
        status = state(item)
        runtime = clean(item.get("runtime") or "")
        if status == "stopped":
            caption = choose(f"Start {vm}", f"启动 {vm}")
            button(caption, 0, vm, "--vm-action", "start", icon=style.get("start", ""))
            group(choose(f"{vm} · Settings and diagnostics", f"{vm} · 设置与诊断"))
        else:
            group(f"{vm} · {localized(status.title())} {runtime}".rstrip())
        if resources(item):
            print("--" + resources(item))
        if status.title() in PHASES.values():
            print("--" + localized(status.title()) + "…")
            continue
        if status != "running":
            invalidate(vm)
        if status == "running":
            button("SSH in Terminal", 1, vm, "--tool", "ssh")
        actions = {
            "running": ("stop", "restart", "ssh"),
            "stopped": ("edit", "delete"),
        }
        for verb in actions.get(status, ()):
            label = {
                "ssh": "Run command…",
                "edit": "Edit and start…",
                "delete": "Delete profile…",
            }.get(verb, verb.title())
            icon = style.get(verb, "")
            button(label, 1, vm, "--vm-action", verb, icon=icon)
        diagnostic_menu(vm, status == "stopped")
        if (
            status == "running"
            and docker_enabled(item)
            and os.getenv("COLIMA_XBAR_DOCKER") != "0"
        ):
            print("--" + choose("Docker context · ", "Docker 上下文 · ") + context(vm))
            for section in (containers, images):
                try:
                    section(vm)
                except Error as exc:
                    print(
                        f"--{localized(section.__name__.title())}: {clean(exc)}"
                        " | color=orange"
                    )
                    break
            button("Disk usage…", 1, vm, "--tool", "disk")
            button("Clean dangling images…", 1, vm, "--tool", "prune")
    print("---")
    button("Create and start profile…", 0, "default", "--vm-action", "create")
    button("Show Colima Control logs", 0, "default", "--diagnostic", "folder")
    language_menu()
    print(
        f"Colima Control {VERSION} | href=https://github.com/deepjia/colima-xbar-plugin"
    )


def main():
    global CHINESE, LANGUAGE
    parser = argparse.ArgumentParser()
    parser.add_argument("--vm", "--virtual-machine", default="default")
    parser.add_argument("--target")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument(
        "--diagnostic", choices=("probe", "latest", "previous", "lima-log", "folder")
    )
    actions.add_argument(
        "--vm-action",
        choices=(
            "keep-root",
            "verbose",
            "enable",
            "disable",
            "start",
            "stop",
            "restart",
            "create",
            "edit",
            "delete",
            "ssh",
            "lima",
        ),
    )
    actions.add_argument(
        "--tool",
        choices=(
            "ssh",
            "refresh",
            "disk",
            "prune",
            "logs",
            "shell",
            "browser",
            "inspect",
            "image-info",
            "copy",
        ),
    )
    actions.add_argument(
        "--container-action",
        choices=("start", "stop", "restart", "pause", "unpause", "kill", "rm"),
    )
    actions.add_argument("--image-action", choices=("pull", "rm"))
    actions.add_argument("--pull-new-image", action="store_true")
    actions.add_argument("--language", choices=LANGUAGES)
    cli = parser.parse_args()
    LANGUAGE = read_language()
    CHINESE = LANGUAGE == "zh-Hans" or (LANGUAGE == "auto" and system_chinese())
    action = (
        cli.language
        or cli.diagnostic
        or cli.tool
        or cli.vm_action
        or cli.container_action
        or cli.image_action
        or cli.pull_new_image
    )
    try:
        if cli.language:
            write_language(cli.language)
        elif action:
            operate(cli)
        else:
            menu()
    except Cancelled:
        return 0
    except (Error, OSError, ValueError, subprocess.SubprocessError) as exc:
        if action:
            if cli.vm_action:
                # The lock has been released. Clear any progress label before the alert.
                request_refresh()
            print(exc, file=sys.stderr)
            report(str(exc), alert=True)
            return 1
        print("Colima ! | color=orange\n---\n" + clean(exc))
        button("Show Colima Control logs", 0, "default", "--diagnostic", "folder")
        language_menu()
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
#
# Container Control xbar/SwiftBar plugin, adapted by deepjia
#
# Copyright 2021-2024, Joe Block <jpb@unixorn.net>
#
# <xbar.title>Container Control</xbar.title>
# <xbar.version>v3.1.1</xbar.version>
# <xbar.author>deepjia, Joe Block</xbar.author>
# <xbar.author.github>deepjia,unixorn</xbar.author.github>
# <xbar.desc>Manage Apple Container and Colima</xbar.desc>
# <xbar.dependencies>python3</xbar.dependencies>
# <xbar.abouturl>https://github.com/deepjia/colima-xbar-plugin/</xbar.abouturl>
# <swiftbar.runInBash>false</swiftbar.runInBash>
#

import argparse
from functools import partial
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

VERSION = "3.1.1"
IN_SWIFTBAR = "SWIFTBAR" in os.environ

# Let the host choose the foreground in both light and dark mode.
SYMBOLS = {
    "running": "sfimage=circle.fill",
    "stopped": "sfimage=circle",
    "pending": "sfimage=hourglass",
    "unknown": "sfimage=questionmark.circle",
    "create": "sfimage=plus.circle",
    "containers": "sfimage=cube",
    "images": "sfimage=square.stack",
    "storage": "sfimage=internaldrive",
    "tools": "sfimage=wrench.and.screwdriver",
    "diagnostics": "sfimage=stethoscope",
    "start": "sfimage=play",
    "stop": "sfimage=stop",
    "restart": "sfimage=arrow.clockwise",
    "edit": "sfimage=gear",
    "delete": "sfimage=trash",
}


def menu_title(theme, running):
    if theme == "text":
        return "Containers ●" if running else "Containers ○"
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
    "Pulling": "拉取中",
    "Starting container": "正在启动容器",
    "Stopping container": "正在停止容器",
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
    "Create and start Colima profile…": "创建并启动 Colima 实例…",
    "Open plugin log folder": "打开插件日志目录",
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


def group(label, has_children=True, icon=""):
    # SwiftBar #515 clears the action of reused native submenu parents.
    # Inline folds use a separate click handler, including after a refresh.
    version = os.getenv("SWIFTBAR_VERSION", "").strip()
    affected = re.match(r"^v?2\.1\.[01](?!\d)", version)
    force_fold = "fold" in Path(sys.argv[0]).name.split(".")[1:]
    params = [icon] if icon else []
    if IN_SWIFTBAR and has_children and (affected or force_fold):
        params.append("fold=true")
    print(label + (" | " + " ".join(params) if params else ""))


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
    return Path.home() / "Library/Logs/ContainerControl"


def log_path(vm):
    if vm is None:
        return log_dir() / "AppleContainer/actions.log"
    return log_dir() / "Colima" / (profile(vm) + ".log")


def open_logs():
    log_dir().mkdir(mode=0o700, parents=True, exist_ok=True)
    run("/usr/bin/open", str(log_dir()))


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
    elif result.returncode == 1 and args == APPLE_STATUS and result.stdout.strip():
        # apple_running validates the response, including the two offline states.
        return result.stdout.strip()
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
    if action == "lima-log":
        path = lima_path(vm)
    else:
        path = log_path(vm)
        if action == "previous":
            path = path.with_suffix(".previous.log")
    if not path.is_file():
        raise Error(choose(f"No log yet: {path}", f"暂无日志：{path}"))
    run("/usr/bin/open", "-t", str(path))


def profile_tools(vm, item, docker_menu, style):
    stopped = state(item) == "stopped"
    running = state(item) == "running"
    if running:
        group(choose("--Profile tools", "--实例工具"), icon=style.get("tools", ""))
    else:
        group(choose("--Diagnostics", "--诊断"), icon=style.get("diagnostics", ""))
    details = " · ".join(
        filter(None, [clean(item.get("runtime") or ""), resources(item)])
    )
    if details:
        print("----" + details)
    if docker_menu:
        print("----" + choose("Docker context · ", "Docker 上下文 · ") + context(vm))
    if running:
        button("SSH in Terminal", 2, vm, "--tool", "ssh")
        button("Run command…", 2, vm, "--vm-action", "ssh")
        print("-------")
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
        print("-------")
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
        'display alert "Container Control" message (item 1 of argv)'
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


def choose_translation(default):
    script = """
    on run argv
        set {prompt, cancelLabel, offLabel, onLabel, selected} to argv
        try
            set reply to display dialog prompt with title "Colima" ¬
                buttons {cancelLabel, offLabel, onLabel} default button selected ¬
                cancel button cancelLabel
            if button returned of reply is onLabel then return "on"
            return "off"
        on error number -128
            return "cancel"
        end try
    end run
    """
    off, on = choose("Disable", "关闭"), choose("Enable", "开启")
    result = run(
        "/usr/bin/osascript",
        "-e",
        script,
        "--",
        choose(
            "Enable x86_64 Linux translation (VZ)?", "启用 x86_64 Linux 转译（VZ）？"
        ),
        choose("Cancel", "取消"),
        off,
        on,
        on if default else off,
        timeout=300,
    )
    if result not in ("on", "off"):
        raise Cancelled()
    return result == "on"


def taken_names(data):
    return {name.casefold() for name in (*data, *active_phases())}


def ask_name(vm):
    title = choose("Profile name", "实例名称")
    prompt = title
    while True:
        raw = dialog(prompt, vm)
        try:
            name = profile(raw or "default")
        except Error as exc:
            prompt = f"{exc}\n{title}"
            continue
        taken = taken_names(instances())
        if name.casefold() not in taken:
            return name
        prompt = choose(
            f"“{name}” is already in use. Choose another profile name.",
            f"实例名“{name}”已被占用，请换个名称。",
        )
        suffix = 2
        while f"{name}-{suffix}".casefold() in taken:
            suffix += 1
        vm = f"{name}-{suffix}"


def ask_resource(field, title, initial, creating, disk_bytes):
    hint = (
        choose("Leave blank for the Colima default.", "留空使用 Colima 默认值。")
        if creating
        else choose("Leave blank to keep the current value.", "留空保留原值。")
    )
    prompt = f"{title}\n{hint}"
    pattern = r"[0-9]+(?:\.[0-9]+)?" if field == "memory" else r"[0-9]+"
    while True:
        raw = dialog(prompt, initial)
        if not raw or raw == initial:
            return ""
        if len(raw) > 12 or not re.fullmatch(pattern, raw) or float(raw) <= 0:
            error = (
                choose("Enter a positive number.", "请输入正数。")
                if field == "memory"
                else choose("Enter a positive whole number.", "请输入正整数。")
            )
            prompt = f"{title}\n{error}"
            continue
        if field == "disk" and not creating:
            if not isinstance(disk_bytes, (int, float)) or disk_bytes <= 0:
                error = choose(
                    "Size unknown. Leave blank to keep it.",
                    "当前容量未知，请留空保留原值。",
                )
            elif int(raw) * 2**30 < disk_bytes:
                error = choose(
                    f"Data disk cannot shrink. Enter at least {initial} GiB.",
                    f"数据盘无法缩小。请保留 {initial} GiB 或输入更大容量。",
                )
            elif int(raw) * 2**30 == disk_bytes:
                return ""
            else:
                return raw
            prompt = f"{title}\n{error}"
            continue
        return raw


def configure(vm, item=None):
    creating = item is None
    current = item or {}
    name = ask_name(vm) if creating else vm
    options = []
    resources_to_edit = (
        ("cpu", "cpus", 1, choose("CPU cores", "CPU 核数")),
        ("memory", "memory", 2**30, choose("Memory (GiB)", "内存（GiB）")),
        (
            "disk",
            "disk",
            2**30,
            choose("Data disk (GiB, cannot shrink)", "数据盘（GiB，无法缩小）"),
        ),
    )
    for field, key, scale, title in resources_to_edit:
        value = current.get(key)
        initial = (
            f"{value / scale:g}"
            if isinstance(value, (int, float)) and value > 0
            else ""
        )
        raw = ask_resource(
            field, f"{name} · {title}", initial, creating, current.get("disk")
        )
        if not raw:
            continue
        if field == "disk" and not creating:
            growth = f"{initial} GiB → {int(raw)} GiB"
            dialog(
                choose(
                    f"{name} · Expand data disk?\n{growth}\n"
                    "This cannot be undone in place. Continue and start?",
                    f"{name} · 确认扩容数据盘？\n{growth}\n扩容后无法原地缩小。继续扩容并启动吗？",
                )
            )
        options.extend(["--" + field, raw])
    if creating:
        default = translation_default()
        if default is not None:
            if choose_translation(default):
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


def byte_size(value):
    if not isinstance(value, int) or value < 0:
        raise ValueError
    for unit in ("B", "KiB", "MiB", "GiB"):
        if value < 1024:
            break
        value /= 1024
    else:
        unit = "TiB"
    return f"{value:.2f}".rstrip("0").rstrip(".") + f" {unit}"


def guest_storage(vm):
    mounts = {
        "/": choose("VM root", "虚拟机根分区"),
        f"/mnt/lima-{context(vm)}": choose("VM data disk", "虚拟机数据盘"),
        "/var/lib/docker": choose("Docker filesystem", "Docker 文件系统"),
    }
    try:
        raw = run("colima", "ssh", "--profile", vm, "--", "df", "-kP", timeout=5)
    except Error:
        raw = ""
    lines = []
    seen = set()
    for line in raw.splitlines():
        fields = line.split()
        if len(fields) != 6 or fields[-1] not in mounts or fields[0] in seen:
            continue
        try:
            total, used = (int(x) * 1024 for x in fields[1:3])
            if not 0 <= used <= total or not total:
                continue
        except ValueError:
            continue
        seen.add(fields[0])
        lines.extend([mounts[fields[-1]], f"{byte_size(used)} / {byte_size(total)}"])
    return lines or [choose("VM usage unavailable", "虚拟机文件系统用量暂不可用")]


def storage_summary(vm=None):
    labels = {
        "Images": choose("Images", "镜像"),
        "Containers": choose("Containers", "容器"),
        "Local Volumes": choose("Volumes", "数据卷"),
        "Build Cache": choose("Build cache", "构建缓存"),
    }
    args = ("system", "df", "--format", "json")
    if vm:
        lines = [
            f"Colima ({vm})",
            *guest_storage(vm),
            "",
            choose("Docker resources", "Docker 资源"),
        ]
        raw = docker(vm, *args, timeout=30)
    else:
        lines = ["Apple Container"]
        raw = run("container", *args, timeout=30)
    try:
        if vm:
            records = {
                r["Type"]: (int(r["TotalCount"]), r["Size"], r["Reclaimable"])
                for r in rows(raw)
            }
        else:
            data = json.loads(raw)
            records = {}
            for key, label in (
                ("images", "Images"),
                ("containers", "Containers"),
                ("volumes", "Local Volumes"),
            ):
                row = data[key]
                records[label] = (
                    int(row["total"]),
                    byte_size(row["sizeInBytes"]),
                    byte_size(row["reclaimable"]),
                )
        if not records:
            raise ValueError
        details = []
        for kind, (count, size, free) in records.items():
            if count < 0 or not isinstance(size, str) or not isinstance(free, str):
                raise ValueError
            if count == 0 and size in ("0 B", "0B"):
                continue
            details.append(f"{labels.get(kind, kind)} × {count} · {size}")
            reclaim = free.partition(" (")[0]
            if reclaim not in ("0 B", "0B", ""):
                details.append(
                    choose(f"  Reclaimable: {reclaim}", f"  可回收 {reclaim}")
                )
    except (KeyError, TypeError, ValueError) as exc:
        raise Error(choose("Invalid disk usage data.", "无法解析磁盘用量。")) from exc
    if not details:
        expected = set(labels) if vm else set(labels) - {"Build Cache"}
        if not expected.issubset(records):
            details.append(choose("Incomplete usage data", "用量数据不完整"))
        elif vm:
            details.append(
                choose(
                    "No images, containers, volumes or build cache.",
                    "暂无镜像、容器、数据卷或构建缓存。",
                )
            )
        else:
            details.append(
                choose("No images, containers or volumes.", "暂无镜像、容器或数据卷。")
            )
    return "\n".join(lines + details)


def tools_action(vm, cli):
    task = cli.tool
    if task == "prune":
        return clean_dangling(vm)
    if task == "refresh":
        return
    if task == "disk":
        report(storage_summary(vm), alert=True)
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
        data = instances()
        item = data.get(vm)
        if action == "create":
            if vm.casefold() in taken_names(data):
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
        if cli.vm_action in (
            "create",
            "edit",
            "delete",
            "enable",
            "disable",
            "keep-root",
        ) and (
            vm.casefold() in taken_names(instances())
            if action == "create"
            else instances().get(vm) != item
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
    values = ("--vm", profile(vm), *args) if vm is not None else args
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


def container_heading(count, total, style):
    group(
        choose(
            f"--Containers ({count}/{total} running)",
            f"--容器（{count}/{total} 运行中）",
        ),
        has_children=bool(total),
        icon=style.get("containers", ""),
    )


def image_heading(total, style):
    group(
        choose(f"--Images ({total})", f"--镜像（{total}）"),
        icon=style.get("images", ""),
    )


def containers(vm, style):
    items = rows(
        docker(vm, "container", "ls", "-a", "--no-trunc", "--format", "{{json .}}")
    )
    count = sum(str(i.get("State")).lower() == "running" for i in items)
    container_heading(count, len(items), style)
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
                button(
                    "Remove…" if verb == "rm" else verb.title(),
                    3,
                    vm,
                    "--container-action",
                    verb,
                    "--target",
                    cid,
                )


def images(vm, style):
    items = image_inventory(vm)
    image_heading(len(items), style)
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


APPLE_STATUS = ("container", "system", "status", "--format", "json")
APPLE_ACTIONS = (
    "system-start",
    "system-stop",
    "system-logs",
    "system-version",
    "start",
    "stop",
    "delete",
    "logs",
    "shell",
    "inspect",
    "image-inspect",
    "image-delete",
    "pull",
    "run",
    "usage",
    "prune",
)


def installed(executable):
    return bool(shutil.which(executable, path=environment()["PATH"]))


def apple_running():
    # Apple reports both stopped states as JSON with exit code 1.
    raw = run(*APPLE_STATUS, timeout=12)
    try:
        result = json.loads(raw)
    except ValueError:
        result = None
    status = result.get("status") if isinstance(result, dict) else None
    if status in ("unregistered", "not running", "stopped"):
        return False
    if status == "running":
        return True
    raise Error(
        choose("Unknown Apple Container status.", "无法识别 Apple Container 状态。")
    )


def apple_button(label, action, target=None, depth=1):
    args = ("--target", target) if target else ()
    button(label, depth, None, "--apple", action, *args)


def apple_state(item):
    status = item.get("status")
    if isinstance(status, dict):
        status = status.get("state")
    return clean(status or "unknown").lower()


def apple_containers(style):
    items = rows(run("container", "list", "--all", "--format", "json"))
    container_heading(
        sum(apple_state(item) == "running" for item in items), len(items), style
    )
    for item in items:
        config = item.get("configuration") or {}
        if not isinstance(config, dict):
            raise Error(choose("Invalid container configuration.", "容器配置无效。"))
        name = item.get("id") or config.get("id")
        if not isinstance(name, str) or not re.fullmatch(
            r"[a-zA-Z0-9][\w.-]*", name, re.ASCII
        ):
            raise Error(choose("Invalid container ID.", "容器标识无效。"))
        status = apple_state(item)
        group(f"----{name} · {localized(status.title())}")
        image = config.get("image")
        if isinstance(image, dict) and image.get("reference"):
            print(choose("------Image · ", "------镜像 · ") + clean(image["reference"]))
        if status == "running":
            apple_button("Shell (sh)", "shell", name, 3)
        apple_button("Logs in Terminal", "logs", name, 3)
        apple_button("Inspect", "inspect", name, 3)
        if status == "running":
            apple_button("Stop", "stop", name, 3)
        elif status == "stopped":
            apple_button("Start", "start", name, 3)
            apple_button("Remove…", "delete", name, 3)


def apple_images(style):
    # Quiet mode reads references without resolving every manifest.
    refs = run("container", "image", "list", "--quiet").splitlines()
    image_heading(len(refs), style)
    apple_button("Pull new image…", "pull", depth=2)
    for ref in refs:
        if not valid_target(ref):
            continue
        group("----" + clean(ref))
        apple_button(choose("Run detached…", "后台运行…"), "run", ref, 3)
        apple_button("Inspect", "image-inspect", ref, 3)
        apple_button("Pull", "pull", ref, 3)
        apple_button("Remove…", "image-delete", ref, 3)


def inventory_menu(style, vm=None):
    sections = (
        (apple_containers, apple_images)
        if vm is None
        else (partial(containers, vm), partial(images, vm))
    )
    for label, section in zip(("Containers", "Images"), sections):
        try:
            section(style)
        except Error as exc:
            print(f"--{localized(label)} · {clean(exc)} | color=orange")
    group(choose("--Storage", "--存储"), icon=style.get("storage", ""))
    for label, action in (("Disk usage…", "disk"), ("Clean dangling images…", "prune")):
        if vm is None:
            apple_button(label, "usage" if action == "disk" else action, depth=2)
        else:
            button(label, 2, vm, "--tool", action)


def backend_group(title, status, style, pending=False):
    # Every state owns a submenu, including transient and failed states.
    key = "pending" if pending else status.lower()
    icon = style.get(key if key in ("pending", "running", "stopped") else "unknown", "")
    suffix = "…" if pending else ""
    group(f"{title} · {localized(status)}{suffix}", icon=icon)


def status_actions(vm=None):
    if vm is None:
        apple_button(choose("View system logs", "查看系统日志"), "system-logs")
    else:
        button("Lima host log", 1, vm, "--diagnostic", "lima-log")
    print(choose("--Refresh status", "--刷新状态") + " | refresh=true")


def apple_menu(running, style, pending="", error=""):
    status = pending or ("Unknown" if error else "Running" if running else "Stopped")
    backend_group("Apple Container", status, style, bool(pending))
    if pending or error:
        if error:
            print(f"--{error} | color=orange")
        status_actions()
        return
    if running:
        inventory_menu(style)
    else:
        button("Start", 1, None, "--apple", "system-start", icon=style.get("start", ""))
    group(choose("--System tools", "--系统工具"), icon=style.get("tools", ""))
    apple_button(choose("Version", "版本信息"), "system-version", depth=2)
    apple_button(choose("View system logs", "查看系统日志"), "system-logs", depth=2)
    if running:
        print("-----")
        button(
            choose("Stop…", "停止…"),
            1,
            None,
            "--apple",
            "system-stop",
            icon=style.get("stop", ""),
        )


def apple_run_image(ref):
    prompt = choose(
        f"Run {ref} in the background. Optional local TCP port mapping (8080:80).",
        f"后台运行 {ref}。可选填本机 TCP 端口映射（如 8080:80）。",
    )
    options = []
    while True:
        ports = dialog(prompt, "")
        if not ports:
            break
        if re.fullmatch(r"[0-9]{1,5}:[0-9]{1,5}", ports) and all(
            0 < int(n) <= 65535 for n in ports.split(":")
        ):
            host = socket.inet_ntoa(socket.INADDR_LOOPBACK.to_bytes(4, "big"))
            options = ["--publish", f"{host}:{ports}"]
            break
        prompt = choose(
            "Use host:guest ports (1–65535), or leave blank.",
            "请填写本机端口:容器端口（1–65535），或留空。",
        )
    apple_change("Starting container", "run", "--detach", *options, ref)


def apple_lock_path():
    return Path.home() / "Library/Caches/ContainerControl/apple.lock"


def apple_phase():
    try:
        with apple_lock_path().open() as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:
                phase = lock.read(20)
                if phase in (
                    "Starting",
                    "Stopping",
                    "Pulling",
                    "Starting container",
                    "Stopping container",
                ):
                    return phase
    except OSError:
        pass
    return ""


def apple_command(*args, timeout):
    # Log changes only. Polls, interactive shells and container logs stay private.
    command = ("container", *args)
    try:
        output = run(*command, timeout=timeout)
    except Error as exc:
        location = save_log(None, command, str(exc), "error")
        raise Error(f"{exc}\n{location}") from exc
    save_log(None, command, output, "ok")
    return output


def apple_change(phase, *args, timeout=600):
    path = apple_lock_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Error(
                choose("Apple Container is busy.", "Apple Container 正在执行操作。")
            )
        lock.truncate(0)
        lock.write(phase)
        lock.flush()
        request_refresh()
        return apple_command(*args, timeout=timeout)


def apple_action(action, target):
    if action == "system-logs":
        return terminal("container", "system", "logs", "--last", "5m", "--follow")
    if action == "system-version":
        return report(run("container", "system", "version"), alert=True)
    if action == "system-start":
        apple_change("Starting", "system", "start", "--enable-kernel-install")
        if not apple_running():
            raise Error(
                choose("Apple Container did not start.", "Apple Container 未启动。")
            )
        return
    if not apple_running():
        raise Error(
            choose("Start Apple Container first.", "请先启动 Apple Container。")
        )
    if action == "system-stop":
        dialog(
            choose(
                "Stop Apple Container and all its running containers?",
                "停止 Apple Container 及其全部运行中的容器？",
            )
        )
        apple_change("Stopping", "system", "stop", timeout=180)
        if apple_running():
            raise Error(
                choose(
                    "Apple Container is still running.", "Apple Container 仍在运行。"
                )
            )
        return
    if action == "usage":
        report(storage_summary(), alert=True)
        return
    if action == "prune":
        dialog(
            choose(
                "Remove dangling images from Apple Container?",
                "清理 Apple Container 的悬空镜像？",
            )
        )
        report(
            apple_command("image", "prune", timeout=180)
            or choose("Cleanup finished", "清理完成"),
            alert=True,
        )
        return
    if action == "pull" and not target:
        target = dialog(
            choose("Apple Container image reference", "Apple Container 镜像名称"), ""
        )
    if not valid_target(target):
        raise Error(choose("Invalid target.", "操作目标无效。"))
    if action in ("image-delete", "delete"):
        kind = localized("image" if action == "image-delete" else "container")
        dialog(
            choose(
                f"Apple Container · Remove {kind} {target}?",
                f"Apple Container · 删除{kind} {target}？",
            )
        )
    if action == "run":
        return apple_run_image(target)
    commands = {
        "logs": ("logs", "--follow", "-n", "150", target),
        "shell": ("exec", "--interactive", "--tty", target, "sh"),
        "inspect": ("inspect", target),
        "image-inspect": ("image", "inspect", target),
    }
    if action in commands:
        return terminal("container", *commands[action])
    if action == "image-delete":
        return apple_command("image", "delete", target, timeout=600)
    if action == "pull":
        return apple_change("Pulling", "image", "pull", target)
    if action == "delete":
        return apple_command("delete", target, timeout=180)
    if action in ("start", "stop"):
        phase = "Starting container" if action == "start" else "Stopping container"
        return apple_change(phase, action, target, timeout=180)
    raise Error(choose("Unknown action.", "未知操作。"))


def plugin_menu():
    print("---")
    button("Open plugin log folder", 0, None, "--open-logs")
    language_menu()
    print(
        f"Container Control {VERSION} | "
        "href=https://github.com/deepjia/colima-xbar-plugin"
    )


def menu():
    colima = installed("colima")
    apple = installed("container")
    if not colima and not apple:
        print("Containers !")
        print("---")
        print(
            choose(
                "Install Apple Container or Colima", "请安装 Apple Container 或 Colima"
            )
            + " | href=https://github.com/deepjia/colima-xbar-plugin"
        )
        plugin_menu()
        return
    running = False
    apple_error = ""
    pending = apple_phase() if apple else ""
    if apple and not pending:
        try:
            running = apple_running()
        except Error as exc:
            apple_error = clean(exc)
    phases = active_phases() if colima else {}
    data = {}
    colima_error = ""
    if colima:
        try:
            data = instances()
        except Error as exc:
            colima_error = clean(exc)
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
    if pending:
        busy.append(pending)
    if busy:
        title = (
            localized(busy[0])
            if len(busy) == 1
            else choose(f"{len(busy)} active", f"{len(busy)} 个操作进行中")
        )
        if style:
            print(title + "… | sfimage=hourglass")
        else:
            print("Containers " + title + "…")
    else:
        print(
            menu_title(
                theme,
                running or any(state(item) == "running" for item in data.values()),
            )
        )
    print("---")
    if apple:
        apple_menu(running, style, pending, apple_error)
    if colima_error and not data:
        backend_group("Colima", "Unknown", style)
        print(f"--{colima_error} | color=orange")
        print(choose("--Refresh status", "--刷新状态") + " | refresh=true")
    for vm, item in sorted(data.items()):
        status = state(item)
        changing = status.title() in PHASES.values()
        backend_group(f"Colima ({vm})", status.title(), style, changing)
        if changing:
            status_actions(vm)
            continue
        if status != "running":
            invalidate(vm)
        docker_menu = (
            status == "running"
            and docker_enabled(item)
            and os.getenv("COLIMA_XBAR_DOCKER") != "0"
        )
        if docker_menu:
            inventory_menu(style, vm)
        if status == "stopped":
            button("Start", 1, vm, "--vm-action", "start", icon=style.get("start", ""))
            button(
                "Edit and start…",
                1,
                vm,
                "--vm-action",
                "edit",
                icon=style.get("edit", ""),
            )
        profile_tools(vm, item, docker_menu, style)
        if status in ("running", "stopped"):
            print("-----")
        if status == "running":
            button(
                "Restart",
                1,
                vm,
                "--vm-action",
                "restart",
                icon=style.get("restart", ""),
            )
            button("Stop", 1, vm, "--vm-action", "stop", icon=style.get("stop", ""))
        elif status == "stopped":
            button(
                "Delete profile…",
                1,
                vm,
                "--vm-action",
                "delete",
                icon=style.get("delete", ""),
            )
    if colima:
        if apple or data or colima_error:
            print("---")
        button(
            "Create and start Colima profile…",
            0,
            "default",
            "--vm-action",
            "create",
            icon=style.get("create", ""),
        )
    plugin_menu()


def main():
    global CHINESE, LANGUAGE
    parser = argparse.ArgumentParser()
    parser.add_argument("--vm", "--virtual-machine", default="default")
    parser.add_argument("--target")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument(
        "--diagnostic", choices=("probe", "latest", "previous", "lima-log")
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
    actions.add_argument("--apple", choices=APPLE_ACTIONS)
    actions.add_argument("--open-logs", action="store_true")
    cli = parser.parse_args()
    LANGUAGE = read_language()
    CHINESE = LANGUAGE == "zh-Hans" or (LANGUAGE == "auto" and system_chinese())
    action = (
        cli.language
        or cli.open_logs
        or cli.apple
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
        elif cli.open_logs:
            open_logs()
        elif cli.apple:
            apple_action(cli.apple, cli.target)
        elif action:
            operate(cli)
        else:
            menu()
    except Cancelled:
        return 0
    except (Error, OSError, ValueError, subprocess.SubprocessError) as exc:
        if action:
            if cli.vm_action or cli.apple:
                # The lock has been released. Clear any progress label before the alert.
                request_refresh()
            print(exc, file=sys.stderr)
            report(str(exc), alert=True)
            return 1
        print("Containers ! | color=orange\n---\n" + clean(exc))
        plugin_menu()
    return 0


if __name__ == "__main__":
    sys.exit(main())

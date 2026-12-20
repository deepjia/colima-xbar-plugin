# Colima Control

**English** · [简体中文](README.zh-CN.md)

Start Colima when you need Docker, inspect containers and images, then stop the VM from the macOS menu bar. Refreshing the menu never starts a VM.

## Dependencies

- We recommend **SwiftBar** because it receives more frequent updates than [xbar](https://github.com/matryer/xbar/releases). Use SwiftBar 2.1.2 beta 1 or [later](https://github.com/swiftbar/SwiftBar/releases) to keep submenus accessible after a refresh.
- Python 3.9 or later.
- Install [Colima](https://github.com/abiosoft/colima) and the Docker CLI together with Homebrew.

```sh
brew install colima docker
```

## Installation

Open [colima-plugin.30s.py](colima-plugin.30s.py), click **Download raw file**, and copy it to your plugin folder.

| App | Where to put the file |
| --- | --- |
| SwiftBar | Choose **SwiftBar → Open Plugin Folder…**. This opens the folder you picked on first launch, for example `~/SwiftBar/`. |
| xbar | `~/Library/Application Support/xbar/plugins/` or run `make install` from the repository root. |

Keep only one copy when upgrading. If the icon is missing, run `chmod +x colima-plugin.30s.py` in the plugin folder and refresh all plugins.

## Menu

| Where | Actions |
| --- | --- |
| Stopped | Click **Start default** directly or open **default · Settings and diagnostics** to edit resources or troubleshoot startup. |
| Running | Stop, restart, open SSH or run a command. Quitting the menu bar app leaves the VM running. |
| Containers | Check ports, open a local web service, follow logs, open a shell or restart a container. |
| Images | Pull, inspect, copy a reference or remove an image. **Reload images** bypasses the two-minute cache. |
| Clean dangling images | Preview candidates and confirm before running `docker image prune --force` for this profile. |

Create a profile from the main menu. The plugin asks for CPU, memory and disk in sequence. Leave a prompt blank for the Colima default. To resize, stop the VM and choose **Edit and start…**. **An expanded data disk cannot shrink in place.**

## Language and appearance

**Language / 简体中文** follows macOS by default. Choose English or Simplified Chinese to override it.

| Filename | Effect |
| --- | --- |
| `colima-plugin.30s.py` | Refresh every 30 seconds. In SwiftBar, an outlined cube means stopped and a filled cube means running. |
| `colima-plugin.10s.py` | Refresh every 10 seconds. |
| `colima-plugin.30s.text.py` | Show Colima ○ or Colima ● instead of the icon. |
| `colima-plugin.py` | SwiftBar loads once with no periodic refresh. Menu actions can still refresh it. |

## Troubleshooting

- **Grey submenu after a refresh** — Quit and reopen SwiftBar once. For [SwiftBar #515](https://github.com/swiftbar/SwiftBar/issues/515), versions 2.1.0 and 2.1.1 use inline groups. Click to expand them. To force this mode on other SwiftBar versions, rename the file to `colima-plugin.30s.fold.py`.
- **Startup failed** — Open **Settings and diagnostics → Diagnostics → Start with verbose logging**. Check the latest Colima log and Lima host log. Logs are in `~/Library/Logs/ColimaControl/`. Redact sensitive details before sharing.
- **Rosetta warning** — New Apple silicon profiles on macOS 27+ default to VZ with Linux x86_64 translation. Existing profiles retain their settings. A host capability check cannot confirm guest activation.
- **Docker missing** — Check `docker context ls`. The plugin uses `colima` for default and `colima-NAME` for other profiles. Set `COLIMA_XBAR_DOCKER=0` to skip Docker polling.

Adapted from [unixorn/lima-xbar-plugin](https://github.com/unixorn/lima-xbar-plugin) under [Apache-2.0](LICENSE).

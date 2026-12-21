# Container Control

**English** · [简体中文](README.zh-CN.md)

Manage Apple Container and Colima from one macOS menu bar icon. Refreshing the menu never starts a VM.

## Dependencies

- We recommend **SwiftBar** because it receives more frequent updates than [xbar](https://github.com/matryer/xbar/releases). Use SwiftBar 2.1.2 beta 1 or [later](https://github.com/swiftbar/SwiftBar/releases) to keep submenus accessible after a refresh.
- Python 3.9 or later.

Install either backend or both. The plugin detects the installed commands.

| Backend | Install with Homebrew |
| --- | --- |
| [Apple Container](https://formulae.brew.sh/formula/container) | `brew install container` |
| [Colima](https://github.com/abiosoft/colima) + Docker CLI | `brew install colima docker` |

Apple Container requires Apple silicon and macOS 26 or later. It works without Docker. To upgrade the Homebrew formula, stop the service with `container system stop` (this also stops its containers), then run `brew upgrade container`. For an [Apple installer](https://github.com/apple/container#upgrade-or-downgrade) installation, use `/usr/local/bin/update-container.sh` instead.

## Installation

Open [container-control.30s.py](container-control.30s.py), click **Download raw file**, and copy it to your plugin folder.

| App | Where to put the file |
| --- | --- |
| SwiftBar | Choose **SwiftBar → Open Plugin Folder…**. This opens the folder you picked on first launch, for example `~/SwiftBar/`. |
| xbar | `~/Library/Application Support/xbar/plugins/` or run `make install` from the repository root. |

Move the old `colima-plugin.30s.py` out of the plugin folder when upgrading. If the icon is missing, run `chmod +x container-control.30s.py` in the plugin folder and refresh all plugins.

## Menu

Apple Container and each Colima profile keep one expandable row as their state changes. Choose **Start** under a stopped row. During startup or shutdown, open the backend log or refresh the status. The Lima host log may take a moment to appear on first start.

Running Docker and Apple Container menus start with **Containers**, **Images** and **Storage**. Open **Storage** for disk usage and dangling image cleanup. Each running Colima profile also has **Profile tools** for resources, Docker context, SSH, commands and diagnostics. Restart and stop are below the divider.

**Open plugin log folder** opens `~/Library/Logs/ContainerControl/`. The `Colima` folder contains VM logs by profile. The `AppleContainer` folder records changes made through the plugin. Container output is available from each container’s Logs action.

## Apple Container

Choose **Apple Container → Start** to start services and install the default kernel if needed. Stopping the service also stops its containers. The plugin asks first.

- **Images → Pull new image…** downloads an image. Select an image and choose **Run detached…** to run it with its default command. Optionally enter a TCP mapping such as `8080:80` for local access only.
- **Containers** offers start, stop, logs, shell, inspection and removal of stopped containers. Logs and shells open in Terminal.
- **Disk usage** runs `container system df`. **Clean dangling images** asks before running `container image prune` without `--all`.

**System tools** shows version information and opens the last five minutes of system logs in Terminal, following new entries until you press Ctrl+C.

Apple Container and Colima have separate images, containers and storage. The cube fills when either the Apple service or a Colima VM is running.

## Colima

| Where | Actions |
| --- | --- |
| Stopped | Expand **Colima (default) · Stopped** to start, edit, diagnose or delete the profile. |
| Running | Stop, restart, open SSH or run a command. Quitting the menu bar app leaves the VM running. |
| Containers | Check ports, open a local web service, follow logs, open a shell or restart a container. |
| Images | Pull, inspect, copy a reference or remove an image. **Reload images** bypasses the two-minute cache. |
| Clean dangling images | Preview candidates and confirm before running `docker image prune --force` for this profile. |

Choose **Create and start Colima profile…** from the main menu. The plugin checks the name and suggests a free name if already taken. It then asks for CPU, memory and disk in sequence. Leave a prompt blank for the Colima default. To resize, stop the VM and choose **Edit and start…**. **An expanded data disk cannot shrink in place.**

**Storage → Disk usage** shows used and total space inside the VM, followed by Docker resources. A new VM uses disk space even when Docker is empty. These figures overlap and do not measure the space occupied on your Mac.

## Language and appearance

**Language / 简体中文** follows macOS by default. Choose English or Simplified Chinese to override it.

| Filename | Effect |
| --- | --- |
| `container-control.30s.py` | Refresh every 30 seconds. Works with both backends. |
| `container-control.10s.py` | Refresh every 10 seconds. |
| `container-control.30s.text.py` | Show Containers ○ or Containers ● instead of the icon. |
| `container-control.py` | SwiftBar loads once with no periodic refresh. Menu actions can still refresh it. |

## Troubleshooting

- **Grey submenu after a refresh** — Quit and reopen SwiftBar once. For [SwiftBar #515](https://github.com/swiftbar/SwiftBar/issues/515), versions 2.1.0 and 2.1.1 use inline groups. Click to expand them. To force this mode on other SwiftBar versions, rename the file to `container-control.30s.fold.py`.
- **Startup failed** — Open **Colima (default) → Diagnostics → Start with verbose logging**. Check the latest Colima log and Lima host log. Redact sensitive details before sharing.
- **Rosetta warning** — New Apple silicon profiles on macOS 27+ default to VZ with Linux x86_64 translation. Existing profiles retain their settings. A host capability check cannot confirm guest activation.
- **Docker missing** — Check `docker context ls`. The plugin uses `colima` for default and `colima-NAME` for other profiles. Set `COLIMA_XBAR_DOCKER=0` to skip Docker polling.

Adapted from [unixorn/lima-xbar-plugin](https://github.com/unixorn/lima-xbar-plugin) under [Apache-2.0](LICENSE).

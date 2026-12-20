# Colima Control for xbar and SwiftBar

**English** · [简体中文](README.zh-CN.md)

A standalone macOS menu for Colima profiles and Docker resources. Adapted from [unixorn/lima-xbar-plugin](https://github.com/unixorn/lima-xbar-plugin). The standalone source is `colima-plugin.py`. The old Lima script is no longer distributed.

## Install or upgrade

Use Python 3.9+, Colima with `list --json` and `--profile`, and xbar or SwiftBar. Docker CLI is optional for VM controls. No jq, Poetry, or Python packages are needed.

1. Back up the old plugin outside your plugin folder. Disable duplicated copies.
2. Run `make install` for xbar, or `make install PLUGIN_DIR="/your/SwiftBar/plugins"` for SwiftBar. The installer replaces the file with the same name.
3. Refresh all plugins. The default file is `colima-plugin.30s.py`. To install manually, copy that executable into your plugin folder and use `chmod +x` if necessary.

SwiftBar uses a monochrome cube and xbar uses a hexagon. An outline means no profile is running. A filled icon means at least one profile is running. The text theme uses Colima ○ and Colima ●. For text or symbol themes, rename the file to `colima-plugin.30s.text.py` or `colima-plugin.30s.sf_simple.py`. Legacy theme-first names are recognized by the script. Keep the interval second for hosts that read that part. Change 30s to 1m to poll less often.

## Language and refresh

Choose **Language / 简体中文 → System default, 简体中文 or English**. The default follows the primary macOS language. Chinese locales use Simplified Chinese and other locales use English. Preferences are saved in `~/Library/Application Support/ColimaControl/language`. Docker output, profile names, commands and raw logs remain unchanged.

When copying manually, rename `colima-plugin.py` to `colima-plugin.30s.py`. In SwiftBar, omitting the interval disables periodic refresh. Explicit menu actions can still request refreshes. Use a timed filename to reflect changes made in Terminal.

Stopped profiles have a top-level **Start NAME** button and a separate **Settings and diagnostics** submenu.

## Progress and notifications

While a lifecycle command runs, the plugin requests an immediate menu refresh. SwiftBar shows a monochrome hourglass with the current action. xbar uses text. The affected profile hides conflicting actions until completion. If the host blocks URL callbacks, the next scheduled refresh picks up the status. Successful VM commands update the menu silently. Failures still display an alert.

## Everyday use

The menu never starts a VM on refresh. Leave SwiftBar or xbar running, select a stopped profile and click **Start** when needed. Use **Stop** when done. Quitting the menu host does not shut down existing VMs.

| Menu | What it does |
| --- | --- |
| Containers | See state and host ports. Open loopback HTTP ports, view logs, inspect, restart or run an interactive shell. |
| Images | See tags and sizes, copy references, inspect, pull or remove individual entries. |
| Disk usage | Request a fresh Docker disk usage summary on demand. |
| Clean dangling images | Preview candidate IDs and confirm cleanup for the selected local profile. |
| SSH in Terminal | Open an interactive VM shell in Terminal.app. |

Image inventory is cached for two minutes per profile. Use **Reload images** after changes made outside the plugin. Container state is read at every refresh. Stopped profiles make no Docker calls. Logs follow the last 150 lines in Terminal. Press Ctrl+C to stop following. Shell requires a container with `sh`. The HTTP shortcut is for web services only.

Cleanup checks the Docker context endpoint against the local Colima socket before and after confirmation. A changed candidate list cancels the operation. The plugin calls `docker image prune --force` only after confirmation. Docker decides which dangling images are unused at execution time. Avoid concurrent builds during cleanup. There is no bulk removal of tagged images, containers or volumes.

## Resource editor

Create a profile in one native macOS panel. Enter the profile name, CPU cores, memory and data disk size together. Leave new resource fields blank to use Colima defaults. On supported Apple silicon Macs the panel also offers a translation checkbox.

When editing a stopped profile, unchanged or blank fields retain their values. Invalid fields can be corrected without retyping other entries. A separate confirmation shows the old and new data disk sizes before expansion. **An expanded disk cannot shrink in place.** Cancel to leave the configuration unchanged. Changing CPU or memory alone does not resize either disk.

## Controls

- Running profiles offer Stop, Restart and Run command. For stopped profiles, use the top-level start action or open settings to edit or delete. Transitional states are read-only. Start and stop use `colima start --profile NAME` and `colima stop --profile NAME`. Restart uses Colima's restart subcommand. Normal stops are graceful. Colima may activate a context on startup according to its configuration.
- Editing a stopped VM applies only nonempty changes, then starts it. On Apple silicon with macOS 27 or newer, new profiles default to VZ with Linux x86_64 translation. On macOS 13–26 creation offers a choice. Starting an existing profile respects its saved options. For an existing stopped VZ profile use Diagnostics. Delete asks for confirmation before `colima delete --profile NAME --force`. It does not request `--data`. Back up important data first.
- Run command uses `colima ssh --profile NAME -- PROGRAM ARG...`. Use quotes around arguments with spaces. No interactive terminal. Output is limited to 1800 characters.
- Docker operations explicitly select the standard context `colima` for default and `colima-NAME` for others. Check `docker context ls` if a profile is missing its expected context. Custom contexts are not inferred. A Docker failure leaves VM controls available. Set `COLIMA_XBAR_DOCKER=0` in the plugin environment to skip all Docker polling.
- Actions recheck profile state and use per-profile locks under `~/Library/Caches/colima-xbar/`. A second click cannot run concurrently in this plugin. External CLI actions do not use these locks. If an operation times out, verify `colima list --json` before retrying.
- GUI apps may have a shorter PATH. The plugin appends common Homebrew paths. If Python is missing in the menu host, use your absolute Python 3 path in the first line. Check notification permissions if success notices are missing.

## Startup diagnostics

Choose **Profile → Diagnostics → Start with verbose logging** on a stopped profile. This uses `--very-verbose` and keeps the saved translation setting. A Rosetta warning can occur separately from a VM startup error. The failure dialog prioritizes fatal errors. Check **Latest Colima log** for combined standard output and standard error, then **Lima host log** for VM details if the file exists. **Show Colima Control logs** works even when a profile disappears.

**Check Linux x86_64 translation** queries Apple Virtualization.framework through Swift. The check runs on request, during explicit enable confirmation or to diagnose a failed start with a Rosetta warning. Successful starts leave warnings in the log without a dialog. Without a working Swift toolchain the result is unknown. It never installs Rosetta. On Apple silicon, macOS 27 includes translation for Linux VMs. Host availability alone cannot establish whether Colima enabled translation in the guest. See [Apple documentation](https://developer.apple.com/documentation/virtualization/running-intel-binaries-in-linux-vms) and [Colima issue 1069](https://github.com/abiosoft/colima/issues/1069).

To isolate a warning, **Disable VZ translation and start** requests `--vz-rosetta=false` after confirmation. **Enable VZ translation and start** requests `--vz-rosetta=true`. These are for existing Apple silicon VZ profiles. Colima may persist the setting. The plugin never retries with altered options by itself.

The last two lifecycle command logs per profile are stored in `~/Library/Logs/ColimaControl/` with user-only file permissions. Start, restart, stop and delete rotate these files. Save a copy before further attempts. Logs may contain sensitive paths or environment details. Review and redact them before sharing. No log uploads are performed.

### Root disk size mismatch

When Lima refuses to shrink an existing root disk, the latest verbose startup log may show both sizes. A stopped profile then offers **Diagnostics → Keep … GiB root disk and start**. Check the proposed size before confirming. This passes the original root size via `--root-disk` and leaves `--disk` (container data) alone. No profile is recreated. Requires Colima with `--root-disk` support.

If another action holds the lock, check the action name, PID and start time in the alert. Finish any open prompt or wait for the command. The presence of a lock file alone does not indicate a busy profile.

## Verification

Run `make test` for offline tests. Run `./colima-plugin.py` to inspect the actual menu without starting anything. On a work Mac, use a disposable profile for the first Start → Stop → Start → Restart check. Verify its state in `colima list` and compare containers with `docker --context colima-NAME ps -a`. Cancel Delete and confirm the profile remains. Do not interrupt active workloads for testing.

## Upstream

Based on deepjia's `master` (e8f0d80). Compared unixorn's upstream plugin at 741d053 and a5420e6. Changes since the VM settings work are formatting and equivalent Python simplifications. Colima operations remain separate from Lima. Apache-2.0, see LICENSE.

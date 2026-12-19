# Colima Control for xbar and SwiftBar

A standalone macOS menu for Colima profiles and Docker resources. Adapted from [unixorn/lima-xbar-plugin](https://github.com/unixorn/lima-xbar-plugin). The original Lima script is separate. Install only `colima-plugin` to control Colima.

## Install or upgrade

Use Python 3.9+, Colima with `list --json` and `--profile`, and xbar or SwiftBar. Docker CLI is optional for VM controls. No jq, Poetry, or Python packages are needed.

1. Back up the old plugin outside your plugin folder. Disable duplicated copies.
2. Run `make install` for xbar, or `make install PLUGIN_DIR="/your/SwiftBar/plugins"` for SwiftBar. The installer replaces the file with the same name.
3. Refresh all plugins. The default file is `colima-plugin.30s.py`. To install manually, copy that executable into your plugin folder and use `chmod +x` if necessary.

For text or symbol themes, rename the file to `colima-plugin.30s.text.py` or `colima-plugin.30s.sf_simple.py`. Legacy theme-first names are recognized by the script. Keep the interval second for hosts that read that part. Change 30s to 1m to poll less often.

## Controls

- Running profiles offer Stop, Restart and Run command. Stopped profiles offer Start, Edit and start, and Delete. Transitional states are read-only. Start and stop use `colima start --profile NAME` and `colima stop --profile NAME`. Restart uses Colima's restart subcommand. Normal stops are graceful. Colima may activate a context on startup according to its configuration.
- Editing a stopped VM applies only nonempty changes, then starts it. Choose Rosetta only during creation. Delete asks for confirmation before `colima delete --profile NAME --force`. It does not request `--data`. Back up important data first.
- Run command uses `colima ssh --profile NAME -- PROGRAM ARG...`. Use quotes around arguments with spaces. No interactive terminal. Output is limited to 1800 characters.
- Docker operations explicitly select the standard context `colima` for default and `colima-NAME` for others. Check `docker context ls` if a profile is missing its expected context. Custom contexts are not inferred. A Docker failure leaves VM controls available. Set `COLIMA_XBAR_DOCKER=0` in the plugin environment to skip all Docker polling.
- Actions recheck profile state and use per-profile locks under `~/Library/Caches/colima-xbar/`. A second click cannot run concurrently in this plugin. External CLI actions do not use these locks. If an operation times out, verify `colima list --json` before retrying.
- GUI apps may have a shorter PATH. The plugin appends common Homebrew paths. If Python is missing in the menu host, use your absolute Python 3 path in the first line. Check notification permissions if success notices are missing.

## Verification

Run `make test` for offline tests. Run `./colima-plugin` to inspect the actual menu without starting anything. On a work Mac, use a disposable profile for the first Start → Stop → Start → Restart check. Verify its state in `colima list` and compare containers with `docker --context colima-NAME ps -a`. Cancel Delete and confirm the profile remains. Do not interrupt active workloads for testing.

## Upstream

Based on deepjia's `master` (e8f0d80). Compared unixorn's upstream plugin at 741d053 and a5420e6. Changes since the VM settings work are formatting and equivalent Python simplifications. Colima operations remain separate from Lima. Apache-2.0, see LICENSE.

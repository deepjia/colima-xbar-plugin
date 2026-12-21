# Container Control 3.1.1

- Check Colima names before sizing and suggest an unused name on conflicts.
- Show VM filesystem usage separately from Docker data. Use compact summaries for both Docker and Apple Container.

# Container Control 3.1.0

- Keep one expandable menu per Apple service or Colima profile. Place Start inside stopped menus and keep log access and manual refresh available during transitions.
- Add Apple system logs and version information. Distinguish starting a container from starting the service.

# Container Control 3.0.3

- Add a SwiftBar plus icon for creating profiles. Group disk actions under Storage and move Colima details, commands and diagnostics into Profile tools.

# Container Control 3.0.2

- Name Colima in the main menu’s create action so it is visible before the first profile exists.

# Container Control 3.0.1

- Align the running menus and counts for Apple Container and Colima. Keep backend-specific controls below the shared actions.
- Add a common plugin log folder with separate backend logs.

# Container Control 3.0.0

- Manage Apple Container and Colima independently from one menu. Add Apple service controls, image pulls, detached runs, container actions, disk usage and confirmed dangling image cleanup.
- Replace the old plugin with `container-control.30s.py`. Existing language preferences and Colima logs stay in place.

# Colima Control 2.4.3

- Use system prompts directly. Retry only the invalid field with its original value and keep earlier answers.

# Colima Control 2.4.2

- Request keyboard focus when editing VM resources and offer step-by-step input through system dialogs.

# Colima Control 2.4.1

- Use inline groups on SwiftBar 2.1.0 and 2.1.1 to keep menu actions accessible after refresh. Add an optional `.fold.` filename override.

# Colima Control 2.4.0

- Choose Simplified Chinese, English or the system language from the menu.
- Show a direct Start action for each stopped profile.
- Rename the single executable source to `colima-plugin.30s.py`, remove the legacy Lima script and add a Simplified Chinese guide.

# Colima Control 2.3.0

- Combine profile name, resource fields and translation into one native macOS form.
- Show existing values, preserve input on validation errors and confirm irreversible disk growth separately.

# Colima Control 2.2.0

- Default new Apple silicon profiles to VZ translation on macOS 27 and later. Respect existing settings.
- Keep successful VM actions quiet, including nonfatal Rosetta warnings.
- Display live startup, restart, stop and delete states until the action lock is released.

# Colima Control 2.1.2

- Show the underlying VM error and offer a confirmed root disk size correction for matching Lima shrink failures.
- Identify concurrent actions by operation, PID and start time. Release the VM lock before presenting startup results.

# Colima Control 2.1.1

- Use monochrome outline and filled menu icons. Stopped profiles no longer look like errors.
- Use the system foreground for profile rows and remove the embedded light and dark icon sets.

# Colima Control 2.1.0

- Separate Linux translation warnings from VM failures using a read-only Apple framework probe.
- Add verbose startup, confirmed VZ translation changes and quick access to Lima host logs.
- Capture both output streams and rotate two private lifecycle logs per profile.

# Colima Control 2.0.0

- Separate menu rendering and action dispatch. Verify VM state, serialize actions per profile, display command errors and allow restart.
- Select Docker contexts explicitly, retain image tags, and handle paused containers.
- Confirm deletion, validate resource changes and avoid implicit Rosetta changes.
- Use the same executable menu syntax on xbar and SwiftBar. Add offline tests and correct the installer.

# Lima Xbar/Swiftbar changelog

## 0.0.1 - 1.0.0

- `bash` proof of concept

## 1.1.1

- Rewrite in Python for speed and maintainability.
  - Now have submenus for container and image operations instead of just start/stop the VM
  - We send notifications to the Notification Manager

## 1.2.0

- Add option to pull new image into one of your Lima VMs.

## 1.3.0

- Add option to run an arbitrary `lima` command in a VM.

## 1.3.1

- Add `/opt/homebrew/bin` to the plugin's `$PATH` when it exists and is a directory.

## 1.3.2

- Swiftbar started capturing `stderr` in addition to `stdout`, causing log messages to spam the menu bar. Default to log level critical so we don't spam log messages (that no one was seeing anyway) except when we're testing.

## 1.3.3

dd more candidate directories to be added to $PATH

- Check for `~/homebrew/bin` and `~/homebrew/sbin` to cope when homebrew
  is installed in a user's home directory. Closes <https://github.com/unixorn/lima-xbar-plugin/issues/28>
- While we're in there, check for `/usr/local/sbin`,
  `/opt/homebrew/sbin`, `/opt/local/sbin`, `~/bin` and `~/sbin`
  directories too.
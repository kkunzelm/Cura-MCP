# Changelog

## Unreleased

- Linux desktop support: XDG configuration/data folder discovery for the server
  and helper scripts, Secret Service pairing storage through libsecret, and a
  Linux walkthrough and client template.
- Let a restarted Cura rebind the loopback port on Linux/macOS (no more
  "address already in use" for a minute after a quick restart).
- Add `cura_diagnostics`, `cura_wait`, `cura_screenshot` with layer-range and
  message-dismiss navigation, `export_ufp`, `undo`/`redo`, `printer_wait` and
  named `print_job_action` tools; `set_settings` now rejects and rolls back
  values Cura marks as errors. New plugin module `diagnostics.py`; reinstall the
  plugin and restart Cura.
- Start the UltiTuner helper with `python3` outside Windows and report a missing
  private configuration instead of a bare `APPDATA` error.

## 0.1.14 — November 30, 2026

- Support Cura 5.14 lazy dialog-factory project loading without a summary UI;
  retain same-machine validation and restore per-read hooks on success/failure.
- Publish the locally installed UltiTuner-derived guarded SSH adapter and seven
  added control/audio tools, with upstream MIT attribution.
- Add optional source-only on-demand C310 PCM/WAV service, bounded browser
  jitter buffer and fixed-identity camera launcher; installation remains manual.
- Document verified dual-camera USB topology, port-move recovery, native AUTO
  networking, signal limits, microphone gain and the legacy CPUQuota failure.
- Keep recordings, credentials, operational profiles and vendor assets private.
- Clearly retain pending live AV/buffering, reboot-gain and endurance checks.

## 0.1.13

- Preserve asynchronous native project opening with explicit project/model mode
  and main-thread completion, plus updated scene/settings and camera handling.
- Companion plugin 0.1.13 introduced this project-loading path; 0.1.14 adds the
  Cura 5.14 factory compatibility fix.

## 0.1.12

- Prepare native second-camera discovery and labeled multi-camera snapshots.
- Keep working images when another feed is missing; distinguish unexposed
  camera indices from hardware enumeration or network failures.
- Allow explicitly configured same-printer snapshot-service ports, without
  opening streams or changing printer services.

## 0.1.11

- Add read-only local print progress with elapsed/remaining-time estimates.
- Return bounded webcam stills as inline MCP images with restricted snapshot
  redirects; keep runtime images and job data outside the repository.
- Runtime-only update; no Cura plugin restart required.

## 0.1.10

- Discover preinstalled cloud printer profiles independently of local HTTP
  configuration and select them through native Cura connection management.
- Add guarded connection selection without login automation or print submission.

## 0.1.9

- Add native Cura cloud destination discovery, guarded current-slice submission
  and asynchronous completion/error status with session duplicate protection.
- Re-read an optional user-local printer origin file on each HTTP operation.
- Document connector/plugin restart requirements and cloud verification limits.

## Controller draft 0.2.0

- Separate STM32 Air Manager and Material Station bench targets; suggested Nucleo boards and 3.3 V signal plan.
- Native startup identity, firmware-check/reset requirements and accessory health map.
- Generic UMB/D-Bus extension map, independent probe buses and disabled build guards.
- Physical pin assignments, real STM32 builds, startup and hardware compatibility remain unvalidated.

## 0.1.8

- Target Cura 5.14.0 and document the version-specific setup for 5.13 and 5.14.
- Add native scene editing, per-model overrides, profile management, and STL export.
- Add layer inspection, snapshots, estimates, and cancellable slice comparisons.
- Discover and dispatch native extension menu actions and queue local package changes.
- Include an original STL sample and a repeatable comparison workflow.
- Configure and validate Griffin pauses using Cura 5.14's text layer field.

## 0.1.7

- Reference Cura and printer firmware versions in the setup documentation.
- Developer SSH capabilities, touchscreen capture and experimental UI-input guidance.
- Air Manager register formats, observed ranges, units and status values.

## 0.1.6

- Windows and macOS configuration examples and deployment guides.
- Plugin installer with backup support and local deployment diagnostics.
- macOS launcher integration tests.

## 0.1.5

- Local Cura automation and S5 printer access through 18 MCP tools.
- Model/project loading, settings, slicing, G-code export and native Save/Save As.
- S5 R1 interface documentation and experimental Arduino examples.

See [tested versions](docs/TESTED.md) and [known limitations](docs/KNOWN_ISSUES.md).
Arduino examples are untested on physical hardware.

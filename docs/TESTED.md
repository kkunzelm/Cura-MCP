# Tested versions and evidence boundaries

## November 30 publication validation

MCP runtime 0.1.14 exposes 44 tools; live `ultituner_catalog` and
`printer_microphone_status` calls succeeded in the connected local runtime.
Companion Cura plugin 0.1.14 adds compatibility with Cura 5.14's lazy workspace
dialog factory while retaining the prior reader path. Regression cases cover
active-machine binding, definition mismatch, missing active machine, hook
restoration, and deferred mesh insertion. No printer tuning writes were made.

A live Cura 5.14 project restoration then completed through the new factory path:
three registered color meshes and their group loaded, both saved PLA material
assignments were restored, and the existing Griffin layer-change pause was present.
The native snapshot matched the ornament geometry. No slicing, upload or printer
start was requested in that restoration check. A rapid Cura restart initially
hit an exclusive loopback-port bind conflict; closing the empty instance and
restarting after the socket cleared restored the bridge. Socket exclusivity was
not weakened.

Local offline checks: 12 Node tests pass; Python suite runs 39 tests with 37
passing and two skips; four fake-device microphone lifecycle tests
pass; privacy scan passes with no findings. Controller tests were not runnable
locally because a C++ compiler is absent; unchanged controller sources remain
covered by the Linux CI job. Cross-platform CI results must be checked for the
published commit rather than inferred from Windows checks.

Follow-up hardware results: both stock camera and C310 returned valid snapshots
and concurrent streams, and fixed logical roles plus saved native AUTO-mode
Wi-Fi survived a reboot. See [sanitized field notes](field-notes/S5_R1_USB_CAMERAS.md).
Initial microphone endpoint/browser lifecycle tests passed. The revised browser
jitter-buffer endurance test, newly shared combined AV live test, gain reboot
persistence and long-duration shared-bus/Wi-Fi stability remain pending.
This repository excludes private operational logs/recordings and vendor
firmware/web application bundles. Offline tests are not a hardware guarantee.

Runtime 0.1.12 multi-camera preparation: fresh stdio discovery advertised
37 tools. Native index 0 returned a JPEG; index 1 returned HTTP 404. Inventory
reported available/not_exposed, and a two-index capture returned the working
image with a separate missing-feed result. No USB camera was added and no
printer service was changed. This was the 0.1.12 checkpoint; later stock+C310 concurrent capture is documented below.
Offline tests cover two available indices, partial/all-missing results,
distinct-index validation, and explicitly allowed versus rejected service ports.

Runtime 0.1.11 monitoring: a fresh stdio MCP process advertised 35 tools.
The local progress tool returned current printing state, elapsed time and a
remaining estimate. The webcam tool followed the printer's native snapshot
redirect and returned a JPEG as an inline MCP image block. No print-control
write was made. Offline tests cover time-source fallback, missing estimates,
read-only HTTP methods, snapshot redirect restrictions, MIME/signature checks
and size limits. The captured image and job details remain private runtime
evidence and are not included here. Cura plugin 0.1.10 is unchanged; this
runtime-only addition does not require Cura restart.

Release 0.1.10 on Windows Cura 5.14.0: live discovery found a previously
configured cloud printer profile. Confirmation and native connection selection
returned `selected` with connected/logged-in/active state while the local-IP
environment variable was unset. No upload or print was invoked. A fresh stdio
runtime advertised 33 tools, including seven cloud tools. Switching to a
different physical printer, expired-login recovery and macOS/5.13 selection
remain unverified. Offline tests cover stale/unknown profile IDs, cross-action
token reuse and refusing selection during uploads.

Release 0.1.9 cloud checks on Windows Cura 5.14.0: updated plugin loaded;
fresh stdio runtime advertised 30 tools, including all four cloud tools.
Native cloud discovery returned a connected, logged-in destination with
cached printing state. Local printer job status was readable through the
updated origin-file configuration. No new cloud write was sent in this
endpoint smoke test, avoiding duplication of an active job. Confirmation,
callback/error and duplicate guards are covered offline, not an end-to-end
new-tool submission result. Existing MCP client sessions must reconnect to
reload the runtime and discover the new tools.

| Component | Baseline | What is established |
|---|---|---|
| Cura | 5.14.0 | Windows desktop smoke tests covered scene edits, slice comparison and cancellation, settings restoration, preview, layers, STL and profile export, extension discovery and package inventory |
| Cura | 5.13.0 | Earlier Windows baseline covered settings, staged load, slice/export and native Save/Save As |
| Printer | UltiMaker S5 R1, firmware 9.0.3.0 | Read-only API/source inspection and printing/recovery research; not every cataloged write tested |
| Node | 20+ required; offline checks on Node 22 | Dependency-free stdio server and mock transport tests |
| Python | 3.10+ recommended | File/archive/transport fixtures and privacy checks; Cura uses bundled Python |
| macOS | Hosted macOS offline CI; deployment guide/helpers provided | Platform launch paths and Keychain code provided; updated live Cura/tunnel installation not verified |
| Linux | Debian 13, XFCE, GNOME Keyring 48, Cura 5.14.0 AppImage, Node 20, Python 3.13 | Live plugin load, XDG path discovery, Cura status/inspect/settings reads, unpaired printer reads, and pairing through `/auth/request` with the key stored in and read back from the Secret Service (`/auth/check` authorized, `/auth/verify` ok). Live print on an Ultimaker S5 (firmware 9.0.3): model load, `add_griffin_pause`, slice, G-code export, `upload_gcode` with automatic start, pause and resume through `print_job_action`, the Griffin pause at the set layer followed by a client resume, and `printer_wait` for state changes and for the end of the job. `export_ufp` refused the slice with an active post-processing script, as designed. Abort, delete of a queued job and move-to-top not exercised on the printer |
| STM32 controller draft | Portable C++11/native, role-local sensor tests, both role-sketch stub paths and build guards | No real STM32 core compile, timing/memory, electrical or accessory interoperability result |

No raw logs, screenshots, printer UUIDs, firmware dumps, backup metadata, project
files, workstation paths or personal test evidence are included. The repository
includes an original sample STL. Public test
results contain aggregate outcomes only. Test addresses are loopback; fixture
secrets are deterministic dummy strings and are not working credentials.

The offline suites cover exact-request confirmation, one-use/expiry checks,
busy-printer restrictions, staging symlink boundaries, native save planning and
atomic archive validation. They never require the actual printer. Hardware/native
tests model protocol, calibration and control logic; they do not prove physical IO.

For the reproducible setup, see [platform configurations](PLATFORM_CONFIGURATIONS.md),
[macOS](MACOS.md) and [Windows](WINDOWS.md). Hosted runner tests do not establish
a live Cura GUI install or actual Keychain pairing on either Mac architecture.

Published integration commit `aa22a5e` passed all four hosted jobs: Linux,
Windows, macOS bridge checks and the Linux controller build/tests. Evidence:
[GitHub Actions run](https://github.com/mjklopfer/Cura-MCP/actions/runs/46495949552).
Later documentation-only results should be evaluated at their own commit.

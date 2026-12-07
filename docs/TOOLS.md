# MCP tools

There are 50 tools. The [complete local HTTP inventory](ENDPOINTS.csv) lists printer method/path operations. Read-only inspection of Cura
uses an authenticated loopback POST internally to schedule work on Cura's main
thread; it does not imply a printer write.

| Tool | Purpose |
|---|---|
| cura_status | Read loopback bridge status |
| printer_status | Read printer/cluster job status |
| printer_print_status | Read progress and elapsed/remaining print-time estimates |
| printer_camera_snapshot | Return one bounded webcam still as an inline MCP image |
| printer_camera_inventory | Probe selected native camera indices, default 0 and 1 |
| printer_camera_snapshots | Return labeled stills with partial-success handling |
| printer_wait | Wait, bounded, for a job state change or for printing to stop |
| ultituner_catalog | List optional extended operations and upstream license |
| ultituner_inspect | Read firmware patterns/settings through pinned SSH |
| confirm_ultituner_operation | Bind exact allowlisted operation to state/fingerprint |
| ultituner_operation | Execute a matching confirmed operation with backups |
| printer_microphone_status | Inspect optional microphone service without capture |
| printer_audio_capture | Return a bounded 1–30 second WAV |
| printer_av_capture | Save separate 1–60 second combined AV capture locally |
| preflight_print_action | Check requested upload/start readiness |
| create_print_confirmation | Bind upload/start to an exact request and state |
| upload_gcode | Transfer an authorized staged printable file |
| start_print | Explicitly start the authorized queued job |
| create_cura_confirmation | Bind a staged file load and project/model mode |
| load_cura_file | Load the authorized model/project into Cura |
| printer_api_catalog | List printer/cluster method/path inventories and schemas |
| printer_api_read | Read bounded supported GET endpoints |
| confirm_printer_api_write | Prepare a one-use printer write confirmation |
| printer_api_write | Execute the matching authorized printer write |
| confirm_print_job_action | Bind pause/resume/abort or one queued-job delete/move-to-top |
| print_job_action | Execute the matching authorized print-job action |
| cura_inspect | Inspect Cura's configured machine, settings/scene/backend context |
| cura_settings | Read effective global/extruder setting values |
| cura_configuration | Inspect printer, material, core, intent, and profile choices |
| cura_extensions | List extensions, native menus, packages and post-processing scripts |
| cura_navigate | Open a supported Cura stage, tool, or dialog |
| cura_snapshot | Capture a native PNG of the active plate |
| cura_screenshot | Capture the Cura window as displayed, including the layer preview |
| cura_diagnostics | Explain a blocked slice: setting errors, objects outside the plate, Cura messages |
| cura_wait | Wait, bounded, for a slice, project load or project save |
| cura_estimates | Read duration and material estimates for the active sliced plate |
| cura_layers | Inspect layer markers, feature types and tool changes |
| cura_comparison_status | Poll a slice comparison |
| cura_comparison_cancel | Cancel a comparison and restore temporary settings |
| confirm_cura_operation | Bind a desktop action to an exact request and applicable state |
| cura_operation | Execute the authorized Cura operation |
| cura_project_save_status | Poll native project-save completion or failure |
| cura_path_info | Check a path from Cura's process without returning its contents |
| cura_cloud_devices | Discover native cloud destinations and cached state |
| cura_cloud_connections | List preinstalled cloud printer profiles and selection |
| confirm_cura_cloud_connection | Bind selection of an existing cloud printer |
| cura_cloud_connect | Select profile and native cloud output without printing |
| confirm_cura_cloud_print | Bind current slice and explicit cloud destination |
| cura_cloud_print | Start asynchronous native cloud submission |
| cura_cloud_print_status | Poll submission success/pending approval/error |

See [cloud workflow and deployment](CLOUD_PRINTING.md). Updating the installed
plugin requires a Cura restart; new tool discovery also requires an MCP runtime
restart/reconnect. The old connected tool list does not update itself.

The [print monitor and webcam tools](PRINTER_MONITORING.md) are runtime-only
features and do not require a Cura restart or plugin update.

The catalog exposes 94 printer templates/120 operations and 36 cluster templates/
41 operations. Each method is discovered through existing generic tools rather
than adding one MCP tool per printer control. Structural interface schemas are
preserved; vendor prose and examples are omitted from this public release.
Wi-Fi status GET is a separately attributed interface supplement, not a guessed
write API. Unbounded camera streams and active diagnostic sampling remain blocked
by the read transport even when their schema appears in the catalog.

Write confirmations expire after five minutes, are one-use and bind the exact
request. Printer state is rechecked before execution. Most configuration/motion
writes are blocked while busy; confirmed job pause/resume/abort and the narrow
allowlisted operations still require explicit operator intent. The code does not
create an independent human UI approval step: the MCP client/operator must honor
the tool descriptions. A confirmation token alone is not evidence of human consent.

## Slicing workflow helpers

- `cura_wait` polls on the client's behalf for at most 120 seconds and returns
  `finished:false` at the timeout. A slice counts as finished only when Cura
  reports Done twice in a row, because Cura resets a stale Done shortly after a
  change. A slice that cannot run returns `succeeded:false` with diagnostics.
- `cura_diagnostics` lists error-state settings with the limits Cura validated
  against, objects outside the build area and the messages currently visible.
  Dismissed messages are not kept.
- `set_settings` rejects values that Cura puts in an error state and restores
  the previous values; nothing is changed. Values in a warning state are applied
  and returned as `validation_warnings`.
- `export_ufp` writes the active build plate's finished slice as a new `.ufp`
  in the staging folder, with Cura's thumbnail and material profiles, through
  Cura's own writer. It refuses while post-processing scripts are active, because
  Cura applies those only in its own output path; use `export_gcode` then.
- `cura_screenshot` returns the window as displayed. Choose the stage with
  `cura_navigate`; with `view: preview`, `layer` and `minimum_layer` set the
  displayed layer range (switch to preview first; the layer view loads its data
  a moment later), and `view: dismiss_messages` closes pop-ups that cover
  the model. Both change only what Cura displays.
- `undo` and `redo` are `cura_operation` actions bound to the inspected scene.

`printer_wait` polls every five seconds for at most ten minutes. An unreachable
printer is never reported as finished. `print_job_action` covers pause, resume
and abort of the active job and delete or move-to-top of one queued job; queue
changes are allowed while another job prints but are refused for any job that
is not in the queued state. They use the same confirmation and transport as
`printer_api_write`.

## Save and Save As

Prepare `confirm_cura_operation` with one of these argument objects, review its
resolved target, then call `cura_operation` with identical arguments plus the
returned confirmation token:

```json
{"action":"save_project","mode":"save"}
```

```json
{"action":"save_project","mode":"save_as","file_name":"example.3mf"}
```

```json
{"action":"save_project","mode":"save_as","file_name":"example.3mf","folder":"/path/to/projects","create_folder":true}
```

Save uses the known current project location and refuses an intervening file
change. Save As refuses an existing destination. If the path is not known, use
an explicit Save As. The native `ThreeMFWorkspaceWriter` runs through `UM.Job`;
archive structure and integrity are checked before atomic replacement. Poll the
returned `operation_id` with `cura_project_save_status` until completed or failed.
Do not assume acceptance equals completion or edit the workspace during a save.

See [optional SSH/audio setup and validation limits](ULTITUNER_AND_AUDIO.md).

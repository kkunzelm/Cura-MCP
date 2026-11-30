# Optional S5 media source

Original source, not a turnkey firmware installer. No vendor HTML/JS bundle,
binary ALSA library, private network profile, credential transport, or recording
is shipped. Review compatibility and install only while the printer is idle.

- `fixed_camera_launcher.py`: validates role 0 against unique stock 28c7:3841
  capture identity and role 1 against C310 046d:081b; uses `/dev/s5camera0` and
  `/dev/s5camera1` aliases created by your local udev rules. Logical roles do not
  depend on raw `/dev/videoN` numbering. An absent or ambiguous stock camera is
  refused. It uses installed mjpg-streamer binaries/plugins and camera ports.
- `microphone_service.py`: loopback-only HTTP at port 18082, shared on-demand
  capture, max four clients, bounded queues, missing-device failure and shutdown
  after last disconnect. Needs a compatible private `libasound.so.2` beside the
  service; verify source/hash yourself. No system package is automatically installed.
- `microphone_viewer.js`: additive DOM viewer/player component for a separately
  installed same-origin reverse proxy. It does not patch a vendor web bundle.
- `remote_capture.py`: bounded framed audio/video capture component for an
  authorized SSH session. Source clock is printer monotonic; not hardware sync.
- `test_microphone_service.py`: fake-device lifecycle tests; no real recording.

A local deployment must separately create identity-specific udev rules, independent
systemd camera instances, a microphone unit and same-origin `/microphone/` proxy
with buffering disabled, and integrate the viewer with the local UI. Back up
original bytes, hashes, permissions and prior enabled/active service state before
changes; maintain an exact reviewed rollback. Do not overwrite modified files
blindly or restart a working print. Do not add CPUQuota or CPUAccounting on the
tested legacy S5 R1 kernel; see the scheduling incident in the field notes.

Run offline lifecycle checks with `python contrib/s5-media/test_microphone_service.py`.
Check the linked [extended-control guide](../../docs/ULTITUNER_AND_AUDIO.md)
for endpoint and validation boundaries. Printer service deployment and full
rollback are not tested by the offline test suite.

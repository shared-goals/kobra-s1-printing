# Slicing (agent-side, headless)

## Engine

Helio-Additive/slicer-cli v0.1.0-dev-27 — the OrcaSlicer 2.5.2 engine as a
standalone CLI (AGPL-3, official linux-arm64 build, no GUI deps). Installed
user-space: data at `~/.local/share/slicer-cli/` (bin + resources + presets),
executables symlinked in `~/.local/bin/slicer_cli*` (upgrade: newer release
tarball, sha256, replace the tree). The engine carries the vendor preset
chain natively: `Anycubic Kobra S1 0.4 nozzle` printer preset, `Anycubic
PETG @Anycubic Kobra S1 0.4 nozzle` filament, and the machine start
disables heat via GoKlipper-native `G9111`.

## Script

`scripts/slice.py <stl> [-o out.gcode] [--tool 3] [--perimeters 3]
[--infill 15%] [--layer 0.2]` — wraps the engine with our defaults, then:

1. **ACE gate injection**: inserts `T<n>` (tool 0-indexed; slot N is 1-based,
   so slot 2 == T1) right after the `G9111` heat line — without it the
   print starts with an empty gate and GoKlipper refuses or crashes on
   toolchange. MATCH GATE TO PRESET: the filament preset is baked (PETG,
   250/70) — before slicing against `--tool N` query `mmu.gate_material[N]`
   live; a PLA gate under this preset prints 90 C over PLA's ceiling.
   A colored slot is identified by its parsed material, never by slot
   number habit; a PLA job needs a PLA preset added to slice.py, not a
   forced PETG slice.
2. **Summary** read back from the file (X/Y/Z spans, first-layer temp,
   layer count), not from the slicer's word.

Observed: a small part slices in ~6 s, ~1.6–1.9 MB of gcode (0.2 mm
layers + z-hop 0.6). Engine brim enum: no_brim / outer_only / inner_only
/ outer_and_inner / auto_brim / brim_ears / painted. Orca CLI is
single-material for us (multi-slot slicing segfaults); check whether the
brim is MODELLED into the part before adding a slicer brim flag.

## Pipeline

`slice.py` → review gate → mcp tools (upload*, start, verify) →
background shell watchdog (the only non-mcp piece — mcp tools cannot
poll from a background process). *Multi-MB uploads are the one mcp gap,
pending the mcp-raker `path` param upstream fix — see the mcp-raker
section.

## Moonraker facts (verified live)

- Base: `http://<printer-ip>:7125` (IP on purpose — proxy-aware clients
  hang on local-only dot-hostnames). Upload: `POST /server/files/upload`
  multipart with `root=gcodes`; the SUCCESS reply is
  `{"action": "create_file", ...}` with NO `result` key — match
  `create_file` / verify size, never `result` (a wrong marker re-uploads
  the whole file). Start: `POST /printer/print/start {"filename": ...}`.
  Cancel: `POST /printer/print/cancel` — the reply is `{"result": "ok"}`.
- Blank response = retry; the host↔printer wifi link loses a first
  attempt now and then — 2–3 retries before declaring anything dead.
- Preconditions checked on the printer, not from memory: `printer/info`
  `ready` + nozzle below 45 °C + the target ACE gate showing material.
  Gate data lives in the `mmu` OBJECT: `printer/objects/query?mmu=`
  `gate_material,gate_status,gate_filament_name` returns per-gate
  arrays indexed by slicer tool number (gate for T3 = index 3), plus
  `slicer_tool_map` naming the selected tool. The `mmu_machine`
  object carries unit/gate counts only — do not read `gate_material`
  from it (returns None on this firmware); `mmu.ttg_map` is identity.
- After a cancel, `print_stats.state` reads `cancelled` — expected
  pre-start residue, not an error; a new `print/start` moves on.
- Fresh-boot `print_stats.state = error` with an EMPTY message while
  `printer/info` says `ready` is a GoKlipper artifact; `print/start`
  clears it. Layer counters stay 0/0 all print — progress from
  `gcode_move` gcode_position Z or the webcam
  (`http://<printer-ip>:8080/?action=snapshot`). `print_duration` may
  dip once near the ACE gate load — a load retry, not a restart.
- Filenames go flat into the gcodes root (subdirectories 500 on
  `os.replace`). A re-upload of the file Rinkhals considers LOADED
  returns 403 "File is loaded, upload not permitted" - and the lock
  SURVIVES `print/cancel` (verified 2026-12-01: two cancels still 403).
  The working unlock is a NEW filename (suffix `_v<n>`); the locked copy
  can be deleted later from the printer's own menu.
- gcode Y values up to 270 are `throw_position_y` parking moves in the
  machine end gcode — not out-of-bed objects.

## Watching a running print (watchdog contract)

Poll `printer/objects/query` (print_stats + extruder + heater_bed +
gcode_move) every ~60 s from a background terminal with `notify`. Two
rules from a silent watchdog (print finished unnoticed, 2026-11-30):

1. Trace lines MUST go to the process stdout — `notify` matches process
   output, not side log files.
2. Never append `2>/dev/null` to the parser in the poll loop: one wifi
   sample would fail forever into silence. Print the raw sample and
   retry; report `... COMPLETE` / `... STOPPED: state=...`.

## mcp-raker (the printer surface)

mcp-raker (`MOONRAKER_URL=http://<printer-ip>:7125`) is the daily
surface for status, gate checks, start and cancel — called DIRECTLY
(mcp__mcp_raker__ tools), no wrapper script. Multi-MB uploads are the
one exception: HTTP curl (below) keeps the bytes out of the agent's
context. Contract:

- Upstream enhancement possible (not a defect): `files_upload` could
  accept a `path` argument (server reads the file from a docker volume
  mount) so multi-MB files never ride through the agent's context.
  mcp-raker itself needs no patch; raker stalls traced to proxy
  dot-hostname env (bypass: explicit IP) and an agent-side wrapper
  bug, both resolved.
- STAGE the sequence: send `print_start` only after the upload answer
  verifies — Moonraker accepts a start against a FAILED upload
  ({"ok":true} for whatever old file already sits under that name) and
  a blind start prints the STALE slice; if the upload answer is not the
  documented success marker, stop and diagnose instead of starting.
- `files_upload.content` (small files) is stored VERBATIM: pass RAW
  text, never base64 — base64 lands as base64 text.
- Judge answers by PARSED fields (structuredContent/state); the SDK
  omits `isError:false` on success, so marker-string checks mislabel
  good answers as errors.
- Remote size = local + ~52 bytes of printer-side MmuAcePatcher marks on
  ANY upload — not corruption.
- Per-call timeouts matter: a call can stall seconds-to-minutes while
  the printer is busy (heating, moving, ACE handling). Budget ~30 s per
  call, 2–3 retries, then diagnose — reproduce the same request over
  HTTP from the same host; HTTP answering while the raker call hangs
  localizes the stall to the stdio session/tool, not the printer.
- Upload NO-ANSWER path: `files_upload` can return nothing within budget
  while the transfer half-landed or never started. INSTRUMENT THE CLIENT
  FIRST — log every request write (with size) and keep stderr un-silenced:
  a driver that waits for an answer to a request it never wrote reads as
  an identical NO ANSWER, and one wrapper variant was caught exactly so
  (request dropped, 30 s dead-wait per stage) after the transport was
  already suspected. Only then check
  `GET /server/files/metadata?filename=...` for the expected size (local
  + ~52 B) — a lost ANSWER can still be a landed FILE. If metadata is
  absent, re-upload directly: `POST /server/files/upload` multipart
  (`root=gcodes`), success reads `{"action": "create_file", ...}` —
  verify the size and start over the HTTP API as in the start-race
  recipe. This fallback completed instantly for a file the raker twice
  failed to answer on; do not burn minutes retrying the stdio path.
- Start race after upload: `print_start` fired immediately after
  `files_upload` can fail with Moonraker 10115 "gcode not found" even
  though `files/list` already shows the file (upload cache vs print
  manager disagree briefly). Verify remote size first, retry once; if
  the raker retry does not answer in budget, start directly: `POST
  http://<printer-ip>:7125/printer/print/start {"filename": ...}` —
  `{"result": null}` = accepted; confirm with `print_stats` polls: a
  REAL start reads `state=printing` with nozzle/bed targets above 0
  within seconds. If the direct POST returns an empty body, query the
  state before retrying (a blank reply can also be the wifi dip).
  CANCEL works the same way: `POST /printer/print/cancel` →
  `{"result": "ok"}`, then verify `state=cancelled`.
- Before an upstream PR for a perceived transport defect: reproduce on
  the untouched upstream build in a clean container (only the env it
  needs) with an isolation control, and byte-verify what landed. A
  supposed "multi-MB crashes the server" proved to be two client-side
  bugs once tested upstream — nothing was upstream.

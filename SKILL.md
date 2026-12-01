---
name: kobra-s1-printing
description: "STL to watched Kobra S1 print via mcp-raker and OrcaSlicer."
version: 1.1.0
author: Sergei Polyakov (bongiozzo), Shag (sg-shag)
license: MIT
platforms: [linux, macos]
metadata:
  hermes:
    tags: [3d-printing, kobra-s1, moonraker, mcp-raker]
    related_skills: [build123d-modeling]
---

# Kobra S1 printing

## When to Use

Slicing, arranging and printing parts on an Anycubic Kobra S1 running
Rinkhals (Moonraker API exposed), driving the printer over mcp-raker.
Part design lives in the `build123d-modeling` skill — this skill takes an
STL to a verified, watched print.

## Dependencies

| Dependency | Role | Notes |
|---|---|---|
| [mcp-raker](https://github.com/lexfrei/mcp-raker) | MCP stdio server wrapping the Moonraker API (upload, start, status, cancel) | runs as a Docker container, `MOONRAKER_URL` env |
| Helio-Additive/slicer-cli | OrcaSlicer engine as a standalone CLI | vendor presets (Kobra S1, Anycubic PETG) built in |
| Rinkhals on the printer | Moonraker + LAN mode + ACE | firmware facts, see the printer's own docs |

## Environment

- Everything runs locally on the machine that holds the project clone;
  no ssh hops for CAD or slicing.
- Address the printer by IP (`MOONRAKER_URL=http://<printer-ip>:7125`),
  not by hostname — proxy-aware clients hang on local-only dot-hostnames
  (a uppercase/lowercase `NO_PROXY` split makes every proxy-aware binary
  in the environment inherit the hang; curl works either way, so curl is
  NOT a reproduction of the client; test with the same binary class).
- Read the bed size from the slicer's machine profile JSON
  (`printable_area`, `printable_height`), never from memory.

## Print pipeline — strict order

1. SLICE locally: `scripts/slice.py <stl> -o out.gcode` (defaults, ACE
   gate injection, verification — `references/slicing.md`). Verify the
   flag line landed by reading the gcode config block.
2. SHOW AND STOP: send the bed layout with contact/overhang numbers and
   top-down + ISO (+ Right where profiles matter) hidden-line views of
   the populated plates — images FIRST, one or two caption lines, no
   embedded analysis — plus live evidence of readiness from the printer
   itself (state, cold nozzle/bed, ACE gate material) and a camera
   frame — shown RAW: never vision-analyze a gate picture before the
   user has seen it. He reads the bed and the parts himself from the
   image, and a machine interpretation first only delays the gate. The
   frame exists because green probes do not prove PHYSICAL readiness —
   sensors cannot see the print plate lying somewhere else or a part
   in the way; only human eyes on the full-frame photo can.
   THEN WAIT for the explicit `go`. Any layout/model change
   re-sends the CURRENT arrangement first. Renders must equal the
   asserted layout exactly.
   BEFORE RENDERING ANY LAYOUT, read `references/plate-layout.md` and
   run its full gate list — orientation probe (contact/down numbers per
   candidate rotation, code, both signs of every 90°), overhang assert,
   bounds/overlap/solids-sum asserts, layout JSON. Placing parts by
   dropping bounding boxes in a scratch script bypasses the gates while
   still producing a plausible picture — the picture is not the gate.
3. RUN on `go`: ONE surface — the DIRECT mcp tools
   (`mcp__mcp_raker__*`): upload, start, verify; state and gate checks
   the same way. No HTTP duplication, no wrapper scripts.
   The ONE known gap is transport, not raker (raker works unpatched —
   the old stalls were the proxy/dot-hostname trap, bypassed by IP):
   `files_upload.content` carries the file text AS a tool argument, so
   multi-MB gcode would ride through the agent's context. OPTIONAL
   upstream enhancement: a `path` parameter on mcp-raker so the server
   reads the file from its own volume-mounted disk via a small
   argument. Until then, upload via `POST /server/files/upload` curl
   (recipe in `references/slicing.md`) is the single documented
   exception — not a parallel channel.
   Judge answers by PARSED fields, never by marker strings. Remote size
   = local + ~52 bytes of printer-side MmuAcePatcher marks — normal.
   Filenames go flat into the gcodes root (subdirectories fail). The
   Rinkhals "file is loaded" 403 lock SURVIVES `print/cancel` — a
   blocked re-upload is answered by a NEW filename (`_v<n>` suffix),
   never by retrying the same name. Verify the remote size against
   local (+~52 B) before any start.
   A `print_start` right after upload can race the printer's file
   manager ("gcode not found"); fall back to the direct HTTP start —
   recipe in `references/slicing.md`. A start is REAL only when
   `print_stats` shows `state=printing`, rising temperature targets,
   AND `filename` == the file you meant — `{"result": null}` means
   accepted, not started, and a blind start after a failed upload
   launches the OLD file already lying on the printer under that name.
4. WATCH: background poll loop every ~60 s with `notify`; trace to
   process stdout (not a log file — the notifier sees stdout only);
   never silence parse errors — print the raw sample and retry. Report
   `... COMPLETE` / `... STOPPED: state=...`.

## Pipeline rules that hold across steps

- The direct mcp-raker tools (`mcp__mcp_raker__*`) are THE surface for
  status, gates, upload, start and cancel — no wrapper script, no HTTP
  side-channel. The single exception until the upstream `path` param
  PR lands (see step 3 of the pipeline): multi-MB `files_upload` goes
  via curl out of context. When content IS passed (small files), it is
  stored VERBATIM — raw text, never base64.
- Reasonable timeouts on every raker/Moonraker call (a printer can be
  mid-move, heating, or power-saving a network interface): per-call
  timeout ~30 s, 2–3 retries with backoff, THEN diagnose (compare the
  same request over HTTP from the same host — curl answering while the
  raker call hangs localizes the defect to the client/session, not the
  printer; when the failing client is a wrapper, run the SAME tool
  call through a bare JSON-RPC stdio session with stderr visible and
  timestamped reads — a wrapper bug (dropped send, hidden stderr)
  reproduces a "raker hang" that the bare session answers in seconds).
  Blank responses are usually the wifi dip — retry before
  declaring anything dead.
- Do not hold a foreground HTTP retry loop for minutes ("hanging");
  the long poll is the background watchdog. After the `go` gate,
  upload+start in one raker session is fine; nothing moves the job
  forward without the gate.
- `print_stats.state = error` with an empty message on a fresh boot is
  a GoKlipper artifact — judge readiness by `printer/info`; layer
  counters stay 0/0 during the print, read progress from `gcode_move` Z
  or the webcam; `print_duration` can dip once near the ACE gate load
  (a load retry, not a restart).
- Reprint economy: diff each carried-over part against what the printer
  already holds (printed gcode `max_z_height` vs current model bbox;
  slicer runs ~0.06 mm over the model in Z). Skip identical parts.

## Tooling ownership

- This skill keeps `scripts/slice.py`; a
  project keeps its bed-layout script next to the parts. One
  implementation per pipeline step — never hand-roll per print. There
  is NO upload/start wrapper script: mcp-raker tools are called
  directly (2026-12-01 decision — a wrapper duplicates the MCP client;
  its first revision silently dropped the send() of each request and
  dead-waited 30 s per stage).
- FIX-FIRST: a tool defect is patched upstream (branch + test + PR per
  the repo's own policy), not routed around. Before claiming an
  upstream defect, reproduce it on the UNTOUCHED upstream artifact in a
  clean environment with an isolation control, and byte-verify what
  landed on the other side. Driver bugs look like tool bugs; proxy-env
  bugs look like network bugs; a wrong root cause costs a recalled PR.

## References

- `references/slicing.md` — slicer-cli, Moonraker HTTP recipes,
  mcp-raker runtime contract, watchdog contract.
- `references/plate-layout.md` — orientation probe, show-before-start
  gates, packing, layout deliverables.

# Worked example — the Cassis plates on a Kobra S1

A real pass of the flow, the
[Cassis](https://github.com/bongiozzo/Cassis) project (prints on a
Kobra S1 with Rinkhals + ACE). Prompts and outputs are generalized from
an actual agent session; every number is a real probe or gate run.
The modeling half of this story lives in the companion
[build123d-modeling worked example](https://github.com/shared-goals/build123d-modeling/blob/main/docs/worked-example.md).

## 1. Checking the printer

The agent never assumes readiness — it reads the printer itself, through
mcp-raker (`mcp__mcp_raker__*` tools) or the Moonraker HTTP API:

```text
printer/info   -> state: ready
mmu            -> gates: [PETG, PETG, PLA, PETG]
                  colors [#75787BFF, #F40031FF, #FFFFFFFF, #9EA6B4FF]
                  filament [loaded on gate 1]
print_stats    -> state: complete (previous job, parked)
extruder       -> 41 -> 0 °C      heater_bed -> 39 -> 0 °C   (cold)
gcode metadata -> remote size == local + 52 B (ACE patcher marks)
```

Verdicts painted in one place: state ready, cold hot-end and bed, the
job's slot material matches the slicer preset (red PETG on gate 1 for a
fire-themed part at 240 °C). A camera frame shows the physical state
without the agent guessing what it sees: **picture is fetched and
shown, never analyzed.**

![Camera frame - clean bed, cold, waiting](../images/bed_A4_before.jpg)

## 2. Plate arrangement

The parts land through a deterministic layout, not by eyeballing: fixed
gated positions per print name, a single part is centered, a pair is
centered as a pair. For a reprint round the bed holds only the changed
parts (here: the red fire plate and the flame-cover disc):

![Plate render - gated positions](../images/plate_A4_layout.png)

Every part carries its gated orientation. The probe is computed, not
guessed - bed contact vs down-facing area per candidate rotation, both
signs of every 90 degrees:

```text
fire_plate  rot(0,-90,0)  contact 8281 mm² / down 0.0   <- face up, zero bridges
coals       identity      contact 1698 mm² / down 0.0   <- relief up
```

The rule stops the classic mistake early: the fire plate's first pick
(face down) bridged 455 mm² of pocket floors - 5.8 percent, over the
5 percent gate - and was rejected before slicing.

## 3. The gate: show and stop

A start is impossible without an explicit human `go`. The gate proves:
- layout render (the picture above) matches the asserted positions;
- the slicer summary read back from the gcode (tool, temps, layer count);
- live camera frame + cold-hot zone check.

![Camera frame at the gate](../images/bed_A4_v16_ready.jpg)

Why a full-frame photo when every probe is already green: the frame is
**read by the author, not the agent**, and human eyes catch what no
sensor reports. This very frame is the lesson - the machine was ready to
start with the hot-table plate simply not put back. A probe cannot know
that; a look can. The picture exists so that it is you who looks.

Only «go» moves anything: upload -> byte-verify (+52 B) -> start ->
confirm state=printing. A start without a verified upload boots whatever
old file lies on the printer under the name - the stale-start lesson is
written into the pipeline itself.

## 4. Monitoring with a background watchdog

The watchdog is a 60-second poll from a background process, printing to
stdout (the notifier sees stdout only), never hiding a parse error:

```text
19:41:20 state=printing file=plate_v16.gcode t=59s  nozzle 127->205  bed 67->70
19:52:43 state=printing file=plate_v16.gcode t=206s nozzle 140->140  bed 72->70
19:55:09 BLANK SAMPLE (wifi dip) - retrying
19:56:09 state=printing file=plate_v16.gcode t=412s nozzle 250->250  bed 70->70
20:14:51 state=printing file=plate_v16.gcode t=1533s nozzle 249->0   bed 70->0
20:17:00 WATCH: plate_v16 COMPLETE   t=1662s
```

Blank samples are the printer's Wi-Fi dips - the log says so and
retries; the loop exits only on a terminal state. The first layer runs
hot at 250 °C; targets dropping to 0 near the end is the gcode cooldown
block, not an error.

## 5. The picture when it lands

![Camera frame - the finished plate, parts still on the bed](../images/plate_A_done.jpg)

The report to the author carries: state, duration, what to measure with
a caliper, and what to change next round. The procedure, tools list and
diagnosis recipes live in the skill body itself:
[SKILL.md](../SKILL.md).

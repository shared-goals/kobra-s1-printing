# Plate layout: arranging a part set on the print bed

## Orientation rule (hard gate)

Before placing a part, pick the rotation that puts the FLATTEST side on
the bed and yields ZERO down-facing (support-needing) area. Verify by
code, never by eye: for every candidate rotation count `contact` (faces
with normal -Z within 0.05 mm of bbox min z) and `down-facing` (faces
with normal -Z above the epsilon) — print both numbers per candidate;
pick max contact / zero down. Enumerate BOTH signs of every 90-degree
rotation (`Rot(0,+90,0)` AND `Rot(0,-90,0)`, likewise about X) — a
stepped or tabbed profile rests on its tabs under one sign and on its
full face under the other, so a partial enumeration silently returns a
wrong verdict. Real anchors from prints: a plate with a boss on one
side reads ~1100 mm2 contact / ~11600 mm2 of overhang as-modeled and
MUST be `Rot(180,0,0)` (~12800 / 0); a C-profile leg on its tab side
gives 26 / 1894, on the full face the opposite sign gives 1939 / 0 —
same part, opposite sign, opposite verdict. Re-run this probe for EVERY
new arrangement, even for a part oriented correctly in a previous
layout — flattening the bounding box onto the bed is auto-flat, not a
verified orientation (the same plate flips from 0 to ~12k mm2 of
overhang between identity and `Rot(180,0,0)`).
A probe you just wrote is itself unverified: validate it on a
synthetic plate-plus-boss part BEFORE its numbers gate a layout —
identity must read `contact` = the plate face and `down` = the boss
footprint, `Rot(180,0,0)` must swap them, and a raised cylinder adds
its own area to `down`. The classic slip is reversing the height
comparison (bed-z minus face-z goes negative for every raised -Z
face), which classifies ALL -Z faces as contact and reports
`down: 0.0` for any arrangement — a perfect-looking gate that
verifies nothing. Correct numbers reproduce a previously gated run
to the decimal; disagreement means the probe, not the part.
Solid flat-faced boxes print as modeled; walls/sheets lay flat
in the wall-thickness direction; standing hollow parts (a closed
channel) are the exception that needs a brim, not a relayout.

## Show BEFORE start

The bed arrangement image goes to the chat and the print starts only on
the user's explicit command (the standing review gate). A print launched
from an unverified orientation was canceled mid-heat; the user had
spotted the wrong top orientation from the arrangement picture itself —
his call was correct and the slice would have failed/detached.

Pre-start ready protocol (session-tested sequence): (1) layout with
contact/overhang numbers, (2) top-down + ISO + Right views, (3) a LIVE
camera frame plus readbacks proving the printer is actually ready (bed
clear of the previous print, `print_stats.state`, nozzle/bed cold, the
target ACE gate's material AND its match to the slice preset, per
slicing.md gate-to-preset rule) — then WAIT for the explicit `go`.
"Ready" is evidence pulled from the printer and the webcam in the same
reply, never a memory of the last print's state. The camera frame goes
to the chat as-is (SKILL.md picture rule) — no vision pass first.

## What the user expects IN the picture

- Top-down footprint sheet (one panel per plate, panel set == asserted
  set), plus ISO and Right hidden-line views of the populated plates.
  ISO before print is mandatory. Right view answers the flat-ness
  question at a glance (thin walls show as lines, plates as blocks).
- Panel renders must equal the asserted layout exactly (glue bug:
  rendering `bed_a + separate_parts` while asserting them separately
  showed an overlap that existed on no real bed - the user caught it).
- Camera frame and bed-arrangement renders are fetched and SHOWN as-is,
  never mailed through vision analysis first (no `vision_analyze` passes
  on them): the user looks at the picture himself, captions only. An
  agent-written description of the frame is not a substitute for his eyes
  and reads as noise.
- Send the images with captions only; wait for `start`. If anything in
  the pipeline moves the print forward without the user having seen the
  current picture (uploads, chained gcode starts), that is a gate
  violation — the user calls it "hanging".

Two hard corollaries:

- RE-SEND the arrangement after EVERY layout change — the start gate
  compares the picture against the CURRENT layout, not against the last
  image the user happened to see. The jump-from-old-image start reads
  as printing without approval.
- Slice → show/wait for `go` → run → watch, each a separate STEP with a
  reply between steps. The raker session itself may chain upload + start +
  readback (it answers in seconds and runs only AFTER the picture gate);
  the forbidden shapes are: a long foreground HTTP retry loop that turns
  "hanging", and any print motion before the user has seen the current
  picture. The long poll is always the background watchdog.

## Budget before packing

- A SINGLE-PART (or sparse subset) bed CENTERS the part in the bed
  rectangle (user standing rule, not a corner slot left over from a
  multi-part layout). Multi-part subsets keep their gated positions.
- Compute the area budget BEFORE writing either packer or placements: sum
  the print-oriented footprints and compare against the usable bed. A
  250 mm bed with an 8 mm margin is 234x234 (~54,800 mm2 usable); a set
  of large panels plus small parts can exceed it by area alone — then the
  answer is a two-bed schedule (heavy parts bed, thin-walls bed), not a
  tighter packer.
- Read the bed size from the slicer's machine profile JSON
  (`printable_area`, `printable_height` in the slicer-cli machine
  profiles), not from memory. Filenames may contain spaces — use
  pathlib, never a shell word-split loop.

## Print orientation (decide per part, not per comfort)

- Thin sheets and long thin strips (wall thickness <= 1 mm, legs <= 3 mm)
  print FLAT: on edge they present a contact line of a fraction of a
  square mm and tear off the bed. Lay them down: the flat body prints as
  a few layers with zero supports. The flat thickness IS the wall
  thickness, so the translucency/optimum is preserved.
- Hollow tubes and prism channels stand as modeled when their cross
  section is closed per layer; laying down a closed horizontal shell
  needs supports under the whole bore. CHECK whether the brim is
  MODELLED into the part before adding a slicer brim flag: a tube with a
  modelled brim needs NO `--brim` from the engine and shares a bed in
  one job. (Burned real case: a separate tube job was invented for a
  brim that already existed in the geometry - the user corrected it.)
- Large boxes with a designed flat face print that face down, as built.
- ENGRAVED plates print ENGRAVING FACE UP: the word pockets become
  top-side recesses cut into solid material (zero bridging), while face-
  down turns every pocket floor into a bridge and trips the 5 % gate (a
  0.8 mm plate with three engraved words measured ~455 mm2 of down-facing
  floors). The probe decides — do not trust a "prints face down" comment
  inherited from the sketch stage.
- When unsure, keep the exported orientation from the repo's assembly
  script and say so in the layout report.

## Pack, then PROVE the layout

- A greedy shelf packer (rows, try both 90-degree footprints) breaks on
  tall-narrow items in a wide row: they push inserts to new rows and a
  later flat item no longer fits the leftover strip. When the result is
  an assert, place the stragglers manually into the leftover column and
  keep the code's non-overlap check as the judge.
- Prove a candidate layout in code before rendering: every footprint
  within the margin box, pairwise XY rectangle non-overlap, and the
  assembled compound's solids() count equal to the EXPECTED count —
  summed per item, not equal to the item count: an assembly printed as
  one placed unit (e.g. frame + door + latch) contributes 3 solids for
  1 layout item, and an `== item count` assert throws away a real
  fused-parts defect instead of catching one.
- Assert the placement's honesty: AFTER dropping to the bed, re-measure
  each part's down-facing area and gate it at <=5% of its contact area
  (a small bridge face like a door frame's hinge lip passes; a wrong
  orientation — thousands of mm2 of overhang — trips the assert instead
  of shipping into the STL).
- The assert set and the rendered set must be the same object. Deriving
  one picture from a decorative union of beds (solo-bed parts drawn into
  another bed's panel) bypasses the non-overlap assert and publishes an
  overlap that no real bed has — the user reads that as a layout error.
  Render each bed from its own checked layout list, and assert over the
  exact lists the renderer consumes.
- Count DUPLICATES: count how many copies of each part the build needs
  (the assembly or README is the source — a set of 4 identical legs packs
  4 footprints, not 1).

## Deliverables of an arrangement request

1. Bed diagram image: bed rectangle + margin box, one colored labeled
   rectangle per footprint, true mm scale, one panel per bed.
2. Per-bed combined STL (one compound, positioned parts, origin at bed
   min corner) so the slice step can consume the arrangement directly.
3. Layout JSON (part name + x/y + orientation per item) — the
   slicer/next session re-derives positions from it instead of
   measuring the picture.
4. The placement script kept next to the parts: layout as a plain
   array, checks and renders in the same run — re-running it after any
   model edit regenerates beds, STLs, JSON and the picture.

Sub-reprint or subset arrangements go through that SAME project layout
script with an edited item list. Re-implementing placement in a scratch
heredoc is a hand-rolled pipeline: it silently drops the orientation
probe, the overhang assert and the layout JSON while still producing a
plausible picture — the gates then exist only on paper, and the wrong
orientation ships committed into the arrangement STL.
Implement the subset as a SELECT MODE of the script
(`script.py <part>...`), not as an edit of the shipped full arrangement:
placements come from a small gated SUBSET_BED table INSIDE the script (a
new subset first runs through the same gate, then its positions ARE the
table), the select run re-probes the orientation of every chosen name
over the SAME candidate table and writes an orient JSON beside the
layout JSON, and outputs get a name suffix (`plate_<tag>.stl`) - never
reuse a previous gcode filename, it collides with the printer's locked
copy and the old slice starts instead (see slicing.md upload lock).
Every regime prints its area budget (footprint sum vs usable) before
yielding artifacts - a subset that cannot fit is learned there, not at
slice time.

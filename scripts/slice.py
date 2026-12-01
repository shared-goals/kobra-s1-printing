#!/usr/bin/env python3
"""Slice an STL for the Kobra S1 (Rinkhals + ACE) with the local Orca engine.

Engine: ~/.local/share/slicer-cli (Helio-Additive/slicer-cli, OrcaSlicer 2.5.2
engine, linux-arm64) with the vendor preset chain
"Anycubic Kobra S1 0.4 nozzle" + "Anycubic PETG @Anycubic Kobra S1 0.4 nozzle".

The finished gcode carries the ACE gate select: the vendor machine start heats
with the GoKlipper-native G9111; a `T<n>` is injected right after it so the ACE
loads the spool (recipe from owahltinez/kobra). Whole-agent pipeline:
build123d STL -> slice.py -> gcode -> Moonraker upload -> print.
"""
import argparse
import os
import re
import subprocess
import sys

DEFAULTS = {
    "engine": os.path.expanduser("~/.local/share/slicer-cli/bin/slicer_cli-orcaslicer"),
    "printer": "Anycubic Kobra S1 0.4 nozzle",
    "filament": "Anycubic PETG @Anycubic Kobra S1 0.4 nozzle",
    "bed": "High Temp Plate",
    "perimeters": 3,
    "infill": "15%",
    "tool": 3,  # ACE gate 4 (0-indexed)
    "layer": 0.2,
    "brim": "no_brim",
    "skirt": 0,
}


def inject_gate(gcode_path: str, tool: int) -> None:
    lines = open(gcode_path).readlines()
    out, injected = [], False
    for line in lines:
        out.append(line)
        if not injected and line.strip().startswith("G9111"):
            out.append(f"T{tool} ; ACE gate load (slice.py)\n")
            injected = True
    if not injected:
        sys.exit(f"ERROR: no G9111 in {gcode_path}; gate injection failed")
    open(gcode_path, "w").writelines(out)


def summarize(gcode_path: str) -> None:
    xs, ys, zs = set(), set(), set()
    for line in open(gcode_path):
        if not line.startswith(("G1 ", "G0 ")):
            continue
        for axis, store in (("X", xs), ("Y", ys), ("Z", zs)):
            m = re.search(rf"\b{axis}(-?\d+\.?\d*)", line)
            if m:
                store.add(float(m.group(1)))
    flt = "n/a"
    for line in open(gcode_path):
        m = re.match(r"; first_layer_temperature = (\S+)", line)
        if m:
            flt = m.group(1)
    zs = sorted(z for z in zs if 0 <= z <= 250)
    print(f"gcode summary: X {min(xs):.1f}..{max(xs):.1f}, "
          f"Y {min(ys):.1f}..{max(ys):.1f}, Z {max(zs):.2f}, "
          f"first_layer_temp {flt}, layers ~{len([z for z in zs if abs(z/0.2 - round(z/0.2)) < 0.01])}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stl")
    p.add_argument("-o", "--output")
    p.add_argument("--tool", type=int, default=DEFAULTS["tool"], help="ACE gate, 0-indexed")
    p.add_argument("--perimeters", type=int, default=DEFAULTS["perimeters"])
    p.add_argument("--infill", default=DEFAULTS["infill"])
    p.add_argument("--layer", type=float, default=DEFAULTS["layer"])
    p.add_argument("--brim", default=DEFAULTS["brim"],
                   choices=["no_brim", "outer_only", "inner_only", "outer_and_inner",
                            "auto_brim", "brim_ears", "painted"],
                   help="brim type override (default: none)")
    p.add_argument("--brim-width", type=float, default=5.0)
    p.add_argument("--no-gate", action="store_true", help="skip the ACE T<n> injection")
    args = p.parse_args()

    out = args.output or re.sub(r"\.stl$", "", args.stl) + ".gcode"
    cmd = [
        DEFAULTS["engine"], args.stl,
        "--printer-preset", DEFAULTS["printer"],
        "--filament-preset", DEFAULTS["filament"],
        "--curr-bed-type", DEFAULTS["bed"],
        "--perimeters", str(args.perimeters),
        "--sparse-infill-density", args.infill,
        "--layer-height", str(args.layer),
        "--brim-type", args.brim,
        "--brim-width", str(args.brim_width),
        "--skirt-loops", str(DEFAULTS["skirt"]),
        "-o", out,
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if r.returncode != 0 or not os.path.exists(out):
        sys.exit(f"slicer failed (rc {r.returncode}):\n{r.stdout[-800:]}\n{r.stderr[-800:]}")
    if not args.no_gate:
        inject_gate(out, args.tool)
    summarize(out)
    print(f"gcode: {out} ({os.path.getsize(out)//1024} KB, gate T{args.tool}"
          f"{' not injected' if args.no_gate else ' injected'})")


if __name__ == "__main__":
    main()

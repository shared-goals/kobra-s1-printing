# kobra-s1-printing

**Hermes Agent skill: the print pipeline for an Anycubic Kobra S1
running Rinkhals** — from STL to watched print without a GUI.

## How a session goes

1. **Read the printer, never assume readiness** — state, gates and
   filament via mcp-raker / Moonraker, plus a camera frame that is
   *shown* to you, not interpreted by the agent.
2. **Compute the bed layout** — orientation probe (bed contact vs
   down-facing area per candidate rotation, both signs of every 90°)
   and packing, as numbers with asserts, not eyeballing. The layout
   carries the full proof set (bounds / overlap / solids / overhang)
   before anything reaches the printer.
3. **Show and stop** — layout render, hidden-line views, slicer
   summary, live camera frame, then an explicit human `go`. The frame
   is read by the author, not the agent: a probe cannot see a plate
   left off the hot table; your eyes can.
4. **Upload, verify, start** — raw-text upload through mcp-raker,
   byte-verified, then a confirmed `state=printing`. A start without a
   verified upload boots whatever old file lies under the same name.
5. **Watch it** — a 60-second background poll that never goes silent
   and exits only on a terminal state.

## Install

Any agent that reads `SKILL.md` files can use this skill. For Hermes
Agent:

```bash
git clone https://github.com/shared-goals/kobra-s1-printing \
  ~/.hermes/skills/3d/kobra-s1-printing
```

## Details

- [SKILL.md](SKILL.md) — the skill itself: pipeline, rules, tooling
  ownership, diagnosis recipes.
- [docs/worked-example.md](docs/worked-example.md) — a real pass of the
  flow, the [Cassis](https://github.com/bongiozzo/Cassis) plates:
  printer check, gated layout, the show-and-stop gate, the watchdog log.
- Dependencies: [mcp-raker](https://github.com/lexfrei/mcp-raker)
  (Moonraker MCP server), [slicer-cli](https://github.com/Helio-Additive/slicer-cli)
  (OrcaSlicer engine as a CLI), Rinkhals on the Kobra S1 with LAN mode.
- MIT — see [LICENSE](LICENSE).

---
title: "Gen 2 hacks are read from the ROM; Crystal Clear's map ids and Pokédex differ"
author: Wout
date: 2026-11-29
branch: gen2-content-detection
id: l-9b0ff634
scope: repo
status: active
src: agent
touches:
  - README.md
  - src/pokeagent/games/gen2_tables.py
  - src/pokeagent/games/pokemon_gen2.py
  - tests/test_gen2.py
  - docs/architecture.md
---

## Decided
Gen 2 counts come from the ROM (`gen2_tables.table_counts`): base-data numbered run for species, 0x50-terminated string runs for moves and items (the unused item IDs repeat one placeholder and are dropped), the type pointer table's end for types. Vanilla sizes are minimums only.
A ROM that is not a known dump reports the Pokédex unknown when owned flags are not a subset of seen (Gen 2 sets both together), and names a map by its header's ROM address once one group:number id shows on two maps (Crystal Clear reads 1:1 on every map).
Crystal Clear's intro by controller: mash A to the "Edit:" character screen, RIGHT x4 to the DONE tab, A, A (SAVE), mash A to the bedroom.
Overrides the earlier Gen 2 learning's runtime switch: on a ROM that is not a known dump, map_id is always the map header's ROM address (bank << 16 | pointer), from the first state. Known dumps keep group << 8 | number. No session history decides ids, so they stay stable across resume, restart and a fresh Game.

## Tried and ruled out
Searching WRAM for Crystal Clear's real group/number: no pair tracks the map; 0xDCB2/3 (0x18,0x04) are the last spawn point.
Switching to the header address once one group:number id was seen on two maps: instance state, so a resume fell back to 1:1 and mixed two id schemes.

## Watch out
Crystal Clear's Pokédex owned flags (0xDE99) read all set at the start; seen (0xDEB9) is right.
In the code: `_map_id` and `dex_known` in src/pokeagent/games/pokemon_gen2.py.
A hack that keeps real group:number (Crystal 1.0) now also gets header ids, so the default Hall of Fame check (0x1008) does not match it.

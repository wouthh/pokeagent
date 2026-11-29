---
title: "Gen 1 hacks are recognised by table structure, not exact names or counts"
author: Wout
date: 2026-11-29
branch: content-based-tables
id: l-fb0920e8
scope: repo
status: active
src: agent
touches:
  - README.md
  - docs/architecture.md
  - src/pokeagent/games/gen1_tables.py
  - src/pokeagent/games/pokemon_gen1.py
  - tests/test_gen1_versions.py
---

## Decided
Gen 1 name tables are found by folding letter case (Brown writes "Master Ball"), read to where their text ends (`table_counts`) and the type names via their pointer table, not contiguous strings. Vanilla sizes are only minimums. The layout probe's tileset bank bound is the ROM's bank count (a 2 MB hack uses banks above 63).
On a Gen 1 ROM that is not a known dump, the map name is the Town Map location the ROM gives the map ID (`map_locations`: 3-byte outdoor entries then 4-byte indoor entries ending 0xFF, names may be blank or unused), plus the map id; the Pokédex is reported unknown (`dex_known` False).

## Tried and ruled out
The hack's shipped symbol file: its ItemNames address was not this ROM's. Brown has two item lists; the engine reads the one a pointer in bank 0 names (bank 1), the other (bank 0x40) is a stale copy. Gen 2 counts: the item run does not end at 249 and Crystal Clear's move names use glyphs outside the name set, so Gen 2 stays "at least vanilla".
Verifying the Pokédex flags as owned being a subset of seen: Red shows a starter's owned flags before they are seen. Brown keeps seen at D300-D31C and owned at D490.

## Watch out
Brown keeps Pokédex seen flags at D300-D31C and owned flags at D490 (not Red's D2F7/D30A), so the Gen 1 adapter's dex_owned/dex_seen are wrong on Brown. Brown's map ids are not Red's either (its first town is named Viridian City from Red's constants).
Town names are 15+ characters, start with the PKMN macro (0x4A) or are blank in hacks; the name check must allow all three.

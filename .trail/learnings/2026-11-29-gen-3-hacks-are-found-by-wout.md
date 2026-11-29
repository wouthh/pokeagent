---
title: "Gen 3 hacks are found by structure, not addresses"
author: Wout
date: 2026-11-29
branch: gen3-content-detection
id: l-a8a23166
scope: repo
status: active
src: agent
touches:
  - README.md
  - docs/architecture.md
  - src/pokeagent/games/gen3_layout.py
  - src/pokeagent/games/pokemon_gen3.py
  - tests/test_gen3.py
  - tests/test_generic.py
---

## Decided
Gen 3 tables are found by anchors with any stride and letter case; the longest run wins over a vanilla copy. Hack RAM layouts are found by shape in gen3_layout.py (header, backup layout, save blocks, main, objects, party, money key); bag is gBagPockets in EWRAM.
## Tried and ruled out
Code-signature prefixes for ROM function addresses: not unique. Using the party's zero-slot as the end of the party: ROWE has data in later slots, use the count byte. decode_mon accepts an all-zero slot (checksum 0 == 0), so check species.
## Watch out
ROWE: block 1 pointer 0x03004b7c, block 2 0x03004b80; money key at SB2+0x44. Radical Red move names exist as 17- and 13-byte tables (916 entries each); the 17-byte one is used.

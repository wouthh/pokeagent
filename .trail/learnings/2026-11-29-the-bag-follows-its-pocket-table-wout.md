---
title: "The bag follows its pocket table, not cached array addresses"
author: Wout
date: 2026-11-29
branch: gen3-content-detection
cost: { minutes: 1, tokens: 1448 }
id: l-2eb8fc2e
scope: repo
status: active
src: agent
touches:
  - src/pokeagent/games/pokemon_gen3.py
  - tests/test_gen3.py
---

## Decided
The bag is read through the address of gBagPockets (found once), with its five records reread on every state read, because the slot arrays move with the save blocks and cached array addresses then report stale items.

## Watch out
A discovered layout has no family pocket offsets (POCKETS is None); the bag is then unavailable (None), otherwise iterating None raises TypeError and fails the whole state read.

In the code: Gen3._bag, find_pockets in pokemon_gen3.py.

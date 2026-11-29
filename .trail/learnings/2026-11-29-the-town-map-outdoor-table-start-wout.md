---
title: "The Town Map outdoor table start must be the address the bank's code loads"
author: Wout
date: 2026-11-29
branch: content-based-tables
cost: { minutes: 3, tokens: 54052 }
id: l-1187b875
scope: repo
status: active
src: agent
---

## Decided
The outdoor location table's start is accepted only when the same bank holds `ld hl, <start>` (21 lo hi). Finding the indoor terminator fixes the table's end, not its start, and an entry-shaped run just before the table would shift every outdoor map ID.

## Watch out
The scan must stay inside the ROM: a long run of pointer-shaped bytes near EOF read past the end.
In the code: gen1_tables.map_locations.

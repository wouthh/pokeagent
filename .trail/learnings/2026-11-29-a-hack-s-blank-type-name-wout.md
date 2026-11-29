---
title: "A hack's blank type name still counts as a type slot"
author: Wout
date: 2026-11-29
branch: content-based-tables
cost: { minutes: 1, tokens: 811 }
id: l-7e81758a
scope: repo
status: active
src: agent
touches:
  - src/pokeagent/games/gen1_tables.py
---

## Decided
Type-name pointers may lead to an empty string (a hack blanks unused IDs); trailing blanks are trimmed, so later named types are kept.
## Watch out
Counting with names(..., 1) stops at the first blank and drops every later type.
In the code: `_type_pointers` in src/pokeagent/games/gen1_tables.py.

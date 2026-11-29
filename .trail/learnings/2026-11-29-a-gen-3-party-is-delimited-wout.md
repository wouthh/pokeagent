---
title: "A Gen 3 party is delimited by its count byte, stale slots after it are allowed"
author: Wout
date: 2026-11-29
branch: gen3-content-detection
cost: { minutes: 1, tokens: 768 }
id: l-28866045
scope: repo
status: active
src: agent
---

## Decided
find_party accepts any decodable Pokémon beyond the counted members; the count byte alone delimits the party, because ROWE leaves stale data in later slots.
## Tried and ruled out
Requiring the first slot after the count to be empty: it made a valid party undiscoverable, so state() hid it.

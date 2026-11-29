---
title: "Gen 2 completion uses a hall_of_fame observation, not the map id"
author: Wout
date: 2026-11-29
branch: gen2-content-detection
cost: { minutes: 5, tokens: 61932 }
id: l-40663166
scope: repo
status: active
src: agent
---

## Decided
Gen 2 default check tests a `hall_of_fame` observation (real group and number), not `map_id`, which is a ROM address on hacks.

## Watch out
In the code: pokemon_gen2.py OBSERVATIONS and state()["hall_of_fame"]; any new completion check must not rely on map_id for hacks.

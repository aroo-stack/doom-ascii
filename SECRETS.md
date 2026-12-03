# SECRETS & EASTER EGGS GUIDE

Complete walkthrough of all hidden content in DOOM ASCII.

---

## SECRET WALLS (Push Walls)
Press **F** on suspicious wall sections to reveal hidden areas. Marked `S` in maps.

### E1M1: Phobos Relay - Entry
- **Location**: Row 35 (0-indexed), Column 3 — far left corridor past the red door area
- **Contains**: Health pack, armor shard, ammo
- **How to find**: After red keycard, backtrack to left hallway; wall section looks slightly different

---

## SECRET SECTORS (Hidden Areas)
Walk into unmarked floor sectors to trigger "SECRET FOUND". Marked `TILE_SECRET_SECTOR` in code.

### E1M1
- **Sector 1**: Behind the blue keycard room (requires blue keycard)
- **Sector 2**: Northwest corner past the pillar maze

### E1M2
- **Sector 1**: Behind the reactor core (after blue door)
- **Sector 2**: Southeast alcove past the demon ambush

### E1M3
- **Sector 1**: Left of boss arena entrance
- **Sector 2**: Right of boss arena, behind tech pillars

### E2M1–E3M3
Each level has 2 secret sectors in similar side-room patterns.

---

## SECRET EXITS (Secret Levels)
Marked `X` in maps. Press **F** on the exit switch in the secret location to warp to a secret level.

### E1M3 → E1M9: Christmas Workshop
- **Location**: Row 24, Column 10 (center-bottom of boss arena)
- **Trigger**: After defeating boss, explore arena floor — one exit switch is slightly offset
- **Reward**: Christmas Tree easter egg, 4 Gift Boxes (ammo/health), mini-boss fight
- **Returns to**: E1M2 (skips nothing, pure bonus)

### E2M3 → E2M9: Deimos Anomaly Secret
- **Location**: Row 24, Column 10 (mirrored from E1M3)
- **Contains**: High-tier loot, cyberdemon variant mini-boss, secret exit back to main path

### E3M3 → E3M9: Hell's Maw Secret
- **Location**: Row 24, Column 10 (final level, same pattern)
- **Contains**: Spider Mastermind variant, max ammo/health caches, true ending flavor

---

## CHRISTMAS TREE EASTER EGG (E1M9 Only)
- **Location**: E1M9 (Christmas Workshop), Row 8, Column 8 — center of map
- **Sprite**: Large animated Christmas tree (`T` in map)
- **Interaction**: Solid object — cannot walk through
- **Gift Boxes** (`G`): 4 boxes around tree (2×2), non-solid, contain:
  - 2× Health packs (25 HP each)
  - 1× Armor shard (25 armor)
  - 1× Ammo box (bullets + shells)
- **Mini-boss**: Imp variant at Row 7, Column 8 (guards tree)
- **Lore**: Terminal at tree base reads: "UAC Holiday Directive 2149: Morale is mandatory."

---

## LORE TERMINALS (8 Total)
Press **F** on `L` tiles to read. All 8 unlock best epilogue.

| Log | Level | Location | Hint |
|-----|-------|----------|------|
| 01 | E1M1 | (5,2) | Security Chief Vance — Red keycard location |
| 02 | E1M1 | (9,8) | Dr. Sarn — Gateway nature |
| 03 | E1M1 | (13,12) | Cpl. Reyes — Blue door welded shut |
| 04 | E1M1 | (5,20) | [Signal lost] — Warning about faces |
| 05 | E1M2 | (12,6) | Engineer Okafor — Reactor inversion |
| 06 | E1M2 | (16,12) | Dr. Sarn — "It is invited" |
| 07 | E1M3 | (7,16) | Cmdr. Ibarra — Sub-Station scuttle order |
| 08 | E1M3 | (16,22) | [Unknown] — "Welcome home, marine" |

**Epilogue tiers**: 8/6/4/2/0 logs read → different ending text.

---

## KEYCARDS & BLAST DOORS
- **Red Keycard** (`R`): E1M1, Row 2, Col 10 — north wing, behind grunt
- **Red Blast Door** (`6`): E1M1, Row 7 — blocks exit switch
- **Blue Keycard** (`B`): E1M1, Row 2, Col 18 — east side, optional supply room
- **Blue Blast Door** (`7`): E1M1, Row 13 — guards armor/health cache

---

## QUICK REFERENCE: SECRET COUNTS PER LEVEL

| Level | Push Walls | Secret Sectors | Secret Exit | Total |
|-------|------------|----------------|-------------|-------|
| E1M1 | 1 | 2 | 0 | 3 |
| E1M2 | 0 | 2 | 0 | 2 |
| E1M3 | 0 | 2 | 1 (→E1M9) | 3 |
| E1M9 | 0 | 0 | 0 | 0* |
| E2M1 | 0 | 2 | 0 | 2 |
| E2M2 | 0 | 2 | 0 | 2 |
| E2M3 | 0 | 2 | 1 (→E2M9) | 3 |
| E2M9 | 0 | 0 | 0 | 0* |
| E3M1 | 0 | 2 | 0 | 2 |
| E3M2 | 0 | 2 | 0 | 2 |
| E3M3 | 0 | 2 | 1 (→E3M9) | 3 |
| E3M9 | 0 | 0 | 0 | 0* |

*Secret levels have no counted secrets (bonus content only).

**Campaign total**: 25 secrets across 9 main levels.

---

## TIPS FOR 100% SECRETS
1. **Check automap (Tab)** — secret sectors show as `?` until discovered
2. **Hum for push walls** — walk along every wall pressing `F`
3. **Revisit after keys** — blue/red doors often gate secret sectors
4. **Boss arenas** — always check left/right/behind boss spawn
5. **Secret exits** — always on Row 24, Col 10 in boss levels (E1M3/E2M3/E3M3)

---

## CHRISTMAS WORKSHOP WALKTHROUGH
1. Play E1M3 normally, defeat Gateway Avatar boss
2. Don't hit main exit switch — search arena floor for offset switch (`X`)
3. Press `F` → warps to E1M9
4. Clear mini-boss (Imp variant at tree)
5. Collect 4 Gift Boxes around tree
6. Read terminal at tree base
7. Hit exit switch → returns to E1M2 (continue campaign)

---

## DEV NOTES
- Secret detection: `game.py:309-317` (sector), `game.py:461-468` (push wall), `game.py:505-513` (secret exit)
- Christmas tree: `entities.py:ChristmasTree` (solid=True), `GiftBox` (solid=False)
- Sprites: `sprites.py:make_christmas_tree()`, `make_gift_box()`
- Map chars: `S`=push wall, `X`=secret exit, `T`=tree, `G`=gift box
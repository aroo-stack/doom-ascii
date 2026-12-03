# DOOM ASCII

DOOM-inspired ASCII roguelike FPS in pure Python. Raycasted 3D, 4 classes (Marine/Scout/Heavy/Tech), 3 episodes, difficulty scaling, secrets, save/load. Zero deps.

## Run

```bash
python3 main.py --cols 80 --rows 30
```

## Controls

| Key | Action |
|-----|--------|
| `W/A/S/D` | Move / Strafe |
| `←/→` or `Q/E` | Turn |
| `F` | Interact / Open doors / Push walls |
| `M` | Minimap |
| `Tab` | Automap |
| `1/2/3` | Switch weapon |
| `F5` | Quick save |
| `F9` | Quick load |
| `R` | Restart level |
| `ESC` / `Ctrl+C` | Quit |
| Mouse | Look (SGR 1003/1006) |

## Character Classes

| Class | Health | Speed | Start Weapon | Start Ammo |
|-------|--------|-------|--------------|------------|
| Marine | 100 | 1.0× | Pistol | 50 bullets |
| Scout | 75 | 1.3× | Pistol | 50 bullets |
| Heavy | 150 | 0.75× | Shotgun | 12 shells |
| Tech | 100 | 1.0× | Chaingun | 100 bullets |

## Difficulty

- **ITYTD** — I'm Too Young To Die (easy)
- **HMP** — Hurt Me Plenty (normal)
- **UV** — Ultra-Violence (hard)

Scales enemy HP, damage, speed, and ammo pickups.

## Features

- Real-time raycasted 3D renderer (half-block `▀` framebuffer)
- 9 main levels + 3 secret levels across 3 episodes
- Enemies: Imp (fireballs), Demon (charge), Boss (3-phase)
- Weapons: Pistol, Shotgun (7 pellets), Chaingun
- Secrets: push walls, hidden sectors, secret exits
- Save/Load (F5/F9), config persistence
- End-game stats screen
- 60 FPS capped, ~1.9ms/frame at 100×40

## Requirements

- Python 3.14+
- Terminal with truecolor (24-bit) and UTF-8 support
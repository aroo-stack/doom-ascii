"""Global configuration for the ASCII raycasting FPS."""

import math

# Default terminal size (columns x rows). The renderer uses half-blocks, so
# the internal framebuffer is COLS x (ROWS * 2) pixels.
COLS = 100
ROWS = 40
MIN_COLS = 60
MIN_ROWS = 24

# 60 degree field of view.
FOV = math.pi / 3.0
PLANE_LEN = math.tan(FOV / 2.0)

MOVE_SPEED = 3.4
STRAFE_SPEED = 3.0
# Radians per second for a full turn. Must be non-zero.
ROT_SPEED = 2.6
TURN_SPEED = ROT_SPEED  # backwards-compatible alias

# Radians of rotation per pixel of horizontal mouse motion.
MOUSE_SENS = 0.075

# Simulated mouse-lock: when the cursor sits inside the outer EDGE_FRAC of
# the terminal, keep rotating at EDGE_TURN_SPEED rad/s.
EDGE_FRAC = 0.12
EDGE_TURN_SPEED = 2.4

# Mouse deltas larger than this are treated as the cursor leaving/re-entering
# the window and are ignored.
MOUSE_JUMP = 25

# Doors slide open automatically within this many tiles.
DOOR_AUTO_OPEN = 1.3

# Automap fog-of-war: cells within this radius (tiles) with line of sight are
# revealed as the player explores.
REVEAL_RADIUS = 7
REVEAL_INTERVAL = 0.20

# Immediate rotation applied on each turn-key press, so a quick tap always
# turns even if no auto-repeat arrives before the key is released.
KEY_TURN_IMPULSE = 0.12
PLAYER_RADIUS = 0.22

# Distance at which geometry is fully fogged out.
MAX_DIST = 24.0
SHADE_LEVELS = 16

# How long (seconds) a key stays "held" after the last key-repeat event.
# Terminals do not report key releases, so we rely on auto-repeat.
KEY_HOLD = 0.20

# Difficulty tiers: 0=ITYTD, 1=HMP, 2=UV
DIFFICULTY_NAMES = ["I'M TOO YOUNG TO DIE", "HURT ME PLENTY", "ULTRA-VIOLENCE"]
DIFFICULTY_ENEMY_HP_MULT = [0.5, 1.0, 1.5]
DIFFICULTY_ENEMY_DMG_MULT = [0.5, 1.0, 1.25]
DIFFICULTY_ENEMY_SPEED_MULT = [0.75, 1.0, 1.2]
DIFFICULTY_AMMO_MULT = [2.0, 1.0, 0.75]

# Packed 0xRRGGBB palette used by the HUD / overlays.
COL_BG = 0x0a0a12
COL_DIM = 0x30303c
COL_TEXT = 0xd8d8e0
COL_HP = 0xff5a5a
COL_ARMOR = 0x6aa8ff
COL_AMMO = 0xffd24a
COL_KILLS = 0x6aff8a
COL_DOOR = 0xffd24a
COL_EXIT = 0x40ff60

# Character class definitions
CHARACTER_CLASSES = {
    'marine': {
        'name': 'MARINE',
        'description': 'Balanced combatant. Standard issue gear.',
        'health': 100,
        'armor': 50,
        'move_speed_mult': 1.0,
        'strafe_speed_mult': 1.0,
        'start_weapon': 'pistol',
        'start_ammo': {'bullets': 50, 'shells': 0},
        'face_hp_thresholds': [(70, '^_^', 0x6aff8a), (40, '-_-', 0xffd24a), (15, 'o_o', 0xff8a20), (0, '._.', 0xff4040)],
        'automap_char': '@',
        'automap_color': 0xffffff,
        'color': 0x40e0d0,
    },
    'scout': {
        'name': 'SCOUT',
        'description': 'Light reconnaissance. Fast, fragile, extra ammo.',
        'health': 75,
        'armor': 25,
        'move_speed_mult': 1.3,
        'strafe_speed_mult': 1.3,
        'start_weapon': 'pistol',
        'start_ammo': {'bullets': 80, 'shells': 0},
        'face_hp_thresholds': [(55, ':)', 0x6aff8a), (30, ':|', 0xffd24a), (12, ':/', 0xff8a20), (0, 'x_x', 0xff4040)],
        'automap_char': '>',
        'automap_color': 0x6aff8a,
        'color': 0x6aff8a,
    },
    'heavy': {
        'name': 'HEAVY',
        'description': 'Armored assault. Slow, durable, starts with shotgun.',
        'health': 150,
        'armor': 100,
        'move_speed_mult': 0.75,
        'strafe_speed_mult': 0.75,
        'start_weapon': 'shotgun',
        'start_ammo': {'bullets': 20, 'shells': 16},
        'face_hp_thresholds': [(100, 'O_O', 0x6aff8a), (60, 'o_o', 0xffd24a), (25, '-_-', 0xff8a20), (0, '._.', 0xff4040)],
        'automap_char': '#',
        'automap_color': 0xffd24a,
        'color': 0xffd24a,
    },
    'tech': {
        'name': 'TECH',
        'description': 'Engineering specialist. Utility focused, chaingun start.',
        'health': 100,
        'armor': 50,
        'move_speed_mult': 1.0,
        'strafe_speed_mult': 1.0,
        'start_weapon': 'chaingun',
        'start_ammo': {'bullets': 100, 'shells': 0},
        'face_hp_thresholds': [(70, 'O_O', 0x40e0d0), (40, 'o_O', 0xffd24a), (15, '-_-', 0xff8a20), (0, '._.', 0xff4040)],
        'automap_char': 'T',
        'automap_color': 0x40e0d0,
        'color': 0x40e0d0,
    },
}
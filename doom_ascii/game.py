"""Game state, player, combat and the main loop."""

import json
import math
import random
import shutil
import sys
import time

from . import config as C
from .config_manager import config_manager
from .entities import Barrel, Boss, ChristmasTree, DamageNumber, Enemy, Fireball, GiftBox, ImpFireball, Item, Prop
from .input import Input
from .map_data import (LEVELS, LOGS, TILE_DOOR, TILE_DOOR_BLUE, TILE_DOOR_RED,
                        TILE_EMPTY, TILE_EXIT, TILE_TERMINAL, TILE_STAIRS_DOWN, TILE_STAIRS_UP,
                        TILE_SECRET, TILE_SECRET_SECTOR, TILE_SECRET_EXIT, parse_map)
from .renderer import Renderer
from .config import CHARACTER_CLASSES


class Player:
    def __init__(self, x, y, character_id='marine', difficulty=1):
        self.x = x
        self.y = y
        self.angle = 0.0
        # Camera basis: dir is the view direction, plane is the camera plane
        # (perpendicular, scaled by tan(FOV/2)). Turning rotates both.
        self.dir_x = 1.0
        self.dir_y = 0.0
        self.plane_x = 0.0
        self.plane_y = C.PLANE_LEN
        
        # Character class setup
        self.character_id = character_id
        self.char_class = CHARACTER_CLASSES.get(character_id, CHARACTER_CLASSES['marine'])
        
        self.health = self.char_class['health']
        self.max_health = self.char_class['health']
        self.armor = self.char_class['armor']
        self.max_armor = self.char_class['armor']
        
        # Apply difficulty to starting ammo
        ammo_mult = C.DIFFICULTY_AMMO_MULT[difficulty] if difficulty < len(C.DIFFICULTY_AMMO_MULT) else 1.0
        self.ammo = {k: int(v * ammo_mult) for k, v in self.char_class['start_ammo'].items()}
        
        self.kills = 0
        self.keys = set()
        self.weapon = self.char_class['start_weapon']
        self.owned_weapons = {self.char_class['start_weapon']}
        self.move_speed_mult = self.char_class['move_speed_mult']
        self.strafe_speed_mult = self.char_class['strafe_speed_mult']

    def set_angle(self, angle):
        self.angle = angle
        self.dir_x = math.cos(angle)
        self.dir_y = math.sin(angle)
        self.plane_x = -self.dir_y * C.PLANE_LEN
        self.plane_y = self.dir_x * C.PLANE_LEN

    def rotate(self, rot):
        """Rotate the camera with the 2D rotation matrix (both basis vectors)."""
        cs = math.cos(rot)
        sn = math.sin(rot)
        dx, dy = self.dir_x, self.dir_y
        self.dir_x = dx * cs - dy * sn
        self.dir_y = dx * sn + dy * cs
        px, py = self.plane_x, self.plane_y
        self.plane_x = px * cs - py * sn
        self.plane_y = px * sn + py * cs
        self.angle = math.atan2(self.dir_y, self.dir_x)

    @property
    def alive(self):
        return self.health > 0


class Game:
    def __init__(self, cols=None, rows=None):
        # Load persisted config
        cfg = config_manager.config
        self.cols = cols or cfg["resolution"]["cols"]
        self.rows = rows or cfg["resolution"]["rows"]
        self.difficulty = cfg["difficulty"]
        self.mouse_sens = cfg["mouse_sensitivity"]
        
        self.input = Input()
        # Create renderer with dummy grid for character select screen
        dummy_grid = [[0]]
        self.renderer = Renderer(self.cols, self.rows, dummy_grid)
        self.state = 'character_select'
        self.selected_character = cfg.get("character", "marine")
        self.char_select_order = ['marine', 'scout', 'heavy', 'tech']
        self.char_select_idx = self.char_select_order.index(self.selected_character)
        self.difficulty = cfg["difficulty"]
        self.difficulty_select_idx = self.difficulty
        self.minimap = True
        self.automap = False
        self.msg = ''
        self.msg_t = 0.0
        self.flash = 0.0
        self.muzzle = 0.0
        self.recoil = 0.0
        self.shoot_cd = 0.0
        self.walk = 0.0
        self.time = 0.0
        self.play_time = 0.0
        self.log = None
        self.log_t = 0.0
        self.logs_read = set()
        self.total_kills = 0
        self.kills = 0
        self.secrets_found = set()
        self.total_secrets = 0
        self.damage_numbers = []
        
        # Campaign state
        self.current_level_id = 'e1m1'
        self.levels_completed = set()
        self.campaign_episode = 1
        self.level_start_time = 0.0
        self.level_stats = {}
        self.intermission_t = 0.0
        self.show_intermission = False
        
        # Don't load level yet - wait for character selection
        # self.load_level('e1m1')

    # Cached grid dimensions for fast bounds checks
    @property
    def gh(self):
        return len(self.grid)
    
    @property
    def gw(self):
        return len(self.grid[0]) if self.grid else 0
    
    @property
    def ammo_mult(self):
        """Get ammo multiplier based on difficulty."""
        from . import config as C
        idx = self.difficulty if self.difficulty < len(C.DIFFICULTY_AMMO_MULT) else 1
        return C.DIFFICULTY_AMMO_MULT[idx]

    def load_level(self, level_id, entry_point=None):
        """Load a campaign level by ID."""
        level = LEVELS[level_id]
        self.current_level_id = level_id
        self.grid = level.grid
        self.player = Player(level.start[0], level.start[1], self.selected_character, self.difficulty)
        self.player.set_angle(0.25)
        self.enemies = []
        self.items = []
        self.barrels = []
        self.fireballs = []
        self.props = []
        self.exit_pos = None
        self.total_kills = 0
        self.kills = 0
        self.total_secrets = 0
        self.damage_numbers = []
        
        # Handle entry point (stairs up/down)
        if entry_point == 'up' and level.stairs_up:
            sx, sy = level.stairs_up[0]
            self.player.x, self.player.y = sx + 0.5, sy + 0.5
        elif entry_point == 'down' and level.stairs_down:
            sx, sy = level.stairs_down[0]
            self.player.x, self.player.y = sx + 0.5, sy + 0.5

        for kind, x, y in level.spawns:
            if kind == 'grunt' or kind == 'caster':
                self.enemies.append(Enemy(kind, x, y, self.difficulty))
                self.total_kills += 1
            elif kind == 'imp' or kind == 'demon':
                self.enemies.append(Enemy(kind, x, y, self.difficulty))
                self.total_kills += 1
            elif kind == 'boss':
                self.enemies.append(Boss(x, y, self.difficulty))
                self.total_kills += 1
            elif kind == 'barrel':
                self.barrels.append(Barrel(x, y))
            elif kind in ('torch', 'pillar', 'puddle', 'skulls'):
                self.props.append(Prop(kind, x, y))
            elif kind == 'christmas_tree':
                self.props.append(ChristmasTree(x, y))
            elif kind == 'gift_box':
                self.items.append(GiftBox(x, y, variant=len(self.items) % 4))
            else:
                self.items.append(Item(kind, x, y))

        # Count secrets in the map
        for y, row in enumerate(self.grid):
            for x, t in enumerate(row):
                if t == TILE_EXIT:
                    self.exit_pos = (x + 0.5, y + 0.5)
                if t == TILE_SECRET or t == TILE_SECRET_SECTOR:
                    self.total_secrets += 1

        self.state = 'title'
        self.msg = ''
        self.msg_t = 0.0
        self.flash = 0.0
        self.muzzle = 0.0
        self.recoil = 0.0
        self.shoot_cd = 0.0
        self.walk = 0.0
        self.play_time = 0.0
        self.level_start_time = 0.0
        self.log = None
        self.log_t = 0.0
        self.logs_read = set()
        self.secrets_found = set()
        self.automap = False
        self.seen = [[False] * len(self.grid[0]) for _ in self.grid]
        self._reveal_cell = None
        self._reveal_t = 0.0
        self._reveal()
        self.renderer = Renderer(self.cols, self.rows, self.grid)

    def reset(self):
        """Restart the current level."""
        self.load_level(self.current_level_id)

    # ------------------------------------------------------------------ #
    # world queries used by entities
    # ------------------------------------------------------------------ #
    def is_wall(self, x, y):
        gx = int(x)
        gy = int(y)
        grid = self.grid
        if gy < 0 or gy >= len(grid) or gx < 0 or gx >= len(grid[0]):
            return True
        return grid[gy][gx] != TILE_EMPTY

    def can_move(self, x, y, r):
        is_wall = self.is_wall
        if (is_wall(x - r, y - r) or is_wall(x + r, y - r) or
                is_wall(x - r, y + r) or is_wall(x + r, y + r)):
            return False
        for pr in self.props:
            if pr.solid and math.hypot(pr.x - x, pr.y - y) < r + pr.radius:
                return False
        return True

    def has_los(self, x0, y0, x1, y1):
        dx = x1 - x0
        dy = y1 - y0
        d = math.hypot(dx, dy)
        if d < 1e-4:
            return True
        steps = int(d / 0.08) + 1
        is_wall = self.is_wall
        for i in range(1, steps):
            t = i / steps
            if is_wall(x0 + dx * t, y0 + dy * t):
                return False
        return True

    def damage_player(self, dmg):
        if self.state != 'play':
            return
        p = self.player
        absorbed = min(p.armor, int(dmg * 0.6))
        p.armor -= absorbed
        p.health -= dmg - absorbed
        self.flash = 0.35
        if p.health <= 0:
            p.health = 0
            self.state = 'dead'
            self.say('YOU DIED', 5.0)

    def spawn_fireball(self, x, y, tx, ty):
        self.fireballs.append(Fireball(x, y, tx, ty))

    def spawn_imp_fireball(self, x, y, tx, ty):
        self.fireballs.append(ImpFireball(x, y, tx, ty))

    def spawn_damage_number(self, x, y, value, color=0xffd24a):
        self.damage_numbers.append(DamageNumber(x, y, value, color))

    def say(self, text, dur=2.0):
        self.msg = text
        self.msg_t = dur

    # ------------------------------------------------------------------ #
    # automap fog of war
    # ------------------------------------------------------------------ #
    def _reveal(self):
        p = self.player
        px, py = int(p.x), int(p.y)
        r = C.REVEAL_RADIUS
        gw = len(self.grid[0])
        gh = len(self.grid)
        seen = self.seen
        for y in range(max(0, py - r), min(gh, py + r + 1)):
            srow = seen[y]
            for x in range(max(0, px - r), min(gw, px + r + 1)):
                if srow[x]:
                    continue
                if self.has_los(p.x, p.y, x + 0.5, y + 0.5):
                    srow[x] = True

    def _reveal_throttled(self, dt):
        self._reveal_t -= dt
        cell = (int(self.player.x), int(self.player.y))
        if self._reveal_t <= 0.0 or cell != self._reveal_cell:
            self._reveal_t = C.REVEAL_INTERVAL
            self._reveal_cell = cell
            self._reveal()
        
        # Check for secret sector
        p = self.player
        px, py = int(p.x), int(p.y)
        if 0 <= py < len(self.grid) and 0 <= px < len(self.grid[0]):
            if self.grid[py][px] == TILE_SECRET_SECTOR:
                secret_key = (px, py)
                if secret_key not in self.secrets_found:
                    self.secrets_found.add(secret_key)
                    self.say('SECRET FOUND', 1.5)

    # ------------------------------------------------------------------ #
    # combat
    # ------------------------------------------------------------------ #
    def shoot(self):
        p = self.player
        if self.shoot_cd > 0.0:
            return
        
        weapon_data = {
            'pistol': {'ammo': 'bullets', 'damage': 10, 'fire_rate': 0.28, 'spread': 0.0, 'pellets': 1},
            'shotgun': {'ammo': 'shells', 'damage': 7, 'fire_rate': 0.85, 'spread': 0.05, 'pellets': 7},
            'chaingun': {'ammo': 'bullets', 'damage': 8, 'fire_rate': 0.12, 'spread': 0.02, 'pellets': 1},
        }
        w = weapon_data[p.weapon]
        
        if p.ammo[w['ammo']] <= 0:
            self.shoot_cd = 0.3
            self.say('OUT OF AMMO', 1.0)
            return
        p.ammo[w['ammo']] -= 1
        self.shoot_cd = w['fire_rate']
        self.muzzle = 0.07
        self.recoil = 1.0

        # For shotgun, fire multiple pellets with spread
        for pellet in range(w['pellets']):
            # Calculate spread angle
            if w['spread'] > 0.0:
                spread_angle = (random.random() - 0.5) * w['spread'] * 2
                shot_angle = p.angle + spread_angle
            else:
                shot_angle = p.angle
            
            best = None
            best_d = 1e9
            for e in self.enemies:
                if not e.alive:
                    continue
                dx = e.x - p.x
                dy = e.y - p.y
                d = math.hypot(dx, dy)
                if d > 22.0 or d >= best_d:
                    continue
                diff = math.atan2(dy, dx) - shot_angle
                diff = (diff + math.pi) % (2 * math.pi) - math.pi
                if abs(diff) < math.atan2(0.45, d) + 0.02 and self.has_los(p.x, p.y, e.x, e.y):
                    best = e
                    best_d = d

            for b in self.barrels:
                if not b.alive:
                    continue
                dx = b.x - p.x
                dy = b.y - p.y
                d = math.hypot(dx, dy)
                if d > 22.0 or d >= best_d:
                    continue
                diff = math.atan2(dy, dx) - shot_angle
                diff = (diff + math.pi) % (2 * math.pi) - math.pi
                if abs(diff) < math.atan2(0.4, d) + 0.02 and self.has_los(p.x, p.y, b.x, b.y):
                    best = b
                    best_d = d

            if best is None:
                continue
            if isinstance(best, Barrel):
                self.explode(best)
            else:
                died = best.take_damage(w['damage'])
                if died:
                    p.kills += 1
                    self.say('%s DOWN' % best.kind.upper(), 1.2)
                    # Spawn damage number
                    self.spawn_damage_number(best.x, best.y, w['damage'], 0xffd24a)

    def explode(self, barrel):
        if not barrel.alive:
            return
        barrel.alive = False
        self.flash = max(self.flash, 0.25)
        bx, by = barrel.x, barrel.y
        for e in self.enemies:
            if not e.alive:
                continue
            d = math.hypot(e.x - bx, e.y - by)
            if d < 3.2:
                if e.take_damage(int(120 * (1 - d / 3.6))):
                    self.player.kills += 1
        d = math.hypot(self.player.x - bx, self.player.y - by)
        if d < 2.6:
            self.damage_player(int(30 * (1 - d / 3.0)))
        for b in self.barrels:
            if b.alive and b is not barrel:
                if math.hypot(b.x - bx, b.y - by) < 2.6:
                    b.alive = False
        self.say('BOOM', 0.8)

    # ------------------------------------------------------------------ #
    # interaction
    # ------------------------------------------------------------------ #
    def interact(self):
        if self.state != 'play':
            return
        p = self.player
        gx = int(p.x)
        gy = int(p.y)

        # stairs down
        for yy in range(gy - 1, gy + 2):
            for xx in range(gx - 1, gx + 2):
                if not (0 <= yy < len(self.grid) and 0 <= xx < len(self.grid[0])):
                    continue
                if self.grid[yy][xx] == TILE_STAIRS_DOWN:
                    self._use_stairs_down()
                    return

        # stairs up
        for yy in range(gy - 1, gy + 2):
            for xx in range(gx - 1, gx + 2):
                if not (0 <= yy < len(self.grid) and 0 <= xx < len(self.grid[0])):
                    continue
                if self.grid[yy][xx] == TILE_STAIRS_UP:
                    self._use_stairs_up()
                    return

        # lore terminal (a solid wall tile) - read the log
        best_t = None
        best_td = 1.9
        for yy in range(gy - 2, gy + 3):
            for xx in range(gx - 2, gx + 3):
                if not (0 <= yy < len(self.grid) and 0 <= xx < len(self.grid[0])):
                    continue
                if self.grid[yy][xx] != TILE_TERMINAL:
                    continue
                d = math.hypot(xx + 0.5 - p.x, yy + 0.5 - p.y)
                if d < best_td:
                    best_td = d
                    best_t = (xx, yy)
        if best_t is not None:
            self._read_terminal(best_t[0], best_t[1])
            return

        # secret walls (push walls)
        for yy in range(gy - 1, gy + 2):
            for xx in range(gx - 1, gx + 2):
                if not (0 <= yy < len(self.grid) and 0 <= xx < len(self.grid[0])):
                    continue
                if self.grid[yy][xx] == TILE_SECRET:
                    self.grid[yy][xx] = TILE_EMPTY
                    self.say('SECRET REVEALED', 1.5)
                    return

        # gift boxes (Christmas easter egg)
        for gb in self.items:
            if isinstance(gb, GiftBox) and not gb.opened:
                if math.hypot(gb.x - p.x, gb.y - p.y) < 1.5:
                    gb.opened = True
                    gb.anim = 1.0  # opening animation
                    # Random reward
                    reward = random.choice(['health', 'armor', 'bullets', 'shells'])
                    if reward == 'health':
                        if p.health < 100:
                            p.health = min(100, p.health + 25)
                            self.say('+25 HEALTH', 1.2)
                    elif reward == 'armor':
                        if p.armor < 100:
                            p.armor = min(100, p.armor + 25)
                            self.say('+25 ARMOR', 1.2)
                    elif reward == 'bullets':
                        amt = int(20 * self.ammo_mult)
                        p.ammo['bullets'] = min(200, p.ammo['bullets'] + amt)
                        self.say('+%d BULLETS' % amt, 1.2)
                    elif reward == 'shells':
                        amt = int(8 * self.ammo_mult)
                        p.ammo['shells'] = min(50, p.ammo['shells'] + amt)
                        self.say('+%d SHELLS' % amt, 1.2)
                    self.say('MERRY CHRISTMAS!', 2.0)
                    return

        # exit switch
        if self.exit_pos:
            d = math.hypot(self.exit_pos[0] - p.x, self.exit_pos[1] - p.y)
            if d < 2.2:
                self._complete_level()
                return

        # secret exit (triggers secret level)
        for yy in range(gy - 1, gy + 2):
            for xx in range(gx - 1, gx + 2):
                if not (0 <= yy < len(self.grid) and 0 <= xx < len(self.grid[0])):
                    continue
                if self.grid[yy][xx] == TILE_SECRET_EXIT:
                    d = math.hypot(xx + 0.5 - p.x, yy + 0.5 - p.y)
                    if d < 2.2:
                        self._complete_level(secret=True)
                        return

        # doors (plain doors and keycard-locked blast doors)
        for yy in range(gy - 2, gy + 3):
            for xx in range(gx - 2, gx + 3):
                if not (0 <= yy < len(self.grid) and 0 <= xx < len(self.grid[0])):
                    continue
                t = self.grid[yy][xx]
                if t not in (TILE_DOOR, TILE_DOOR_RED, TILE_DOOR_BLUE):
                    continue
                cx = xx + 0.5
                cy = yy + 0.5
                d = math.hypot(cx - p.x, cy - p.y)
                if d >= 1.9:
                    continue
                if t == TILE_DOOR_RED and 'keycard_r' not in p.keys:
                    self.say('RED KEYCARD REQUIRED', 1.6)
                    return
                if t == TILE_DOOR_BLUE and 'keycard_b' not in p.keys:
                    self.say('BLUE KEYCARD REQUIRED', 1.6)
                    return
                self.grid[yy][xx] = TILE_EMPTY
                self.say('BLAST DOOR OPENED' if t != TILE_DOOR else 'DOOR OPENED', 1.0)
                return
        self.say('NOTHING TO USE', 0.8)

    def _use_stairs_down(self):
        level = LEVELS[self.current_level_id]
        if level.exit_level:
            self._save_level_stats()
            self.load_level(level.exit_level, entry_point='up')
            self.say('DESCENDING...', 1.5)
        else:
            self.say('NO PATH DOWN', 1.0)

    def _use_stairs_up(self):
        # Find the level that has this level as its exit
        for lid, lvl in LEVELS.items():
            if lvl.exit_level == self.current_level_id:
                self._save_level_stats()
                self.load_level(lid, entry_point='down')
                self.say('ASCENDING...', 1.5)
                return
        self.say('NO PATH UP', 1.0)

    def _complete_level(self, secret=False):
        self._save_level_stats()
        self.levels_completed.add(self.current_level_id)
        level = LEVELS[self.current_level_id]
        if secret and level.secret_exit_level:
            self.show_intermission = True
            self.intermission_t = 4.0
            self.state = 'intermission'
            self.next_level_id = level.secret_exit_level
        elif level.exit_level:
            self.show_intermission = True
            self.intermission_t = 4.0
            self.state = 'intermission'
            self.next_level_id = level.exit_level
        else:
            self.state = 'win'
            self.say('CAMPAIGN COMPLETE', 5.0)

    def _save_level_stats(self):
        level = LEVELS[self.current_level_id]
        self.level_stats[self.current_level_id] = {
            'kills': self.kills,
            'total_kills': self.total_kills,
            'time': self.play_time,
            'logs': len(self.logs_read),
            'secrets': len(self.secrets_found),
            'total_secrets': self.total_secrets,
        }

    def save_game(self, path='save.json'):
        """Save campaign progress to a JSON file."""
        data = {
            'version': 1,
            'current_level_id': self.current_level_id,
            'levels_completed': list(self.levels_completed),
            'campaign_episode': self.campaign_episode,
            'level_stats': self.level_stats,
            'selected_character': self.selected_character,
            'player': {
                'character_id': self.player.character_id,
                'health': self.player.health,
                'armor': self.player.armor,
                'ammo': self.player.ammo,
                'keys': list(self.player.keys),
            },
        }
        try:
            with open(path, 'w') as f:
                json.dump(data, f)
            self.say('GAME SAVED', 1.5)
        except Exception as e:
            self.say('SAVE FAILED: %s' % e, 2.0)

    def load_game(self, path='save.json'):
        """Load campaign progress from a JSON file."""
        try:
            with open(path, 'r') as f:
                data = json.load(f)
            
            if data.get('version', 0) != 1:
                self.say('INCOMPATIBLE SAVE VERSION', 2.0)
                return False
            
            self.current_level_id = data.get('current_level_id', 'e1m1')
            self.levels_completed = set(data.get('levels_completed', []))
            self.campaign_episode = data.get('campaign_episode', 1)
            self.level_stats = data.get('level_stats', {})
            self.selected_character = data.get('selected_character', 'marine')
            
            # Load player state
            pdata = data.get('player', {})
            saved_character = pdata.get('character_id', 'marine')
            self.player.health = pdata.get('health', 100)
            self.player.armor = pdata.get('armor', 50)
            self.player.ammo = pdata.get('ammo', 50)
            self.player.keys = set(pdata.get('keys', []))
            
            # Reload the level with saved player state (preserves character)
            self.load_level(self.current_level_id)
            self.say('GAME LOADED', 1.5)
            return True
        except FileNotFoundError:
            self.say('NO SAVE FILE FOUND', 2.0)
            return False
        except Exception as e:
            self.say('LOAD FAILED: %s' % e, 2.0)
            return False

    def _read_terminal(self, x, y):
        entry = LOGS.get((x, y))
        if entry is None:
            self.say('TERMINAL OFFLINE', 1.2)
            return
        title, body = entry
        self.log = (title, body)
        self.log_t = 9.0
        self.logs_read.add((x, y))
        self.say('LOG RECOVERED', 1.0)

    # ------------------------------------------------------------------ #
    # update
    # ------------------------------------------------------------------ #
    def update(self, dt):
        self.time += dt
        if self.msg_t > 0.0:
            self.msg_t -= dt
        if self.log_t > 0.0:
            self.log_t -= dt
            if self.log_t <= 0.0:
                self.log = None
        if self.flash > 0.0:
            self.flash = max(0.0, self.flash - dt * 2.5)
        if self.muzzle > 0.0:
            self.muzzle = max(0.0, self.muzzle - dt)
        if self.recoil > 0.0:
            self.recoil = max(0.0, self.recoil - dt * 6.0)
        if self.shoot_cd > 0.0:
            self.shoot_cd -= dt

        if self.state == 'intermission':
            self.intermission_t -= dt
            if self.intermission_t <= 0.0:
                self.show_intermission = False
                self.load_level(self.next_level_id, entry_point='up')
            return

        if self.state == 'play':
            self.play_time += dt
            self._reveal_throttled(dt)
            self._update_player(dt)
            self._auto_doors()
            for e in self.enemies:
                e.update(dt, self)
            for it in self.items:
                it.update(dt)
            for pr in self.props:
                pr.update(dt)
            for b in self.barrels:
                b.update(dt)
            for f in self.fireballs:
                f.update(dt, self)
            self.fireballs = [f for f in self.fireballs if f.life > 0.0]
            for dn in self.damage_numbers:
                dn.update(dt)
            self.damage_numbers = [dn for dn in self.damage_numbers if dn.alive]
            self._pickups()

        # Mouse deltas are consumed once per frame.
        self.input.mouse_dx = 0.0
        self.input.mouse_dy = 0.0

    def _update_player(self, dt):
        p = self.player
        inp = self.input

        turn = 0.0
        # Mouse look (horizontal delta accumulated since the last frame).
        if inp.mouse_dx:
            p.rotate(inp.mouse_dx * C.MOUSE_SENS)
        # Simulated mouse-lock: holding the cursor in the outer edge band
        # keeps panning, so a full 360 is possible without a real lock.
        if inp.mouse_x is not None and inp.cols > 0:
            edge = max(4, int(inp.cols * C.EDGE_FRAC))
            if inp.mouse_x <= edge:
                p.rotate(-C.EDGE_TURN_SPEED * dt)
            elif inp.mouse_x >= inp.cols - edge + 1:
                p.rotate(C.EDGE_TURN_SPEED * dt)
        # Keyboard turning: arrows, J/L, and Q/E as reliable fallbacks.
        # A press always applies a small impulse, then holding repeats.
        if inp.hit('LEFT') or inp.hit('j') or inp.hit('q'):
            p.rotate(-C.KEY_TURN_IMPULSE)
            turn -= 1.0
        if inp.hit('RIGHT') or inp.hit('l') or inp.hit('e'):
            p.rotate(C.KEY_TURN_IMPULSE)
            turn += 1.0
        if inp.is_down('LEFT') or inp.is_down('j') or inp.is_down('q'):
            turn -= 1.0
        if inp.is_down('RIGHT') or inp.is_down('l') or inp.is_down('e'):
            turn += 1.0
        if turn:
            p.rotate(turn * C.ROT_SPEED * dt)

        fwd = 0.0
        if inp.is_down('w'):
            fwd += 1.0
        if inp.is_down('s'):
            fwd -= 1.0
        strafe = 0.0
        if inp.is_down('d'):
            strafe += 1.0
        if inp.is_down('a'):
            strafe -= 1.0

        if fwd or strafe:
            norm = math.hypot(fwd, strafe) or 1.0
            fwd /= norm
            strafe /= norm
            dirX, dirY = p.dir_x, p.dir_y
            rightX = -dirY
            rightY = dirX
            move_speed = C.MOVE_SPEED * p.move_speed_mult
            strafe_speed = C.STRAFE_SPEED * p.strafe_speed_mult
            dx = (dirX * fwd * move_speed + rightX * strafe * strafe_speed) * dt
            dy = (dirY * fwd * move_speed + rightY * strafe * strafe_speed) * dt
            r = C.PLAYER_RADIUS
            if self.can_move(p.x + dx, p.y, r):
                p.x += dx
            if self.can_move(p.x, p.y + dy, r):
                p.y += dy
            self.walk += dt * 9.0
        else:
            self.walk += dt * 2.0

        if inp.hit(' ') or inp.hit('MOUSE1'):
            self.shoot()
        if inp.hit('f'):
            self.interact()
        # Weapon switching: 1=pistol, 2=shotgun, 3=chaingun
        if inp.hit('1') and 'pistol' in p.owned_weapons:
            p.weapon = 'pistol'
            self.say('PISTOL', 1.0)
        if inp.hit('2') and 'shotgun' in p.owned_weapons:
            p.weapon = 'shotgun'
            self.say('SHOTGUN', 1.0)
        if inp.hit('3') and 'chaingun' in p.owned_weapons:
            p.weapon = 'chaingun'
            self.say('CHAINGUN', 1.0)

    def _auto_doors(self):
        """Slide doors open when the player gets close (no key required)."""
        p = self.player
        gx = int(p.x)
        gy = int(p.y)
        for yy in range(gy - 2, gy + 3):
            for xx in range(gx - 2, gx + 3):
                if not (0 <= yy < len(self.grid) and 0 <= xx < len(self.grid[0])):
                    continue
                if self.grid[yy][xx] != TILE_DOOR:
                    continue
                cx = xx + 0.5
                cy = yy + 0.5
                if math.hypot(cx - p.x, cy - p.y) <= C.DOOR_AUTO_OPEN:
                    self.grid[yy][xx] = TILE_EMPTY
                    self.say('DOOR OPENED', 1.0)
                    return

    def _pickups(self):
        p = self.player
        for it in self.items:
            if isinstance(it, GiftBox):
                continue  # Handled in interact()
            if it.taken:
                continue
            if math.hypot(it.x - p.x, it.y - p.y) > 0.55:
                continue
            if it.kind == 'health':
                if p.health >= 100:
                    continue
                p.health = min(100, p.health + 25)
                self.say('+25 HEALTH', 1.2)
            elif it.kind == 'armor':
                if p.armor >= 100:
                    continue
                p.armor = min(100, p.armor + 25)
                self.say('+25 ARMOR', 1.2)
            elif it.kind == 'keycard_r':
                p.keys.add('keycard_r')
                self.say('RED KEYCARD ACQUIRED', 2.2)
            elif it.kind == 'keycard_b':
                p.keys.add('keycard_b')
                self.say('BLUE KEYCARD ACQUIRED', 2.2)
            elif it.kind == 'shotgun':
                if 'shotgun' not in p.owned_weapons:
                    p.owned_weapons.add('shotgun')
                    p.weapon = 'shotgun'
                    self.say('SHOTGUN ACQUIRED', 2.0)
                p.ammo['shells'] = min(50, p.ammo['shells'] + int(8 * self.ammo_mult))
                self.say('+%d SHELLS' % int(8 * self.ammo_mult), 1.2)
            elif it.kind == 'chaingun':
                if 'chaingun' not in p.owned_weapons:
                    p.owned_weapons.add('chaingun')
                    p.weapon = 'chaingun'
                    self.say('CHAINGUN ACQUIRED', 2.0)
                p.ammo['bullets'] = min(200, p.ammo['bullets'] + int(20 * self.ammo_mult))
                self.say('+%d BULLETS' % int(20 * self.ammo_mult), 1.2)
            else:  # ammo box
                p.ammo['bullets'] = min(200, p.ammo['bullets'] + int(20 * self.ammo_mult))
                self.say('+%d BULLETS' % int(20 * self.ammo_mult), 1.2)
            it.taken = True

    # ------------------------------------------------------------------ #
    # input / loop
    # ------------------------------------------------------------------ #
    def handle_global_input(self):
        inp = self.input
        # Q is a turn key now; quit with ESC or Ctrl+C.
        if inp.hit('ESC') or inp.hit('\x03'):
            return False
        enter = inp.hit('\r') or inp.hit('\n') or inp.hit(' ')
        
        # Auto-advance flags for character and difficulty selection
        if not hasattr(self, '_auto_char_done'):
            self._auto_char_done = False
        if not hasattr(self, '_auto_diff_done'):
            self._auto_diff_done = False
        
        if self.state == 'character_select':
            # Auto-confirm if config has a valid character and user hasn't interacted
            if not self._auto_char_done and self.selected_character in self.char_select_order:
                self.char_select_idx = self.char_select_order.index(self.selected_character)
                config_manager.config["character"] = self.selected_character
                config_manager.save()
                self.state = 'difficulty_select'
                self._auto_char_done = True
                return True
            if inp.hit('up') or inp.hit('w'):
                self.char_select_idx = (self.char_select_idx - 1) % len(self.char_select_order)
                self._auto_char_done = True
            elif inp.hit('down') or inp.hit('s'):
                self.char_select_idx = (self.char_select_idx + 1) % len(self.char_select_order)
                self._auto_char_done = True
            elif enter:
                self.selected_character = self.char_select_order[self.char_select_idx]
                config_manager.config["character"] = self.selected_character
                config_manager.save()
                self.state = 'difficulty_select'
            return True
        if self.state == 'difficulty_select':
            # Auto-confirm difficulty from config
            if not self._auto_diff_done and 0 <= self.difficulty < len(C.DIFFICULTY_NAMES):
                self.difficulty_select_idx = self.difficulty
                config_manager.config["difficulty"] = self.difficulty
                config_manager.save()
                self.load_level('e1m1')
                self._auto_diff_done = True
                return True
            if inp.hit('up') or inp.hit('w'):
                self.difficulty_select_idx = (self.difficulty_select_idx - 1) % len(C.DIFFICULTY_NAMES)
                self._auto_diff_done = True
            elif inp.hit('down') or inp.hit('s'):
                self.difficulty_select_idx = (self.difficulty_select_idx + 1) % len(C.DIFFICULTY_NAMES)
                self._auto_diff_done = True
            elif enter:
                self.difficulty = self.difficulty_select_idx
                config_manager.config["difficulty"] = self.difficulty
                config_manager.save()
                self.load_level('e1m1')
            return True
        if self.state == 'title':
            if enter:
                self.state = 'briefing'
            return True
        if self.state == 'briefing':
            if enter:
                self.state = 'play'
                self.say('SECTOR 3 - FIND THE RED KEYCARD', 3.5)
            return True
        if self.log and (inp.hit('\r') or inp.hit('\n')):
            self.log = None
            self.log_t = 0.0
            return True
        if inp.hit('m'):
            self.minimap = not self.minimap
        if inp.hit('\t'):
            self.automap = not self.automap
        if inp.hit('\x1b[15~'):  # F5
            self.save_game()
        if inp.hit('\x1b[20~'):  # F9
            if self.load_game():
                self.state = 'play'
        if self.state in ('dead', 'win') and inp.hit('r'):
            self.reset()
            self.state = 'play'
            self.say('SECTOR 3 - FIND THE RED KEYCARD', 3.0)
        return True

    def step(self, dt):
        self.input.poll()
        if not self.handle_global_input():
            return False
        self.update(dt)
        return True

    def draw(self):
        return self.renderer.render(self)

    def resize_if_needed(self):
        size = shutil.get_terminal_size((self.cols, self.rows))
        cols = max(C.MIN_COLS, size.columns)
        rows = max(C.MIN_ROWS, size.lines)
        if cols != self.cols or rows != self.rows:
            self.cols = cols
            self.rows = rows
            if hasattr(self, 'grid') and self.grid:
                self.renderer = Renderer(cols, rows, self.grid)
            else:
                dummy_grid = [[0]]
                self.renderer = Renderer(cols, rows, dummy_grid)

    # ------------------------------------------------------------------ #
    # entry points
    # ------------------------------------------------------------------ #
    def run(self):
        self.input.start()
        out = sys.stdout.buffer
        out.write(b'\x1b[?1049h\x1b[?25l\x1b[?7l\x1b[2J')
        out.flush()
        last = time.perf_counter()
        acc = 0.0
        try:
            while True:
                now = time.perf_counter()
                dt = now - last
                last = now
                if dt > 0.1:
                    dt = 0.1
                self.resize_if_needed()
                if not self.step(dt):
                    break
                frame = self.draw()
                out.write(frame.encode('utf-8'))
                out.flush()
                self.input.end_frame()

                acc += dt
                if acc > 1.0:
                    acc = 0.0
                # simple frame cap at 60 FPS
                spent = time.perf_counter() - now
                if spent < 1.0 / 60.0:
                    time.sleep(1.0 / 60.0 - spent)
        finally:
            config_manager.save()
            self.input.stop()
            out.write(b'\x1b[0m\x1b[?25h\x1b[?7h\x1b[?1049l')
            out.flush()

    def bench(self, frames=200):
        """Headless benchmark: returns (ms_per_frame, fps)."""
        if self.state == 'character_select':
            self.selected_character = 'marine'
            self.load_level('e1m1')
        elif self.state != 'play':
            self.state = 'play'
        t0 = time.perf_counter()
        for _ in range(frames):
            self.update(1.0 / 60.0)
            self.draw()
        dt = time.perf_counter() - t0
        return dt / frames * 1000.0, frames / dt

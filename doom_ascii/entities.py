"""Entity logic: enemies, items, barrels and fireballs."""

import math
import random

from . import config as C


class Enemy:
    GRUNT = 'grunt'
    CASTER = 'caster'
    IMP = 'imp'
    DEMON = 'demon'

    def __init__(self, kind, x, y, difficulty=1):
        self.kind = kind
        self.x = x
        self.y = y
        self.radius = 0.30
        
        # Base stats
        if kind == self.GRUNT:
            base_hp = 60
            base_speed = 1.55
            base_dmg = 11
            attack_range = 1.15
            attack_cd = 1.15
        elif kind == self.CASTER:
            base_hp = 45
            base_speed = 1.05
            base_dmg = 14
            attack_range = 7.0
            attack_cd = 2.1
        elif kind == self.IMP:
            base_hp = 60
            base_speed = 1.3
            base_dmg = 12
            attack_range = 12.0
            attack_cd = 2.5
        elif kind == self.DEMON:
            base_hp = 150
            base_speed = 2.5
            base_dmg = 18
            attack_range = 1.8
            attack_cd = 1.5
        else:
            base_hp = 60
            base_speed = 1.55
            base_dmg = 11
            attack_range = 1.15
            attack_cd = 1.15

        # Apply difficulty scaling
        hp_mult = C.DIFFICULTY_ENEMY_HP_MULT[difficulty] if difficulty < len(C.DIFFICULTY_ENEMY_HP_MULT) else 1.0
        dmg_mult = C.DIFFICULTY_ENEMY_DMG_MULT[difficulty] if difficulty < len(C.DIFFICULTY_ENEMY_DMG_MULT) else 1.0
        speed_mult = C.DIFFICULTY_ENEMY_SPEED_MULT[difficulty] if difficulty < len(C.DIFFICULTY_ENEMY_SPEED_MULT) else 1.0

        self.maxhp = int(base_hp * hp_mult)
        self.hp = self.maxhp
        self.speed = base_speed * speed_mult
        self.melee_damage = int(base_dmg * dmg_mult)
        self.attack_range = attack_range
        self.base_attack_cd = attack_cd
        
        self.state = 'idle'
        self.timer = 0.0
        self.attack_cd = 0.0
        self.hurt = 0.0
        self.lost = 0.0
        self.anim = random.random() * 6.28
        self.death_t = 0.0

    @property
    def alive(self):
        return self.state not in ('dying', 'dead')

    def take_damage(self, dmg):
        if not self.alive:
            return False
        self.hp -= dmg
        self.hurt = 0.16
        if self.hp <= 0:
            self.hp = 0
            self.state = 'dying'
            self.death_t = 0.0
            return True
        self.state = 'hurt'
        self.timer = 0.18
        return False

    def update(self, dt, world):
        self.anim += dt
        if self.state == 'dead':
            return
        if self.state == 'dying':
            self.death_t += dt
            if self.death_t >= 0.7:
                self.state = 'dead'
            return

        if self.hurt > 0.0:
            self.hurt -= dt
        if self.attack_cd > 0.0:
            self.attack_cd -= dt

        px, py = world.player.x, world.player.y
        dx = px - self.x
        dy = py - self.y
        dist = math.hypot(dx, dy)
        los = world.has_los(self.x, self.y, px, py)

        if self.state == 'idle':
            if los and dist < 14.0:
                self.state = 'chase'
                self.lost = 0.0

        elif self.state == 'chase':
            if los:
                self.lost = 0.0
            else:
                self.lost += dt
                if self.lost > 2.5:
                    self.state = 'idle'
                    return
            
            if self.kind == self.GRUNT:
                reach = 1.15
            elif self.kind == self.CASTER:
                reach = 7.0
            elif self.kind == self.IMP:
                reach = 12.0
            elif self.kind == self.DEMON:
                reach = 1.8
            else:
                reach = 1.15
                
            if los and dist <= reach and self.attack_cd <= 0.0:
                self.state = 'attack'
                if self.kind == self.GRUNT:
                    self.timer = 0.42
                elif self.kind == self.CASTER:
                    self.timer = 0.55
                elif self.kind == self.IMP:
                    self.timer = 0.6
                elif self.kind == self.DEMON:
                    self.timer = 0.3
            else:
                self._advance(dx, dy, dist, dt, world)

        elif self.state == 'attack':
            self.timer -= dt
            if self.timer <= 0.0:
                if self.kind == self.GRUNT:
                    if dist < 1.55 and los:
                        world.damage_player(self.melee_damage)
                    self.attack_cd = self.base_attack_cd
                elif self.kind == self.CASTER:
                    if los:
                        world.spawn_fireball(self.x, self.y, px, py)
                    self.attack_cd = self.base_attack_cd
                elif self.kind == self.IMP:
                    if los:
                        world.spawn_imp_fireball(self.x, self.y, px, py)
                    self.attack_cd = self.base_attack_cd
                elif self.kind == self.DEMON:
                    if dist < 2.0 and los:
                        world.damage_player(self.melee_damage)
                    self.attack_cd = self.base_attack_cd
                self.state = 'chase'

        elif self.state == 'hurt':
            self.timer -= dt
            if self.timer <= 0.0:
                self.state = 'chase'

    def _advance(self, dx, dy, dist, dt, world):
        if dist < 1e-4:
            return
        step = self.speed * dt
        mx = dx / dist * step
        my = dy / dist * step
        r = self.radius
        if world.can_move(self.x + mx, self.y, r):
            self.x += mx
        if world.can_move(self.x, self.y + my, r):
            self.y += my


class Item:
    def __init__(self, kind, x, y):
        self.kind = kind
        self.x = x
        self.y = y
        self.taken = False
        self.anim = random.random() * 6.28

    def update(self, dt):
        self.anim += dt


class Barrel:
    def __init__(self, x, y):
        self.x = x
        self.y = y
        self.radius = 0.32
        self.hp = 20
        self.alive = True
        self.anim = random.random() * 6.28

    def update(self, dt):
        self.anim += dt

    def take_damage(self, dmg):
        if not self.alive:
            return False
        self.hp -= dmg
        if self.hp <= 0:
            self.alive = False
            return True
        return False


class Prop:
    """Decorative environment object. Pillars are solid; the rest are not."""

    def __init__(self, kind, x, y):
        self.kind = kind
        self.x = x
        self.y = y
        self.solid = kind == 'pillar'
        self.radius = 0.28 if self.solid else 0.0
        self.anim = random.random() * 6.28

    def update(self, dt):
        self.anim += dt


class Fireball:
    def __init__(self, x, y, tx, ty):
        dx = tx - x
        dy = ty - y
        d = math.hypot(dx, dy) or 1.0
        self.x = x
        self.y = y
        self.vx = dx / d * 4.2
        self.vy = dy / d * 4.2
        self.life = 4.0
        self.anim = 0.0

    def update(self, dt, world):
        self.life -= dt
        self.anim += dt
        if self.life <= 0.0:
            return
        nx = self.x + self.vx * dt
        ny = self.y + self.vy * dt
        if world.is_wall(nx, ny):
            self.life = 0.0
            return
        self.x = nx
        self.y = ny
        if math.hypot(self.x - world.player.x, self.y - world.player.y) < 0.45:
            world.damage_player(14)
            self.life = 0.0


class ImpFireball:
    """Imp's fireball projectile - arcs slightly."""
    def __init__(self, x, y, tx, ty):
        dx = tx - x
        dy = ty - y
        d = math.hypot(dx, dy) or 1.0
        self.x = x
        self.y = y
        self.vx = dx / d * 5.0
        self.vy = dy / d * 5.0
        self.life = 5.0
        self.anim = 0.0
        self.radius = 0.2

    def update(self, dt, world):
        self.life -= dt
        self.anim += dt
        if self.life <= 0.0:
            return
        nx = self.x + self.vx * dt
        ny = self.y + self.vy * dt
        if world.is_wall(nx, ny):
            self.life = 0.0
            return
        self.x = nx
        self.y = ny
        if math.hypot(self.x - world.player.x, self.y - world.player.y) < 0.4:
            world.damage_player(12)
            self.life = 0.0


class DamageNumber:
    """Floating damage number that rises and fades."""
    def __init__(self, x, y, value, color=0xffd24a):
        self.x = x
        self.y = y
        self.value = value
        self.color = color
        self.life = 0.8
        self.max_life = 0.8
        self.vy = -0.8  # upward velocity

    def update(self, dt):
        self.life -= dt
        self.y += self.vy * dt

    @property
    def alive(self):
        return self.life > 0.0

    def get_alpha(self):
        return self.life / self.max_life


class ChristmasTree:
    """Animated Christmas tree for the Easter egg."""
    def __init__(self, x, y):
        self.kind = 'christmas_tree'
        self.x = x
        self.y = y
        self.anim = 0.0
        self.radius = 0.5
        self.solid = True  # Can't walk through the tree

    def update(self, dt):
        self.anim += dt


class GiftBox:
    """Gift box that can be opened for a reward."""
    def __init__(self, x, y, variant=0):
        self.kind = 'gift_box'
        self.x = x
        self.y = y
        self.anim = 0.0
        self.variant = variant
        self.opened = False
        self.radius = 0.4
        self.solid = False  # Can walk up to it to open

    def update(self, dt):
        self.anim += dt


class Boss:
    """Gateway Avatar boss for E1M3."""
    PHASES = 3
    
    def __init__(self, x, y, difficulty=1):
        self.kind = 'boss'
        self.x = x
        self.y = y
        self.radius = 0.6
        hp_mult = C.DIFFICULTY_ENEMY_HP_MULT[difficulty] if difficulty < len(C.DIFFICULTY_ENEMY_HP_MULT) else 1.0
        dmg_mult = C.DIFFICULTY_ENEMY_DMG_MULT[difficulty] if difficulty < len(C.DIFFICULTY_ENEMY_DMG_MULT) else 1.0
        self.maxhp = int(500 * hp_mult)
        self.hp = self.maxhp
        self.speed = 0.0  # Stationary
        self.state = 'idle'
        self.timer = 0.0
        self.attack_cd = 0.0
        self.hurt = 0.0
        self.anim = 0.0
        self.death_t = 0.0
        self.phase = 0
        self.phase_hp_thresholds = [self.maxhp * 2 // 3, self.maxhp // 3]
        self.spawn_timer = 0.0
        self.difficulty = difficulty
        self.dmg_mult = dmg_mult

    @property
    def alive(self):
        return self.state not in ('dying', 'dead')

    def take_damage(self, dmg):
        if not self.alive:
            return False
        self.hp -= dmg
        self.hurt = 0.16
        if self.hp <= 0:
            self.hp = 0
            self.state = 'dying'
            self.death_t = 0.0
            return True
        self.state = 'hurt'
        self.timer = 0.18
        # Check phase transition
        for i, thresh in enumerate(self.phase_hp_thresholds):
            if self.hp <= thresh and self.phase == i:
                self.phase = i + 1
                self.attack_cd = 0.0  # Immediate attack on phase change
        return False

    def update(self, dt, world):
        self.anim += dt
        if self.state == 'dead':
            return
        if self.state == 'dying':
            self.death_t += dt
            if self.death_t >= 2.0:
                self.state = 'dead'
            return

        if self.hurt > 0.0:
            self.hurt -= dt
        if self.attack_cd > 0.0:
            self.attack_cd -= dt

        px, py = world.player.x, world.player.y
        dx = px - self.x
        dy = py - self.y
        dist = math.hypot(dx, dy)
        los = world.has_los(self.x, self.y, px, py)

        if self.state == 'idle':
            if los and dist < 20.0:
                self.state = 'attack'
                self.timer = 1.0
                self.attack_cd = 0.5

        elif self.state == 'attack':
            self.timer -= dt
            if self.timer <= 0.0:
                if los:
                    # Phase-based attacks
                    if self.phase == 0:
                        # Phase 1: Single fireball
                        world.spawn_fireball(self.x, self.y, px, py)
                        self.attack_cd = 1.5
                    elif self.phase == 1:
                        # Phase 2: Three fireballs spread
                        for angle_off in (-0.3, 0.0, 0.3):
                            tx = px + math.cos(math.atan2(dy, dx) + angle_off) * 10
                            ty = py + math.sin(math.atan2(dy, dx) + angle_off) * 10
                            world.spawn_fireball(self.x, self.y, tx, ty)
                        self.attack_cd = 2.0
                    elif self.phase >= 2:
                        # Phase 3: Rapid fire + spawn minions
                        world.spawn_fireball(self.x, self.y, px, py)
                        # Spawn a grunt occasionally
                        if self.spawn_timer <= 0.0:
                            if random.random() < 0.3:
                                world.enemies.append(Enemy(Enemy.GRUNT, self.x + 1.5, self.y + 1.5))
                                world.total_kills += 1
                            self.spawn_timer = 8.0
                        self.attack_cd = 1.0
                        self.spawn_timer -= dt
                else:
                    self.attack_cd = 1.0
                self.state = 'idle'

        elif self.state == 'hurt':
            self.timer -= dt
            if self.timer <= 0.0:
                self.state = 'idle'
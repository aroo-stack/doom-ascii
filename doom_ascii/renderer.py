"""Textured DDA raycaster, sprite renderer, HUD and terminal serialiser.

Rendering strategy
------------------
* The framebuffer is COLS x (ROWS * 2) RGB pixels.
* Each terminal cell uses the upper-half block '▀': foreground = top pixel,
  background = bottom pixel (24-bit ANSI), doubling vertical resolution.
* Walls: one DDA ray per column, procedural 64x64 textures, distance fog and
  N/S darkening. Tech panels and the exit switch have two animation variants.
* Floor/ceiling: per-row floor casting with 32x32 procedural textures. Each
  fog level has a pre-shaded 32x32 lookup table, so the inner loop is a couple
  of array reads.
 * Sprites: per-column z-buffer, high-res procedural pixel art with walk,
   attack, pain and multi-stage death frames.
* Overlays: fog-of-war minimap, full automap (Tab), lore log box, title /
   briefing screens and the end-of-level tally.
* The whole frame is composed into a cell grid and flushed as one string.
"""

import math

from . import config as C
from .config import CHARACTER_CLASSES
from .entities import GiftBox
from .map_data import (BRIEFING_LINES, BRIEFING_WARN, LEVELS, TITLE, TITLE_LINES,
                        TITLE_SUB, TITLE_TAG, TOTAL_LOGS, TILE_DOOR,
                        TILE_EXIT, TILE_TERMINAL, epilogue)
from .sprites import SPRITES, sprite_size

TS = 64
TS_MASK = TS - 1
FTS = 32
FTS_MASK = FTS - 1

# Ray direction cache: precompute camera basis for discrete angles
RAY_CACHE_STEPS = 1024  # ~0.34 degree per step
MAX_DDA_STEPS = 64  # Reduced from 128 for 24x24 maps


class Renderer:
    def __init__(self, cols, rows, grid):
        self.cols = cols
        self.rows = rows
        self.W = cols
        self.H = rows * 2
        self.grid = grid
        self.pix = [[0] * cols for _ in range(self.H)]
        self.zbuf = [1e9] * cols
        self._shade_cache = {}

        self.tex = {t: self._build_texture(t, 0) for t in (1, 2, 4, 6, 7, 9, 10)}
        self.tex_anim = {3: [self._build_texture(3, 0), self._build_texture(3, 1)],
                         5: [self._build_texture(5, 0), self._build_texture(5, 1)],
                         8: [self._build_texture(8, 0), self._build_texture(8, 1)]}

        floor = self._build_floor_texture()
        ceil = self._build_ceil_texture()
        self.floor_shaded = self._build_shaded(floor)
        self.ceil_shaded = self._build_shaded(ceil)

        # Pre-shade all wall textures for all shade levels (avoids shade() calls in hot loop)
        self.tex_shaded = {}
        self._build_shaded_walls()

        # Pre-shade sprite textures for common case (tint=0, dark=0)
        self.sprite_shaded = {}
        self._build_shaded_sprites()

        # Precompute ray direction cache
        self._build_ray_cache()

        # ANSI escape sequence cache
        self._ansi_fg_cache = {}
        self._ansi_bg_cache = {}
        # Pre-compute cursor position strings
        self._cursor_strings = ['\x1b[%d;1H' % (r + 1) for r in range(rows)]
        
        # Precache ANSI sequences for common colors
        self._precache_ansi()

    def _precache_ansi(self):
        """Pre-generate ANSI escape sequences for frequently used colors."""
        # Common HUD/UI colors
        common_colors = [
            0x000000, 0xffffff, 0xff5a5a, 0x6aa8ff, 0xffd24a, 0x6aff8a,
            0x4ade80, 0x60a5fa, 0xfbbf24, 0xa78bfa, 0x00ff88, 0xffaa00,
            0xff3333, 0xd8d8e0, 0x9ad0ff, 0x7a7a92, 0x0a0a12, 0x040a06,
            0x050508, 0x080a0f, 0x1a1a24, 0x241814, 0x38281c, 0x403020,
        ]
        for color in common_colors:
            r, g, b = (color >> 16) & 255, (color >> 8) & 255, color & 255
            self._ansi_fg_cache[color] = f'\033[38;2;{r};{g};{b}m'
            self._ansi_bg_cache[color] = f'\033[48;2;{r};{g};{b}m'
        self._ansi_reset = '\033[0m'

    def _build_ray_cache(self):
        """Precompute camera basis vectors and per-column cam values for discrete angles."""
        W = self.W
        self._ray_cache = []
        self._cam = [2.0 * x / W - 1.0 for x in range(W)]
        for i in range(RAY_CACHE_STEPS):
            angle = 2.0 * math.pi * i / RAY_CACHE_STEPS
            cs = math.cos(angle)
            sn = math.sin(angle)
            dirX, dirY = cs, sn
            planeX = -sn * C.PLANE_LEN
            planeY = cs * C.PLANE_LEN
            # Precompute plane * cam for each column
            rdx0 = [planeX * c for c in self._cam]
            rdy0 = [planeY * c for c in self._cam]
            self._ray_cache.append((dirX, dirY, planeX, planeY, rdx0, rdy0))

    def _build_shaded_walls(self):
        """Pre-shade all wall textures for all shade levels."""
        levels = C.SHADE_LEVELS
        for t, tex in self.tex.items():
            shaded_levels = []
            for level in range(levels):
                f = level / (levels - 1.0) if level > 0 else 0.0
                if level == 0:
                    shaded_levels.append([[0] * TS for _ in range(TS)])
                elif level == levels - 1:
                    shaded_levels.append(tex)
                else:
                    shaded = []
                    for row in tex:
                        shaded.append([(int(((c >> 16) & 255) * f) << 16 |
                                         (int(((c >> 8) & 255) * f) << 8) |
                                         int((c & 255) * f)) for c in row])
                    shaded_levels.append(shaded)
            self.tex_shaded[t] = shaded_levels
        for t, frames in self.tex_anim.items():
            shaded_frames = []
            for frame in frames:
                shaded_levels = []
                for level in range(levels):
                    f = level / (levels - 1.0) if level > 0 else 0.0
                    if level == 0:
                        shaded_levels.append([[0] * TS for _ in range(TS)])
                    elif level == levels - 1:
                        shaded_levels.append(frame)
                    else:
                        shaded = []
                        for row in frame:
                            shaded.append([(int(((c >> 16) & 255) * f) << 16 |
                                             (int(((c >> 8) & 255) * f) << 8) |
                                             int((c & 255) * f)) for c in row])
                        shaded_levels.append(shaded)
                shaded_frames.append(shaded_levels)
            self.tex_shaded[t] = shaded_frames

    def _build_shaded_sprites(self):
        """Pre-shade all sprite textures for all shade levels (tint=0, dark=0)."""
        levels = C.SHADE_LEVELS
        for name, frames in SPRITES.items():
            if not isinstance(frames, list):
                frames = [frames]
            shaded_frames = []
            for frame in frames:
                shaded_levels = []
                for level in range(levels):
                    f = level / (levels - 1.0) if level > 0 else 0.0
                    if level == 0:
                        shaded_levels.append([[0] * len(frame[0]) for _ in range(len(frame))])
                    elif level == levels - 1:
                        shaded_levels.append(frame)
                    else:
                        shaded = []
                        for row in frame:
                            shaded.append([(int(((c >> 16) & 255) * f) << 16 |
                                             (int(((c >> 8) & 255) * f) << 8) |
                                             int((c & 255) * f)) for c in row])
                        shaded_levels.append(shaded)
                shaded_frames.append(shaded_levels)
            self.sprite_shaded[name] = shaded_frames

    # ------------------------------------------------------------------ #
    # texture baking
    # ------------------------------------------------------------------ #
    @staticmethod
    def _texel(t, x, y, v):
        if t == 1:  # weathered brick
            row = y // 8
            offset = (row & 1) * 8
            if y % 8 == 0 or (x + offset) % 16 == 0:
                return 0x241814
            n = (x * 7 + y * 13 + row * 3) & 3
            base = (0x8a3a2a, 0x7a3226, 0x963f2e, 0x84362a)[n]
            h = ((x * 73856093) ^ (y * 19349663)) & 15
            if h < 2:
                base = 0x5a2a1e
            if y % 8 == 1:
                base = 0xa04a36
            return base
        if t == 2:  # stone blocks
            if y % 16 == 0 or (x + (y // 16) * 8) % 16 == 0:
                return 0x3a3a40
            n = ((x * 73856093) ^ (y * 19349663)) & 7
            base = (0x6a6a72, 0x62626a, 0x727278, 0x5c5c64,
                    0x66666e, 0x6e6e76, 0x585860, 0x70707a)[n]
            if n == 5:
                base = 0x4a4a52
            return base
        if t == 3:  # sci-fi panel with blinking LEDs
            if y % 16 == 0 or x % 16 == 0:
                return 0x16242e
            if 26 <= y <= 34:
                return 0x30d0e0 if v == 0 else 0x1c7f8f
            if 4 <= y <= 8 and x % 4 < 2:
                return 0x0e1620
            if y % 16 == 4 and (x % 16 == 4 or x % 16 == 12):
                return 0x40ff60 if v == 0 else 0x1a5a2a
            return 0x2a4a5a
        if t == 4:  # door with hazard stripes and glowing handle
            if y % 16 == 0 or x % 16 == 0:
                return 0x2a1a10
            if y < 4 or y > 59:
                return 0xffd24a if ((x + y) // 4) & 1 else 0x1a1a1a
            if 26 <= y <= 38 and 42 <= x <= 54:
                return 0xffe066
            return 0x9a6a32 if (x // 8) & 1 else 0x8a5a2a
        if t == 6 or t == 7:  # keycard-locked blast door
            red = t == 6
            edge = 0x2a0a0a if red else 0x0a0a2a
            stripe_a = 0xff4040 if red else 0x4070ff
            face_a = 0x8a2020 if red else 0x2038a0
            face_b = 0x7a1a1a if red else 0x1a2c86
            glow = 0xff9090 if red else 0x90b0ff
            if y % 16 == 0 or x % 16 == 0:
                return edge
            if y < 4 or y > 59:
                return stripe_a if ((x + y) // 4) & 1 else 0x1a1a1a
            if 24 <= y <= 40 and 40 <= x <= 56:
                return glow
            return face_a if (x // 8) & 1 else face_b
        if t == 8:  # lore terminal, green phosphor screen
            if y % 16 == 0 or x % 16 == 0:
                return 0x101820
            if 8 <= x <= 56 and 10 <= y <= 50:
                if 12 <= x <= 52 and 14 <= y <= 46:
                    if (x + y) % 6 < 3:
                        return 0x40ff80 if v == 0 else 0x1a8a4a
                    return 0x0a2a1a
                return 0x2a4a5a
            return 0x1a2a34
        # t == 5: exit switch, pulsing green/red
        if 20 <= x <= 44 and 20 <= y <= 44:
            if (x + y) % 8 < 4:
                return 0x40ff60 if v == 0 else 0xff4040
            return 0x1f9c3a
        if t == 9:  # stairs up
            if y % 8 == 0:
                return 0x4a4a5a
            if x % 8 < 2:
                return 0x6a6a7a
            return 0x3a3a4a
        if t == 10:  # stairs down
            if y % 8 == 0:
                return 0x3a2a2a
            if x % 8 < 2:
                return 0x5a3a3a
            return 0x2a1a1a
        return 0x1a3a1a

    def _build_texture(self, t, v):
        return [[self._texel(t, x, y, v) for x in range(TS)] for y in range(TS)]

    @staticmethod
    def _build_floor_texture():
        tex = []
        for y in range(FTS):
            row = []
            for x in range(FTS):
                if y % 8 == 0 or x % 8 == 0:
                    c = 0x22222a
                elif (x % 8 == 4 and y % 8 == 4):
                    c = 0x8a8a96
                else:
                    n = ((x * 374761393) ^ (y * 668265263)) & 3
                    c = (0x3a3a44, 0x36363f, 0x3e3e49, 0x33333c)[n]
                row.append(c)
            tex.append(row)
        return tex

    @staticmethod
    def _build_ceil_texture():
        tex = []
        for y in range(FTS):
            row = []
            for x in range(FTS):
                if x % 8 == 0:
                    c = 0x2a2a36
                elif 24 <= y <= 27:
                    c = 0xffd24a if ((x + y) // 4) & 1 else 0x1a1a1a
                elif 12 <= x <= 20 and 10 <= y <= 16:
                    c = 0x60e0ff
                else:
                    c = 0x1e1e28
                row.append(c)
            tex.append(row)
        return tex

    def _build_shaded(self, tex):
        levels = C.SHADE_LEVELS
        out = []
        for level in range(levels):
            f = level / (levels - 1.0)
            table = []
            for row in tex:
                table.append([(int(((c >> 16) & 255) * f) << 16 |
                               (int(((c >> 8) & 255) * f) << 8) |
                               int((c & 255) * f)) for c in row])
            out.append(table)
        return out

    # ------------------------------------------------------------------ #
    # shading helpers
    # ------------------------------------------------------------------ #
    def shade(self, color, level):
        if level <= 0:
            return 0
        if level >= C.SHADE_LEVELS - 1:
            return color
        key = (color, level)
        v = self._shade_cache.get(key)
        if v is None:
            f = level / (C.SHADE_LEVELS - 1.0)
            r = int(((color >> 16) & 255) * f)
            g = int(((color >> 8) & 255) * f)
            b = int((color & 255) * f)
            v = (r << 16) | (g << 8) | b
            self._shade_cache[key] = v
        return v

    def _sprite_color(self, color, level, tint, dark):
        key = (color, level, tint, dark)
        v = self._shade_cache.get(key)
        if v is None:
            f = level / (C.SHADE_LEVELS - 1.0)
            r = ((color >> 16) & 255) * f
            g = ((color >> 8) & 255) * f
            b = (color & 255) * f
            if tint > 0.0:
                r += (255 - r) * tint
                g += (255 - g) * tint
                b += (255 - b) * tint
            if dark > 0.0:
                r *= 1.0 - dark
                g *= 1.0 - dark
                b *= 1.0 - dark
            v = (int(r) << 16) | (int(g) << 8) | int(b)
            self._shade_cache[key] = v
        return v

    # ------------------------------------------------------------------ #
    # frame
    # ------------------------------------------------------------------ #
    def render(self, game):
        if game.state == 'intermission':
            # For intermission, just render a dimmed background with the tally
            self._floor_ceiling(game)
            self._walls(game)
            self._sprites(game)
            self._weapon(game)
            cells = self._cells()
            self._dim(cells, 0.5)
            self._intermission(game, cells)
            return self.serialize(cells)

        if game.state == 'character_select':
            cells = self._cells()
            self._dim(cells, 0.5)
            self._character_select(game, cells)
            return self.serialize(cells)

        if game.state == 'difficulty_select':
            cells = self._cells()
            self._dim(cells, 0.5)
            self._difficulty_select(game, cells)
            return self.serialize(cells)

        self._floor_ceiling(game)
        self._walls(game)
        self._sprites(game)
        self._draw_damage_numbers(game)
        self._weapon(game)
        cells = self._cells()
        if game.state == 'difficulty_select':
            self._dim(cells, 0.5)
            self._difficulty_select(game, cells)
            return self.serialize(cells)
        if game.state in ('title', 'briefing'):
            self._dim(cells, 0.45)
            if game.state == 'title':
                self._title(game, cells)
            else:
                self._briefing(game, cells)
            return self.serialize(cells)
        if game.flash > 0.0:
            self._apply_flash(cells, min(0.55, game.flash * 1.6))
        if game.minimap:
            self._minimap(game, cells)
        if game.automap:
            self._automap(game, cells)
        self._hud(game, cells)
        if game.log and game.log_t > 0.0:
            self._logbox(game, cells)
        if game.state in ('dead', 'win'):
            self._overlay(game, cells)
        return self.serialize(cells)

    def _floor_ceiling(self, game):
        W, H = self.W, self.H
        pix = self.pix
        p = game.player
        maxd = C.MAX_DIST
        levels = C.SHADE_LEVELS - 1
        floor_shaded = self.floor_shaded
        ceil_shaded = self.ceil_shaded

        # Use ray cache for floor/ceiling edge rays
        angle = p.angle
        if angle < 0:
            angle += 2.0 * math.pi
        idx = int(angle * RAY_CACHE_STEPS / (2.0 * math.pi)) & (RAY_CACHE_STEPS - 1)
        dirX, dirY, planeX, planeY, rdx0_arr, rdy0_arr = self._ray_cache[idx]
        # Edge rays are at cam=-1 (x=0) and cam=1 (x=W-1)
        rdx0, rdy0 = dirX + rdx0_arr[0], dirY + rdy0_arr[0]
        rdx1, rdy1 = dirX + rdx0_arr[-1], dirY + rdy0_arr[-1]

        half = H // 2

        for y in range(half + 1, H):
            rowDist = (0.5 * H) / (y - half)
            if rowDist > maxd:
                rowDist = maxd
            stepX = rowDist * (rdx1 - rdx0) / W
            stepY = rowDist * (rdy1 - rdy0) / W
            fx = p.x + rowDist * rdx0
            fy = p.y + rowDist * rdy0
            level = int((1.0 - rowDist / maxd) * levels)
            fs = floor_shaded[level]
            cs = ceil_shaded[level]
            row = pix[y]
            crow = pix[H - 1 - y]
            for x in range(W):
                tx = int(fx) & FTS_MASK
                ty = int(fy) & FTS_MASK
                row[x] = fs[ty][tx]
                crow[x] = cs[ty][tx]
                fx += stepX
                fy += stepY

    def _walls(self, game):
        W, H = self.W, self.H
        pix, zbuf, grid = self.pix, self.zbuf, self.grid
        p = game.player
        maxd = C.MAX_DIST
        levels = C.SHADE_LEVELS - 1
        tex_shaded = self.tex_shaded
        tex_anim = self.tex_anim
        anim_frame = int(game.time * 3.0) & 1
        gh = len(grid)
        gw = len(grid[0])

        # Use ray cache: find closest precomputed angle
        angle = p.angle
        if angle < 0:
            angle += 2.0 * math.pi
        idx = int(angle * RAY_CACHE_STEPS / (2.0 * math.pi)) & (RAY_CACHE_STEPS - 1)
        dirX, dirY, planeX, planeY, rdx0, rdy0 = self._ray_cache[idx]

        for x in range(W):
            rdx = dirX + rdx0[x]
            rdy = dirY + rdy0[x]
            mx = int(p.x)
            my = int(p.y)
            ddx = abs(1.0 / rdx) if rdx != 0.0 else 1e30
            ddy = abs(1.0 / rdy) if rdy != 0.0 else 1e30
            sx = -1 if rdx < 0.0 else 1
            sy = -1 if rdy < 0.0 else 1
            sideX = (p.x - mx) if rdx < 0.0 else (mx + 1.0 - p.x)
            sideY = (p.y - my) if rdy < 0.0 else (my + 1.0 - p.y)
            sdistX = ddx * sideX
            sdistY = ddy * sideY
            side = 0
            tile = 0
            for _ in range(MAX_DDA_STEPS):
                if sdistX < sdistY:
                    sdistX += ddx
                    mx += sx
                    side = 0
                else:
                    sdistY += ddy
                    my += sy
                    side = 1
                if 0 <= mx < gw and 0 <= my < gh:
                    tile = grid[my][mx]
                else:
                    tile = 1
                if tile:
                    break

            if side == 0:
                dist = (mx - p.x + (1 - sx) * 0.5) / rdx
            else:
                dist = (my - p.y + (1 - sy) * 0.5) / rdy
            if dist < 0.05:
                dist = 0.05
            zbuf[x] = dist

            if side == 0:
                wallX = p.y + dist * rdy
            else:
                wallX = p.x + dist * rdx
            wallX -= math.floor(wallX)
            tx = int(wallX * TS) & TS_MASK
            if (side == 0 and rdx > 0.0) or (side == 1 and rdy < 0.0):
                tx = TS_MASK - tx

            lineH = H / dist
            drawStart = H * 0.5 - lineH * 0.5
            drawEnd = drawStart + lineH
            y0 = int(drawStart)
            if y0 < 0:
                y0 = 0
            y1 = int(drawEnd)
            if y1 > H:
                y1 = H

            orient = 0.72 if side == 1 else 1.0
            f = 1.0 - dist / maxd
            if f < 0.0:
                f = 0.0
            level = int(f * orient * levels)
            if level < 0:
                level = 0
            elif level >= C.SHADE_LEVELS:
                level = C.SHADE_LEVELS - 1

            # Get pre-shaded texture
            anim = tex_anim.get(tile)
            if anim is not None:
                shaded_tex = self.tex_shaded[tile][anim_frame][level]
            else:
                shaded_tex = self.tex_shaded.get(tile)
                if shaded_tex is None:
                    continue
                shaded_tex = shaded_tex[level]

            step = TS / lineH
            texPos = (y0 - drawStart) * step
            for y in range(y0, y1):
                ty = int(texPos) & TS_MASK
                pix[y][x] = shaded_tex[ty][tx]
                texPos += step

    # ------------------------------------------------------------------ #
    # sprites
    # ------------------------------------------------------------------ #
    def _sprites(self, game):
        p = game.player
        # Use cached camera basis from ray cache
        angle = p.angle
        if angle < 0:
            angle += 2.0 * math.pi
        idx = int(angle * RAY_CACHE_STEPS / (2.0 * math.pi)) & (RAY_CACHE_STEPS - 1)
        dirX, dirY, planeX, planeY, _, _ = self._ray_cache[idx]
        invDet = 1.0 / (planeX * dirY - dirX * planeY)
        W, H = self.W, self.H

        draw = []
        for e in game.enemies:
            draw.append(e)
        for it in game.items:
            if isinstance(it, GiftBox):
                draw.append(it)
            elif not it.taken:
                draw.append(it)
        for b in game.barrels:
            if b.alive:
                draw.append(b)
        for f in game.fireballs:
            draw.append(f)
        for pr in getattr(game, 'props', []):
            draw.append(pr)

        draw.sort(key=lambda o: (o.x - p.x) ** 2 + (o.y - p.y) ** 2, reverse=True)

        for obj in draw:
            sx = obj.x - p.x
            sy = obj.y - p.y
            tX = invDet * (dirY * sx - dirX * sy)
            tY = invDet * (-planeY * sx + planeX * sy)
            if tY < 0.22:
                continue
            screenX = int((W * 0.5) * (1.0 + tX / tY))
            level = int(max(0.0, 1.0 - tY / C.MAX_DIST) * (C.SHADE_LEVELS - 1))
            self._draw_object(obj, screenX, tY, level, W, H)

    def _select_sprite(self, obj):
        """Return (texture, scale, vMove, tint, dark)."""
        kind = getattr(obj, 'kind', None)
        state = getattr(obj, 'state', None)

        if kind in ('grunt', 'caster', 'imp', 'demon'):
            if state == 'dying':
                idx = min(3, int(obj.death_t / 0.7 * 4))
                return SPRITES[kind + '_death'][idx], 1.0, 0.5, 0.0, 0.0, kind + '_death', idx
            if state == 'dead':
                return SPRITES[kind + '_death'][3], 1.0, 0.5, 0.0, 0.15, kind + '_death', 3
            if state == 'attack':
                return SPRITES[kind + '_attack'][0], 1.0, 0.5, 0.0, 0.0, kind + '_attack', 0
            if obj.hurt > 0.0:
                return SPRITES[kind + '_pain'][0], 1.0, 0.5, 0.0, 0.0, kind + '_pain', 0
            frames = SPRITES[kind]
            return frames[int(obj.anim * 5.0) % 2], 1.0, 0.5, 0.0, 0.0, kind, int(obj.anim * 5.0) % 2

        if kind in ('health', 'ammo', 'armor'):
            frames = SPRITES[kind]
            idx = int(obj.anim * 4.0) % 2
            return frames[idx], 0.55, 0.5, 0.0, 0.0, kind, idx

        if kind in ('keycard_r', 'keycard_b'):
            frames = SPRITES[kind]
            idx = int(obj.anim * 3.0) % 2
            return frames[idx], 0.5, 0.42, 0.0, 0.0, kind, idx

        if kind == 'barrel' or (kind is None and hasattr(obj, 'hp')):
            frames = SPRITES['barrel']
            idx = int(obj.anim * 4.0) % 2
            return frames[idx], 0.8, 0.5, 0.0, 0.0, 'barrel', idx

        if hasattr(obj, 'vx'):
            # Check if it's an imp fireball
            if kind == 'imp_fireball' or (hasattr(obj, 'radius') and obj.radius == 0.2):
                frames = SPRITES.get('imp_fireball', SPRITES['fireball'])
                idx = int(obj.anim * 12.0) % 2
                return frames[idx], 0.5, 0.15, 0.3, 0.0, 'imp_fireball', idx
            frames = SPRITES['fireball']
            idx = int(obj.anim * 12.0) % 2
            return frames[idx], 0.5, 0.15, 0.3, 0.0, 'fireball', idx

        if kind in ('torch', 'pillar', 'puddle', 'skulls'):
            frames = SPRITES[kind]
            scale = {'torch': 0.9, 'pillar': 1.0, 'puddle': 0.5, 'skulls': 0.45}[kind]
            idx = int(obj.anim * 6.0) % len(frames)
            return frames[idx], scale, 0.5, 0.0, 0.0, kind, idx

        if kind == 'boss':
            frames = SPRITES['boss']
            idx = int(obj.anim * 2.0) % 2
            # Boss has phase-based appearance
            if hasattr(obj, 'phase') and obj.phase >= 2:
                return frames[idx], 2.0, 0.5, 0.2, 0.0, 'boss', idx
            return frames[idx], 1.8, 0.5, 0.0, 0.0, 'boss', idx

        if kind == 'christmas_tree':
            frames = SPRITES['christmas_tree']
            idx = int(obj.anim * 1.0) % 2
            return frames[idx], 1.5, 0.5, 0.0, 0.0, 'christmas_tree', idx

        if kind == 'gift_box':
            frames = SPRITES['gift_box']
            idx = int(obj.anim * 1.0) % len(frames)
            return frames[idx], 0.6, 0.4, 0.0, 0.0, 'gift_box', idx

        return None

    def _draw_object(self, obj, screenX, tY, level, W, H):
        sel = self._select_sprite(obj)
        if sel is None:
            return
        tex, scale, vMove, tint, dark, sprite_name, frame_idx = sel
        tw, th = sprite_size(tex)
        h = int(int(H / tY) * scale)
        if h < 2:
            return
        w = int(h * tw / th * 2.0)
        if w < 1:
            return

        vMoveScreen = int(vMove * H / tY)
        y0 = int(H * 0.5 + vMoveScreen - h)
        x0 = screenX - w // 2
        x1 = x0 + w
        y1 = y0 + h

        # Use pre-shaded sprite texture for common case (tint=0, dark=0)
        if tint == 0.0 and dark == 0.0:
            shaded_frames = self.sprite_shaded.get(sprite_name)
            if shaded_frames is not None:
                stex = shaded_frames[frame_idx][level]
            else:
                stex = []
                for row in tex:
                    stex.append([self._sprite_color(c, level, tint, dark) if c else 0
                                 for c in row])
        else:
            stex = []
            for row in tex:
                stex.append([self._sprite_color(c, level, tint, dark) if c else 0
                             for c in row])

        zbuf = self.zbuf
        pix = self.pix
        ya = y0 if y0 > 0 else 0
        yb = y1 if y1 < H else H
        for stripe in range(x0, x1):
            if stripe < 0 or stripe >= W:
                continue
            if tY >= zbuf[stripe]:
                continue
            tx = int((stripe - x0) * tw / w)
            if tx < 0 or tx >= tw:
                continue
            for y in range(ya, yb):
                ty = int((y - y0) * th / h)
                c = stex[ty][tx]
                if c:
                    pix[y][stripe] = c

    # ------------------------------------------------------------------ #
    # damage numbers
    # ------------------------------------------------------------------ #
    def _draw_damage_numbers(self, game):
        W, H = self.W, self.H
        pix = self.pix
        p = game.player
        
        # Use cached camera basis from ray cache
        angle = p.angle
        if angle < 0:
            angle += 2.0 * math.pi
        idx = int(angle * RAY_CACHE_STEPS / (2.0 * math.pi)) & (RAY_CACHE_STEPS - 1)
        dirX, dirY, planeX, planeY, _, _ = self._ray_cache[idx]
        invDet = 1.0 / (planeX * dirY - dirX * planeY)
        
        for dn in game.damage_numbers:
            sx = dn.x - p.x
            sy = dn.y - p.y
            tX = invDet * (dirY * sx - dirX * sy)
            tY = invDet * (-planeY * sx + planeX * sy)
            if tY < 0.3:
                continue
            screenX = int((W * 0.5) * (1.0 + tX / tY))
            level = int(max(0.0, 1.0 - tY / C.MAX_DIST) * (C.SHADE_LEVELS - 1))
            
            # Render the number as text
            text = str(dn.value)
            alpha = dn.get_alpha()
            color = dn.color
            # Apply alpha to color
            r = int(((color >> 16) & 255) * alpha)
            g = int(((color >> 8) & 255) * alpha)
            b = int((color & 255) * alpha)
            faded_color = (r << 16) | (g << 8) | b
            
            # Simple text rendering - each digit is 5x7 pixels
            char_w, char_h = 5, 7
            total_w = len(text) * char_w
            start_x = screenX - total_w // 2
            # Position above the enemy
            y_pos = int(H * 0.5 - int(H / tY) * 0.5) - char_h - 2
            
            for i, ch in enumerate(text):
                digit = int(ch)
                # Simple 5x7 font patterns for digits 0-9
                patterns = {
                    0: [0b11110, 0b10001, 0b10011, 0b10101, 0b11001, 0b10001, 0b11110],
                    1: [0b00010, 0b00110, 0b00010, 0b00010, 0b00010, 0b00010, 0b00111],
                    2: [0b11110, 0b00001, 0b00001, 0b11110, 0b10000, 0b10000, 0b11111],
                    3: [0b11110, 0b00001, 0b00001, 0b01110, 0b00001, 0b00001, 0b11110],
                    4: [0b10010, 0b10010, 0b10010, 0b11111, 0b00010, 0b00010, 0b00010],
                    5: [0b11111, 0b10000, 0b10000, 0b11110, 0b00001, 0b00001, 0b11110],
                    6: [0b01110, 0b10000, 0b10000, 0b11110, 0b10001, 0b10001, 0b01110],
                    7: [0b11111, 0b00001, 0b00010, 0b00100, 0b01000, 0b01000, 0b01000],
                    8: [0b01110, 0b10001, 0b10001, 0b01110, 0b10001, 0b10001, 0b01110],
                    9: [0b01110, 0b10001, 0b10001, 0b01111, 0b00001, 0b00010, 0b01100],
                }
                pattern = patterns.get(digit, patterns[0])
                for row_idx, row_bits in enumerate(pattern):
                    for col_idx in range(5):
                        if row_bits & (1 << (4 - col_idx)):
                            x = start_x + i * char_w + col_idx
                            y = y_pos + row_idx
                            if 0 <= x < W and 0 <= y < H:
                                pix[y][x] = faded_color

    # ------------------------------------------------------------------ #
    # weapon
    # ------------------------------------------------------------------ #
    def _weapon(self, game):
        W, H = self.W, self.H
        p = game.player
        weapon_name = getattr(p, 'weapon', 'pistol')
        weapon_sprites = {
            'pistol': 'weapon_pistol',
            'shotgun': 'weapon_shotgun',
            'chaingun': 'weapon_chaingun',
        }
        tex_key = weapon_sprites.get(weapon_name, 'weapon_pistol')
        tex = SPRITES[tex_key][0] if isinstance(SPRITES.get(tex_key), list) else SPRITES[tex_key]
        th = len(tex)
        tw = len(tex[0])
        bob = int(math.sin(game.walk) * 3.0)
        recoil = int(game.recoil * 14.0)
        x0 = W // 2 - tw // 2
        y0 = H - th + bob + recoil
        pix = self.pix
        for yy in range(th):
            y = y0 + yy
            if y < 0 or y >= H:
                continue
            row = tex[yy]
            for xx in range(tw):
                c = row[xx]
                if c:
                    x = x0 + xx
                    if 0 <= x < W:
                        pix[y][x] = c

        if game.muzzle > 0.0:
            f = game.muzzle / 0.07
            cx = W // 2
            cy = y0 + 2
            R = int(7 + 11 * f)
            R2 = R * R
            for yy in range(cy - R, cy + R + 1):
                if yy < 0 or yy >= H:
                    continue
                for xx in range(cx - R, cx + R + 1):
                    if xx < 0 or xx >= W:
                        continue
                    dx = xx - cx
                    dy = yy - cy
                    d2 = dx * dx + dy * dy
                    if d2 > R2:
                        continue
                    a = 1.0 - math.sqrt(d2) / R
                    if a <= 0.0:
                        continue
                    if d2 < R2 * 0.12:
                        fc = 0xffffff
                    elif d2 < R2 * 0.45:
                        fc = 0xffe066
                    else:
                        fc = 0xff8a20
                    base = pix[yy][xx]
                    r = int(((base >> 16) & 255) * (1 - a) + ((fc >> 16) & 255) * a)
                    g = int(((base >> 8) & 255) * (1 - a) + ((fc >> 8) & 255) * a)
                    b = int((base & 255) * (1 - a) + (fc & 255) * a)
                    pix[yy][xx] = (r << 16) | (g << 8) | b

    # ------------------------------------------------------------------ #
    # cell grid + overlays
    # ------------------------------------------------------------------ #
    def _cells(self):
        cells = []
        pix = self.pix
        W = self.W
        for r in range(self.rows):
            top = pix[2 * r]
            bot = pix[2 * r + 1]
            cells.append([('▀', top[x], bot[x]) for x in range(W)])
        return cells

    @staticmethod
    def _apply_flash(cells, amount):
        for row in cells:
            for i, (ch, fg, bg) in enumerate(row):
                r = int(((fg >> 16) & 255) * (1 - amount) + 255 * amount)
                g = int(((fg >> 8) & 255) * (1 - amount))
                b = int((fg & 255) * (1 - amount))
                nfg = (r << 16) | (g << 8) | b
                r = int(((bg >> 16) & 255) * (1 - amount) + 255 * amount)
                g = int(((bg >> 8) & 255) * (1 - amount))
                b = int((bg & 255) * (1 - amount))
                nbg = (r << 16) | (g << 8) | b
                row[i] = (ch, nfg, nbg)

    @staticmethod
    def _put(cells, row, col, text, fg, bg):
        if row < 0 or row >= len(cells):
            return
        line = cells[row]
        n = len(line)
        for i, ch in enumerate(text):
            c = col + i
            if 0 <= c < n:
                line[c] = (ch, fg, bg)

    def _minimap(self, game, cells):
        rows, W = self.rows, self.cols
        size = min(21, rows - 4, W - 4)
        if size % 2 == 0:
            size -= 1
        if size < 9:
            return
        half = size // 2
        p = game.player
        px, py = int(p.x), int(p.y)
        ox, oy = 1, 1
        bg = 0x08080e
        grid = self.grid
        gh, gw = len(grid), len(grid[0])
        seen = getattr(game, 'seen', None)

        # panel backdrop
        for j in range(-1, size + 1):
            r = oy + j
            if not (0 <= r < rows):
                continue
            for i in range(-1, size + 1):
                c = ox + i
                if 0 <= c < W:
                    cells[r][c] = (' ', 0, bg)

        # explored terrain
        for j in range(size):
            for i in range(size):
                mx = px - half + i
                my = py - half + j
                ch, fg = ' ', 0x1c1c24
                if 0 <= my < gh and 0 <= mx < gw:
                    if seen is None or (0 <= my < len(seen) and 0 <= mx < len(seen[0]) and seen[my][mx]):
                        t = grid[my][mx]
                        if t == 0:
                            ch, fg = '\u00b7', 0x3a3a4c
                        elif t == 4:
                            ch, fg = '+', C.COL_DOOR
                        elif t == 6:
                            ch, fg = '6', 0xff4040
                        elif t == 7:
                            ch, fg = '7', 0x4070ff
                        elif t == 8:
                            ch, fg = 'L', 0x40e0d0
                        elif t == 5:
                            ch, fg = 'E', C.COL_EXIT
                        else:
                            ch, fg = '#', 0x7a7a92
                cells[oy + j][ox + i] = (ch, fg, bg)

        # field-of-view cone
        for spread in (-0.45, 0.0, 0.45):
            a = p.angle + spread
            rdx, rdy = math.cos(a), math.sin(a)
            for step in range(1, 7):
                fx, fy = p.x + rdx * step, p.y + rdy * step
                gx, gy = int(fx), int(fy)
                i = gx - px + half
                j = gy - py + half
                if not (0 <= i < size and 0 <= j < size):
                    break
                if not (0 <= gx < gw and 0 <= gy < gh):
                    break
                if seen is None or (0 <= gy < len(seen) and 0 <= gx < len(seen[0]) and seen[gy][gx]):
                    cells[oy + j][ox + i] = ('\u00b7', 0x2a5a8a, bg)
                if grid[gy][gx] != 0:
                    break

        # entities
        for e in game.enemies:
            if e.state == 'dead':
                continue
            i = int(e.x) - px + half
            j = int(e.y) - py + half
            if 0 <= i < size and 0 <= j < size:
                if seen is None or (0 <= int(e.y) < len(seen) and 0 <= int(e.x) < len(seen[0]) and seen[int(e.y)][int(e.x)]):
                    col = 0xff4040 if e.kind == 'grunt' else 0xc060ff
                    cells[oy + j][ox + i] = ('e', col, bg)
        for b in game.barrels:
            if not b.alive:
                continue
            i = int(b.x) - px + half
            j = int(b.y) - py + half
            if 0 <= i < size and 0 <= j < size:
                if seen is None or (0 <= int(b.y) < len(seen) and 0 <= int(b.x) < len(seen[0]) and seen[int(b.y)][int(b.x)]):
                    cells[oy + j][ox + i] = ('o', 0xff8a20, bg)
        for it in game.items:
            if isinstance(it, GiftBox):
                continue
            if it.taken:
                continue
            i = int(it.x) - px + half
            j = int(it.y) - py + half
            if 0 <= i < size and 0 <= j < size:
                if seen is None or (0 <= int(it.y) < len(seen) and 0 <= int(it.x) < len(seen[0]) and seen[int(it.y)][int(it.x)]):
                    if it.kind == 'keycard_r':
                        cells[oy + j][ox + i] = ('R', 0xff5a5a, bg)
                    elif it.kind == 'keycard_b':
                        cells[oy + j][ox + i] = ('B', 0x5a80ff, bg)
                    else:
                        cells[oy + j][ox + i] = ('*', 0x60e0ff, bg)
        for pr in getattr(game, 'props', []):
            i = int(pr.x) - px + half
            j = int(pr.y) - py + half
            if not (0 <= i < size and 0 <= j < size):
                continue
            if seen is not None:
                if not (0 <= int(pr.y) < len(seen) and 0 <= int(pr.x) < len(seen[0]) and seen[int(pr.y)][int(pr.x)]):
                    continue
            if pr.kind == 'pillar':
                cells[oy + j][ox + i] = ('P', 0x8a8aa0, bg)
            elif pr.kind == 'torch':
                cells[oy + j][ox + i] = ('t', 0xffb060, bg)
            elif pr.kind == 'skulls':
                cells[oy + j][ox + i] = ('s', 0xb0a890, bg)

        # player + facing
        char_cls = p.char_class
        cells[oy + half][ox + half] = (char_cls['automap_char'], char_cls['automap_color'], bg)
        fi = half + int(round(math.cos(p.angle)))
        fj = half + int(round(math.sin(p.angle)))
        if 0 <= fi < size and 0 <= fj < size:
            cells[oy + fj][ox + fi] = ('+', 0xffffff, bg)

        # frame
        for i in range(size + 2):
            c = ox - 1 + i
            if not (0 <= c < W):
                continue
            if oy - 1 >= 0:
                cells[oy - 1][c] = ('\u2500', 0x505068, bg)
            if oy + size < rows:
                cells[oy + size][c] = ('\u2500', 0x505068, bg)
        for j in range(size):
            r = oy + j
            if not (0 <= r < rows):
                continue
            if ox - 1 >= 0:
                cells[r][ox - 1] = ('\u2502', 0x505068, bg)
            if ox + size < W:
                cells[r][ox + size] = ('\u2502', 0x505068, bg)
        if oy - 1 >= 0:
            for c, ch in ((ox - 1, '\u250c'), (ox + size, '\u2510')):
                if 0 <= c < W:
                    cells[oy - 1][c] = (ch, 0x505068, bg)
            for c, ch in ((ox - 1, '\u2514'), (ox + size, '\u2518')):
                if 0 <= c < W and oy + size < rows:
                    cells[oy + size][c] = (ch, 0x505068, bg)

        # header
        head = 'MAP %d,%d' % (px, py)
        if oy - 1 >= 0:
            start = ox + max(0, (size - len(head)) // 2)
            self._put(cells, oy - 1, start, head, 0x40e0d0, bg)

    @staticmethod
    def _dim(cells, amount):
        for row in cells:
            for i, (ch, fg, bg) in enumerate(row):
                r = int(((fg >> 16) & 255) * (1 - amount))
                g = int(((fg >> 8) & 255) * (1 - amount))
                b = int((fg & 255) * (1 - amount))
                nfg = (r << 16) | (g << 8) | b
                r = int(((bg >> 16) & 255) * (1 - amount))
                g = int(((bg >> 8) & 255) * (1 - amount))
                b = int((bg & 255) * (1 - amount))
                row[i] = (ch, nfg, (r << 16) | (g << 8) | b)

    def _panel(self, cells, lines, border=0x30d0e0, bg=0x06060c, pad=2, return_bounds=False):
        W, rows = self.cols, self.rows
        inner = max([len(t) for t, _ in lines] or [0])
        width = min(W - 2, inner + pad * 2)
        height = len(lines) + 2
        top = (rows - height) // 2
        if top < 0:
            top = 0
        if top + height > rows:
            top = max(0, rows - height)
        left = max(0, (W - width) // 2)
        for r in range(top, top + height):
            if not (0 <= r < rows):
                continue
            for c in range(left, left + width):
                if 0 <= c < W:
                    cells[r][c] = (' ', 0, bg)
        for c in range(left, left + width):
            if not (0 <= c < W):
                continue
            if top < rows:
                cells[top][c] = ('─' if 0 < c - left < width - 1 else '┌',
                                 border, bg)
            if top + height - 1 < rows:
                cells[top + height - 1][c] = (
                    '─' if 0 < c - left < width - 1 else '└', border, bg)
        for r in range(top + 1, top + height - 1):
            if not (0 <= r < rows):
                continue
            if left < W:
                cells[r][left] = ('│', border, bg)
            if left + width - 1 < W:
                cells[r][left + width - 1] = ('│', border, bg)
        for j, (text, color) in enumerate(lines):
            r = top + 1 + j
            if 0 <= r < rows:
                self._put(cells, r, left + (width - len(text)) // 2, text, color, bg)
        if return_bounds:
            return top, left, width, height

    def _title(self, game, cells):
        lines = [(TITLE, 0x40e0d0), ('', 0), (TITLE_SUB, 0xff4040), ('', 0)]
        lines += [(t, 0xd8d8e0) for t in TITLE_LINES]
        lines += [('', 0), (TITLE_TAG, 0x6a8aa0), ('', 0),
                  ('PRESS ENTER TO BEGIN', 0xffe066)]
        self._panel(cells, lines, border=0x40e0d0)

    def _briefing(self, game, cells):
        lines = [('MISSION BRIEFING', 0x40e0d0), ('', 0)]
        lines += [(t, 0xd8d8e0) for t in BRIEFING_LINES]
        lines += [('', 0), (BRIEFING_WARN, 0xff8a20), ('', 0),
                  ('WASD move   ARROWS / Q E turn   F use', 0x9ad0ff),
                  ('M minimap   TAB automap   R restart   ESC quit', 0x9ad0ff),
                  ('', 0), ('PRESS ENTER TO DEPLOY', 0xffe066)]
        self._panel(cells, lines, border=0xffd24a)

    def _character_select(self, game, cells):
        idx = game.char_select_idx
        order = game.char_select_order
        cls = CHARACTER_CLASSES[order[idx]]
        
        # Spinning animation for selected character
        t = game.time * 2.0  # rotation speed
        spin_frames = ['|', '/', '-', '\\', '|', '/', '-', '\\']
        frame_idx = int(t * 4) % len(spin_frames)
        spin_char = spin_frames[frame_idx]
        
        # Portrait sprite mapping
        portrait_sprites = {
            'marine': 'portrait_marine',
            'scout': 'portrait_scout',
            'heavy': 'portrait_heavy',
            'tech': 'portrait_tech',
        }
        
        sprite_name = portrait_sprites.get(order[idx], 'portrait_marine')
        tex = SPRITES.get(sprite_name, [None])[0]
        
        lines = [
            ('SELECT YOUR CLASS', cls['color']),
            ('', 0),
            (cls['name'], cls['color']),
            ('', 0),
        ]
        
        # Add placeholder lines for portrait (will be rendered as sprite)
        # We need ~14 lines for the portrait (28px tall / 2 = 14 half-blocks)
        for _ in range(14):
            lines.append(('', cls['automap_color']))
        
        lines += [
            ('', 0),
            (cls['description'], 0xd8d8e0),
            ('', 0),
            ('HEALTH     %d' % cls['health'], 0xd8d8e0),
            ('ARMOUR     %d' % cls['armor'], 0xd8d8e0),
            ('SPEED      %.0f%%' % (cls['move_speed_mult'] * 100), 0xd8d8e0),
            ('START WPN  %s' % cls['start_weapon'].upper(), 0xd8d8e0),
            ('START AMMO %s' % ', '.join('%s:%d' % (k, v) for k, v in cls['start_ammo'].items()), 0xd8d8e0),
            ('', 0),
        ]
        # Show all options with highlight
        for i, cid in enumerate(order):
            c = CHARACTER_CLASSES[cid]
            prefix = '> ' if i == idx else '  '
            color = c['color'] if i == idx else 0x7a7a92
            lines.append(('%s%s' % (prefix, c['name']), color))
        lines += [('', 0),
                  ('W/S or UP/DOWN to select', 0x9ad0ff),
                  ('ENTER to confirm', 0xffe066),
                  ('ESC to quit', 0x9ad0ff)]
        
        # Render panel first to get position
        panel_top, panel_left, panel_w, panel_h = self._panel(cells, lines, border=cls['color'], bg=0x040a06, return_bounds=True)
        
        # Now render the portrait sprite centered in the panel area
        if tex:
            self._draw_portrait_sprite(cells, tex, panel_top, panel_left, panel_w, panel_h, cls['automap_color'])
        
        # Draw spinning indicator on top of portrait (inside portrait area)
        spin_display = spin_char + cls['automap_char'] + spin_char
        spin_y = panel_top + 6  # Inside portrait area (after title + name + 2 empty lines)
        spin_x = panel_left + panel_w // 2 - len(spin_display) // 2
        for i, ch in enumerate(spin_display):
            if 0 <= spin_y < self.rows and 0 <= spin_x + i < self.cols:
                cells[spin_y][spin_x + i] = (ch, cls['color'], 0x040a06)

    def _difficulty_select(self, game, cells):
        from .config import DIFFICULTY_NAMES, CHARACTER_CLASSES
        idx = game.difficulty_select_idx
        name = DIFFICULTY_NAMES[idx]
        
        lines = [
            ('SELECT DIFFICULTY', 0xffd24a),
            ('', 0),
            (name, 0xffd24a),
            ('', 0),
        ]
        
        # Difficulty descriptions
        descs = {
            0: "Extra ammo, weak enemies. For beginners.",
            1: "Standard experience. Balanced challenge.",
            2: "Less ammo, tougher, faster enemies. Hardcore.",
        }
        lines.append((descs.get(idx, ''), 0x9ad0ff))
        lines.append(('', 0))
        
        # Show stat multipliers
        from . import config as C
        lines += [
            ('ENEMY HP   %.0f%%' % (C.DIFFICULTY_ENEMY_HP_MULT[idx] * 100), 0xd8d8e0),
            ('ENEMY DMG  %.0f%%' % (C.DIFFICULTY_ENEMY_DMG_MULT[idx] * 100), 0xd8d8e0),
            ('ENEMY SPD  %.0f%%' % (C.DIFFICULTY_ENEMY_SPEED_MULT[idx] * 100), 0xd8d8e0),
            ('AMMO MULT  %.2fx' % C.DIFFICULTY_AMMO_MULT[idx], 0xd8d8e0),
            ('', 0),
        ]
        
        # Show all options with highlight
        for i, dname in enumerate(DIFFICULTY_NAMES):
            prefix = '> ' if i == idx else '  '
            color = 0xffd24a if i == idx else 0x7a7a92
            lines.append(('%s%s' % (prefix, dname), color))
        
        lines += [
            ('', 0),
            ('W/S or UP/DOWN to select', 0x9ad0ff),
            ('ENTER to confirm', 0xffe066),
            ('ESC to quit', 0x9ad0ff),
        ]
        
        self._panel(cells, lines, border=0xffd24a, bg=0x040a06)

    def _draw_portrait_sprite(self, cells, tex, panel_top, panel_left, panel_w, panel_h, border_color):
        """Draw a portrait sprite into the panel area using half-block rendering."""
        if not tex:
            return
        th = len(tex)
        tw = len(tex[0]) if th > 0 else 0
        if tw == 0 or th == 0:
            return
        
        # Scale to fit in portrait area (leave room for title and stats)
        portrait_top = panel_top + 4
        portrait_bottom = panel_top + 17  # ~14 lines for portrait
        portrait_left = panel_left + 4
        portrait_right = panel_left + panel_w - 4
        
        max_h = portrait_bottom - portrait_top
        max_w = portrait_right - portrait_left
        
        # Calculate scale to fit
        scale_h = max_h / (th / 2.0)  # half-blocks
        scale_w = max_w / tw
        scale = min(scale_h, scale_w) * 0.9  # slightly smaller for padding
        
        draw_h = int((th / 2.0) * scale)
        draw_w = int(tw * scale)
        
        if draw_h < 2 or draw_w < 1:
            return
        
        # Center in portrait area
        start_y = portrait_top + (max_h - draw_h) // 2
        start_x = portrait_left + (max_w - draw_w) // 2
        
        # Render using half-blocks (2 texel rows = 1 cell row)
        for cell_y in range(draw_h):
            ty0 = int(cell_y * th / draw_h)
            ty1 = min(ty0 + 1, th - 1)
            for cell_x in range(draw_w):
                tx = int(cell_x * tw / draw_w)
                
                c0 = tex[ty0][tx] if ty0 < th else 0
                c1 = tex[ty1][tx] if ty1 < th else 0
                
                if c0 or c1:
                    cy = start_y + cell_y
                    cx = start_x + cell_x
                    if 0 <= cy < self.rows and 0 <= cx < self.cols:
                        # Use the half-block character with fg=top, bg=bottom
                        cells[cy][cx] = ('\u2580', c0 if c0 else 0, c1 if c1 else 0)

    def _automap(self, game, cells):
        grid, seen = self.grid, getattr(game, 'seen', None)
        gh, gw = len(grid), len(grid[0])
        rows, W = self.rows, self.cols
        step = 1
        while gw / step > W - 6 or gh / step > rows - 8:
            step += 1
        mw = (gw + step - 1) // step
        mh = (gh + step - 1) // step
        left = max(1, (W - mw) // 2)
        top = max(1, (rows - mh) // 2 - 1)
        bg = 0x05050a
        for r in range(top, top + mh + 2):
            if not (0 <= r < rows):
                continue
            for c in range(left - 1, left + mw + 1):
                if 0 <= c < W:
                    cells[r][c] = (' ', 0, bg)
        for j in range(mh):
            for i in range(mw):
                x, y = i * step, j * step
                ch, fg = ' ', 0x181820
                if seen is None or (0 <= y < len(seen) and 0 <= x < len(seen[0]) and seen[y][x]):
                    t = grid[y][x]
                    if t == 0:
                        ch, fg = '.', 0x343444
                    elif t == 4:
                        ch, fg = '+', C.COL_DOOR
                    elif t == 6:
                        ch, fg = '6', 0xff4040
                    elif t == 7:
                        ch, fg = '7', 0x4070ff
                    elif t == 8:
                        ch, fg = 'L', 0x40e0d0
                    elif t == 5:
                        ch, fg = 'E', C.COL_EXIT
                    else:
                        ch, fg = '#', 0x7a7a92
                r, c = top + j, left + i
                if 0 <= r < rows and 0 <= c < W:
                    cells[r][c] = (ch, fg, bg)
        for e in game.enemies:
            if e.state == 'dead':
                continue
            ex, ey = int(e.x), int(e.y)
            if seen is not None:
                if not (0 <= ey < len(seen) and 0 <= ex < len(seen[0]) and seen[ey][ex]):
                    continue
            i, j = ex // step, ey // step
            r, c = top + j, left + i
            if 0 <= r < rows and 0 <= c < W:
                cells[r][c] = ('e', 0xff4040, bg)
        for it in game.items:
            if it.taken:
                continue
            ix, iy = int(it.x), int(it.y)
            if seen is not None:
                if not (0 <= iy < len(seen) and 0 <= ix < len(seen[0]) and seen[iy][ix]):
                    continue
            i, j = ix // step, iy // step
            col = 0xff5a5a if it.kind == 'keycard_r' else (
                0x5a80ff if it.kind == 'keycard_b' else 0x60e0ff)
            r, c = top + j, left + i
            if 0 <= r < rows and 0 <= c < W:
                cells[r][c] = ('*', col, bg)
        p = game.player
        i, j = int(p.x) // step, int(p.y) // step
        r, c = top + j, left + i
        if 0 <= r < rows and 0 <= c < W:
            char_cls = p.char_class
            cells[r][c] = (char_cls['automap_char'], char_cls['automap_color'], bg)
        fi, fj = int((p.x + math.cos(p.angle) * 0.6)) // step, \
            int((p.y + math.sin(p.angle) * 0.6)) // step
        r, c = top + fj, left + fi
        if 0 <= r < rows and 0 <= c < W:
            cells[r][c] = ('+', 0xffffff, bg)
        head = 'AUTOMAP  //  SUB-STATION 09'
        r = top - 1
        if 0 <= r < rows:
            self._put(cells, r, left, head, 0x40e0d0, bg)
        foot = 'TAB close   M minimap   F use'
        r = top + mh + 1
        if 0 <= r < rows:
            self._put(cells, r, left, foot, 0x8a8aa0, bg)

    def _logbox(self, game, cells):
        title, body = game.log
        maxw = min(self.cols - 8, 74)
        lines, cur = [], ''
        for word in body.split():
            if cur and len(cur) + 1 + len(word) > maxw:
                lines.append(cur)
                cur = word
            else:
                cur = (cur + ' ' + word) if cur else word
        if cur:
            lines.append(cur)
        self._panel(cells, [(title, 0x40ff80), ('', 0)] +
                    [(t, 0xd8d8e0) for t in lines] +
                    [('', 0), ('PRESS ENTER TO CLOSE', 0x9ad0ff)],
                    border=0x40e0d0, bg=0x04080a)

    def _hud(self, game, cells):
        W = self.cols
        rows = self.rows
        bg = C.COL_BG
        p = game.player

        sep = rows - 2
        if sep >= 0:
            line = cells[sep]
            for x in range(W):
                line[x] = ('─', C.COL_DIM, bg)

        r = rows - 1
        if r >= 0:
            line = cells[r]
            for x in range(W):
                line[x] = (' ', C.COL_TEXT, bg)
        col = 1
        col = self._stat(cells, r, col, 'HP', p.health, C.COL_HP, bg)
        col = self._stat(cells, r, col + 1, 'ARM', p.armor, C.COL_ARMOR, bg)
        
        # Show weapon-specific ammo
        weapon_name = getattr(p, 'weapon', 'pistol')
        if weapon_name == 'pistol':
            ammo_str = '%d' % p.ammo['bullets']
        elif weapon_name == 'shotgun':
            ammo_str = '%d' % p.ammo['shells']
        elif weapon_name == 'chaingun':
            ammo_str = '%d' % p.ammo['bullets']
        else:
            ammo_str = '0'
        col = self._stat(cells, r, col + 1, 'AMMO', ammo_str, C.COL_AMMO, bg)
        
        # Show weapon name
        weapon_display = {'pistol': 'PISTOL', 'shotgun': 'SHOTGUN', 'chaingun': 'CHAINGUN'}.get(weapon_name, weapon_name.upper())
        col = self._stat(cells, r, col + 1, 'WPN', weapon_display, 0x9ad0ff, bg)
        
        col = self._stat(cells, r, col + 1, 'KILLS',
                         '%d/%d' % (p.kills, game.total_kills), C.COL_KILLS, bg)
        keys = [k[-1].upper() for k in ('keycard_r', 'keycard_b') if k in p.keys]
        if keys:
            col = self._stat(cells, r, col + 1, 'KEY', ' '.join(keys), 0xffe066, bg)
        if getattr(game, 'automap', False):
            self._put(cells, rows - 2, W - 12, 'AUTOMAP', 0x40e0d0, bg)

        face, fcol = self._face(p.health, game.state, p.char_class)
        self._put(cells, r, W - 5, face, fcol, bg)

        if game.msg and game.msg_t > 0.0:
            msg = game.msg
            start = max(0, (W - len(msg)) // 2)
            for x in range(max(0, start - 2), min(W, start + len(msg) + 2)):
                cells[0][x] = (' ', C.COL_TEXT, bg)
            self._put(cells, 0, start, msg, 0xffe066, bg)
        else:
            hint = self._nearby_hint(game)
            if hint:
                start = max(0, (W - len(hint)) // 2)
                for x in range(max(0, start - 2), min(W, start + len(hint) + 2)):
                    cells[0][x] = (' ', C.COL_TEXT, bg)
                self._put(cells, 0, start, hint, 0x9ad0ff, bg)

    def _nearby_hint(self, game):
        p = game.player
        gx = int(p.x)
        gy = int(p.y)
        best = 99.0
        locked = False
        terminal = False
        for yy in range(gy - 3, gy + 4):
            for xx in range(gx - 3, gx + 4):
                if not (0 <= yy < len(self.grid) and 0 <= xx < len(self.grid[0])):
                    continue
                t = self.grid[yy][xx]
                if t not in (TILE_DOOR, 6, 7, TILE_TERMINAL):
                    continue
                d = math.hypot(xx + 0.5 - p.x, yy + 0.5 - p.y)
                if d < best:
                    best = d
                    locked = t in (6, 7)
                    terminal = t == TILE_TERMINAL
        if terminal and best < 2.0:
            return 'Terminal - press F to read the log'
        if locked and best < 2.0:
            need = 'RED'
            for yy in range(gy - 3, gy + 4):
                for xx in range(gx - 3, gx + 4):
                    if not (0 <= yy < len(self.grid) and 0 <= xx < len(self.grid[0])):
                        continue
                    if self.grid[yy][xx] == 6:
                        need = 'RED'
                    elif self.grid[yy][xx] == 7:
                        need = 'BLUE'
            return '%s KEYCARD DOOR - press F' % need
        if best < 2.6:
            return 'Door ahead - walk close or press F'
        if game.exit_pos:
            d = math.hypot(game.exit_pos[0] - p.x, game.exit_pos[1] - p.y)
            if d < 2.6:
                return 'Exit switch - press F'
        return None

    def _stat(self, cells, row, col, label, value, color, bg):
        text = '%s %s' % (label, value)
        self._put(cells, row, col, text, color, bg)
        return col + len(text)

    @staticmethod
    def _face(hp, state, char_class):
        if state == 'dead':
            return 'x_x', 0xff4040
        thresholds = char_class.get('face_hp_thresholds', [
            (70, '^_^', 0x6aff8a), (40, '-_-', 0xffd24a), (15, 'o_o', 0xff8a20), (0, '._.', 0xff4040)
        ])
        for thresh, face, color in thresholds:
            if hp > thresh:
                return face, color
        return '._.', 0xff4040

    @staticmethod
    def _clock(seconds):
        seconds = int(seconds)
        return '%d:%02d' % (seconds // 60, seconds % 60)

    def _intermission(self, game, cells):
        p = game.player
        stats = game.level_stats.get(game.current_level_id, {})
        level = LEVELS[game.current_level_id]
        next_level = LEVELS.get(game.next_level_id)
        next_name = next_level.name if next_level else 'Unknown'
        
        secrets_found = stats.get('secrets', len(game.secrets_found))
        secrets_total = game.total_secrets
        
        lines = [
            ('LEVEL COMPLETE', 0x6aff8a),
            ('', 0),
            (level.name, 0xd8d8e0),
            ('', 0),
            ('Kills      %d / %d' % (game.kills, game.total_kills), 0xd8d8e0),
            ('Health     %d' % p.health, 0xd8d8e0),
            ('Armour     %d' % p.armor, 0xd8d8e0),
            ('Logs       %d / %d' % (len(game.logs_read), TOTAL_LOGS), 0xd8d8e0),
            ('Secrets    %d / %d' % (secrets_found, secrets_total), 0xd8d8e0),
            ('Time       %s' % self._clock(game.play_time), 0xd8d8e0),
            ('', 0),
            ('Next: %s' % next_name, 0x9ad0ff),
            ('', 0),
            ('AUTO-ADVANCING...', 0x9ad0ff),
        ]
        self._panel(cells, lines, border=0x6aff8a, bg=0x040a06)

    def _overlay(self, game, cells):
        p = game.player
        if game.state == 'dead':
            self._panel(cells, [
                ('YOU DIED', 0xff4040),
                ('', 0),
                ('Kills %d/%d   Time %s' % (p.kills, game.total_kills,
                                            self._clock(game.play_time)), 0xd8d8e0),
                ('', 0),
                ('Press R to restart   ESC to quit', 0xd8d8e0),
            ], border=0xff4040, bg=0x0a0406)
        elif game.state == 'win':
            # End-game stats screen
            total_kills = sum(s.get('kills', 0) for s in game.level_stats.values())
            total_secrets = sum(s.get('secrets', 0) for s in game.level_stats.values())
            total_time = sum(s.get('time', 0) for s in game.level_stats.values())
            total_logs = sum(s.get('logs', 0) for s in game.level_stats.values())
            
            # Campaign totals (from completed levels)
            campaign_total_kills = sum(s.get('total_kills', 0) for s in game.level_stats.values())
            campaign_total_secrets = sum(s.get('total_secrets', 0) for s in game.level_stats.values())
            
            # Calculate kill/secrets percentages
            kill_pct = int((total_kills / max(1, campaign_total_kills)) * 100) if campaign_total_kills > 0 else 0
            secret_pct = int((total_secrets / max(1, campaign_total_secrets)) * 100) if campaign_total_secrets > 0 else 0
            
            # Difficulty bonus
            diff_names = {0: 'ITYTD', 1: 'HMP', 2: 'UV'}
            diff_name = diff_names.get(game.difficulty, 'HMP')
            diff_bonus = {0: 10000, 1: 25000, 2: 50000}.get(game.difficulty, 25000)
            
            score = total_kills * 100 + total_secrets * 500 + int(total_time * 10) + diff_bonus
            
            self._panel(cells, [
                ('CAMPAIGN COMPLETE', 0xffd24a),
                ('', 0),
                ('Difficulty: %s' % diff_name, 0x9ad0ff),
                ('Score: %d' % score, 0xffd24a),
                ('', 0),
                ('Kills       %d / %d  (%d%%)' % (total_kills, campaign_total_kills, kill_pct), 0xd8d8e0),
                ('Secrets     %d / %d  (%d%%)' % (total_secrets, campaign_total_secrets, secret_pct), 0xd8d8e0),
                ('Logs        %d / %d' % (total_logs, TOTAL_LOGS), 0xd8d8e0),
                ('Time        %s' % self._clock(total_time), 0xd8d8e0),
                ('', 0),
                ('Difficulty Bonus: +%d' % diff_bonus, 0x9ad0ff),
                ('', 0),
                (epilogue(len(game.logs_read)), 0x9ad0ff),
                ('', 0),
                ('Press R to play again   ESC to quit', 0xd8d8e0),
            ], border=0xffd24a, bg=0x0a0a04)
        else:
            stats = game.level_stats.get(game.current_level_id, {})
            secrets_found = stats.get('secrets', len(game.secrets_found))
            secrets_total = game.total_secrets
            self._panel(cells, [
                ('BREACH CONTAINED', 0x6aff8a),
                ('', 0),
                ('Kills      %d / %d' % (p.kills, game.total_kills), 0xd8d8e0),
                ('Health     %d' % p.health, 0xd8d8e0),
                ('Armour     %d' % p.armor, 0xd8d8e0),
                ('Logs       %d / %d' % (len(game.logs_read), TOTAL_LOGS), 0xd8d8e0),
                ('Secrets    %d / %d' % (secrets_found, secrets_total), 0xd8d8e0),
                ('Time       %s' % self._clock(game.play_time), 0xd8d8e0),
                ('', 0),
                (epilogue(len(game.logs_read)), 0x9ad0ff),
                ('', 0),
                ('Press R to play again   ESC to quit', 0xd8d8e0),
            ], border=0x6aff8a, bg=0x040a06)

    # ------------------------------------------------------------------ #
    # serialisation
    # ------------------------------------------------------------------ #
    def serialize(self, cells):
        out = []
        fg_cache = self._ansi_fg_cache
        bg_cache = self._ansi_bg_cache
        cursor_strings = self._cursor_strings
        append = out.append
        for r, line in enumerate(cells):
            parts = [cursor_strings[r] if r < len(cursor_strings) else '\x1b[%d;1H' % (r + 1)]
            lf = -1
            lb = -1
            p_append = parts.append
            for ch, fg, bg in line:
                if fg != lf:
                    ansi = fg_cache.get(fg)
                    if ansi is None:
                        ansi = '\x1b[38;2;%d;%d;%dm' % ((fg >> 16) & 255, (fg >> 8) & 255, fg & 255)
                        fg_cache[fg] = ansi
                    p_append(ansi)
                    lf = fg
                if bg != lb:
                    ansi = bg_cache.get(bg)
                    if ansi is None:
                        ansi = '\x1b[48;2;%d;%d;%dm' % ((bg >> 16) & 255, (bg >> 8) & 255, bg & 255)
                        bg_cache[bg] = ansi
                    p_append(ansi)
                    lb = bg
                p_append(ch)
            append(''.join(parts))
        return ''.join(out)
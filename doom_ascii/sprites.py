"""High-resolution procedural pixel-art sprites.

Every sprite is baked to a 2D array of packed 0xRRGGBB ints (0 = transparent)
and rendered through the same half-block pipeline as the walls. Frames are
generated from drawing primitives so animation (walk, attack, pain, death)
stays consistent and cheap.
"""

OUTLINE = 0x0a0a12

# palette
SKIN_D = 0x6a1414
SKIN = 0x8b1a1a
SKIN_L = 0xb02020
BONE = 0xd8d0b0
STEEL_D = 0x3a3a44
STEEL = 0x6a6a78
STEEL_L = 0xa0a0b0
BROWN_D = 0x3a2414
BROWN = 0x5a3a22
BROWN_L = 0x7a5a32
PURPLE_D = 0x2a1040
PURPLE = 0x5a2a8a
PURPLE_L = 0x8a4ac0
TOXIC = 0x3ad04a
TOXIC_L = 0x8aff8a
EYE = 0xffe066


class Canvas:
    def __init__(self, w, h):
        self.w = w
        self.h = h
        self.px = [[0] * w for _ in range(h)]

    def set(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h:
            self.px[y][x] = c

    def get(self, x, y):
        if 0 <= x < self.w and 0 <= y < self.h:
            return self.px[y][x]
        return 0

    def rect(self, x0, y0, x1, y1, c):
        for y in range(max(0, y0), min(self.h, y1 + 1)):
            row = self.px[y]
            for x in range(max(0, x0), min(self.w, x1 + 1)):
                row[x] = c

    def ellipse(self, cx, cy, rx, ry, c):
        rx = max(1, rx)
        ry = max(1, ry)
        for y in range(max(0, cy - ry), min(self.h, cy + ry + 1)):
            dy = (y - cy) / ry
            row = self.px[y]
            for x in range(max(0, cx - rx), min(self.w, cx + rx + 1)):
                dx = (x - cx) / rx
                if dx * dx + dy * dy <= 1.0:
                    row[x] = c

    def line(self, x0, y0, x1, y1, c, thick=1):
        steps = max(abs(x1 - x0), abs(y1 - y0)) * 2 + 1
        for i in range(steps + 1):
            t = i / steps
            x = int(round(x0 + (x1 - x0) * t))
            y = int(round(y0 + (y1 - y0) * t))
            for oy in range(thick):
                for ox in range(thick):
                    self.set(x + ox, y + oy, c)

    def outline(self, c=OUTLINE):
        add = []
        for y in range(self.h):
            row = self.px[y]
            for x in range(self.w):
                if row[x] == 0:
                    if (self.get(x - 1, y) or self.get(x + 1, y) or
                            self.get(x, y - 1) or self.get(x, y + 1)):
                        add.append((x, y))
        for x, y in add:
            self.px[y][x] = c

    def tint(self, color, amount):
        cr = (color >> 16) & 255
        cg = (color >> 8) & 255
        cb = color & 255
        for y in range(self.h):
            row = self.px[y]
            for x in range(self.w):
                c = row[x]
                if c:
                    r = (c >> 16) & 255
                    g = (c >> 8) & 255
                    b = c & 255
                    r = int(r + (cr - r) * amount)
                    g = int(g + (cg - g) * amount)
                    b = int(b + (cb - b) * amount)
                    row[x] = (r << 16) | (g << 8) | b

    def darken(self, amount):
        for y in range(self.h):
            row = self.px[y]
            for x in range(self.w):
                c = row[x]
                if c:
                    r = int(((c >> 16) & 255) * (1 - amount))
                    g = int(((c >> 8) & 255) * (1 - amount))
                    b = int((c & 255) * (1 - amount))
                    row[x] = (r << 16) | (g << 8) | b

    def squash(self, factor):
        src = [row[:] for row in self.px]
        self.px = [[0] * self.w for _ in range(self.h)]
        for y in range(self.h):
            sy = int(round((y - (self.h - 1)) / factor + (self.h - 1)))
            if 0 <= sy < self.h:
                self.px[y] = src[sy][:]


# ---------------------------------------------------------------------- #
# enemies
# ---------------------------------------------------------------------- #
def make_grunt(frame=0, mode='normal'):
    c = Canvas(24, 24)
    # legs
    if frame == 0:
        c.rect(7, 17, 9, 22, SKIN_D)
        c.rect(14, 17, 16, 22, SKIN_D)
        c.rect(6, 22, 10, 23, 0x2a0a0a)
        c.rect(13, 22, 17, 23, 0x2a0a0a)
    else:
        c.rect(5, 17, 8, 21, SKIN_D)
        c.rect(15, 17, 18, 22, SKIN_D)
        c.rect(4, 21, 9, 23, 0x2a0a0a)
        c.rect(14, 22, 19, 23, 0x2a0a0a)
    # torso
    c.ellipse(11, 13, 7, 6, SKIN)
    c.ellipse(11, 12, 6, 4, SKIN_L)
    # chest armour
    c.rect(6, 11, 16, 15, BROWN)
    c.rect(7, 11, 15, 12, BROWN_L)
    for x in (7, 11, 15):
        c.set(x, 13, STEEL_L)
    c.rect(6, 15, 16, 15, BROWN_D)
    # shoulders + arms
    c.ellipse(4, 11, 3, 3, BROWN)
    c.ellipse(18, 11, 3, 3, BROWN)
    c.rect(2, 12, 4, 18, SKIN)
    c.rect(18, 12, 20, 18, SKIN)
    c.rect(2, 17, 4, 18, SKIN_D)
    c.rect(18, 17, 20, 18, SKIN_D)
    # head
    c.ellipse(11, 6, 5, 4, SKIN_L)
    c.ellipse(11, 5, 4, 2, SKIN)
    # horns
    c.line(7, 3, 4, 0, BONE, 2)
    c.line(15, 3, 18, 0, BONE, 2)
    # eyes
    c.rect(8, 5, 9, 6, EYE)
    c.rect(13, 5, 14, 6, EYE)
    c.set(8, 5, 0xffffff)
    c.set(13, 5, 0xffffff)
    # mouth
    c.rect(9, 8, 13, 9, 0x2a0808)
    c.set(10, 8, 0xffffff)
    c.set(12, 8, 0xffffff)
    c.outline()

    if mode == 'attack':
        c.ellipse(3, 18, 3, 3, 0xff8a20)
        c.ellipse(19, 18, 3, 3, 0xff8a20)
        c.ellipse(11, 17, 3, 3, 0xffe066)
        c.ellipse(11, 17, 1, 1, 0xffffff)
        c.rect(8, 5, 9, 6, 0xffffff)
        c.rect(13, 5, 14, 6, 0xffffff)
    elif mode == 'pain':
        c.tint(0xffffff, 0.55)
        c.tint(0xff3030, 0.25)
    return c.px


def make_caster(frame=0, mode='normal'):
    c = Canvas(24, 24)
    # robe
    c.ellipse(11, 15, 7, 7, PURPLE_D)
    c.ellipse(11, 14, 6, 5, PURPLE)
    c.ellipse(11, 12, 4, 3, PURPLE_L)
    # hood
    c.ellipse(11, 7, 6, 5, PURPLE)
    c.ellipse(11, 7, 5, 4, 0x140828)
    # eye
    c.ellipse(11, 7, 4, 3, 0xe8e8f0)
    c.ellipse(11, 7, 2, 2, 0xff3030)
    c.set(11, 7, 0x000000)
    c.set(10, 6, 0xffffff)
    # tentacles
    for i, x in enumerate((6, 9, 14, 17)):
        sway = 1 if (frame + i) % 2 else -1
        c.line(x, 19, x + sway, 23, PURPLE, 2)
    c.outline()

    if mode == 'attack':
        c.ellipse(11, 7, 3, 3, 0xffe066)
        c.ellipse(11, 7, 1, 1, 0xffffff)
        c.ellipse(11, 17, 4, 4, 0xff8a20)
        c.ellipse(11, 17, 2, 2, 0xffe066)
    elif mode == 'pain':
        c.tint(0xffffff, 0.55)
        c.tint(0xff3030, 0.25)
    return c.px


def _death_frames(fn):
    out = []
    for f, d in ((0.75, 0.0), (0.5, 0.15), (0.28, 0.3), (0.12, 0.45)):
        c = Canvas(24, 24)
        c.px = [row[:] for row in fn(0)]
        c.squash(f)
        if d:
            c.darken(d)
        out.append(c.px)
    return out


# ---------------------------------------------------------------------- #
# items
# ---------------------------------------------------------------------- #
def make_medkit(frame=0):
    c = Canvas(16, 16)
    c.rect(2, 4, 13, 13, 0xd8d8e0)
    c.rect(2, 4, 13, 5, 0xffffff)
    c.rect(2, 12, 13, 13, 0x8a8a96)
    c.rect(6, 6, 9, 11, 0xe02020)
    c.rect(4, 8, 11, 9, 0xe02020)
    if frame:
        c.set(3, 6, 0xffffff)
        c.set(12, 11, 0xffffff)
    c.outline()
    return c.px


def make_ammo(frame=0):
    c = Canvas(16, 16)
    c.rect(2, 5, 13, 13, 0x2a5a2a)
    c.rect(2, 5, 13, 6, 0x3ad04a)
    c.rect(2, 12, 13, 13, 0x1a3a1a)
    for x in (4, 7, 10):
        c.rect(x, 7, x + 1, 10, 0xffd24a)
        c.set(x, 7, 0xfff0a0)
    if frame:
        c.set(3, 6, 0x8aff8a)
    c.outline()
    return c.px


def make_armor(frame=0):
    c = Canvas(16, 16)
    c.rect(3, 4, 12, 13, 0x2a4a8a)
    c.rect(4, 5, 11, 6, 0x60a0ff)
    c.rect(6, 7, 9, 12, 0x1a2a5a)
    c.rect(3, 4, 4, 6, 0x60a0ff)
    c.rect(11, 4, 12, 6, 0x60a0ff)
    if frame:
        c.set(7, 8, 0xa0d0ff)
    c.outline()
    return c.px


def make_keycard(frame=0, main=0xff3030, dark=0x8a1414, light=0xff8080):
    c = Canvas(16, 16)
    c.rect(2, 4, 13, 12, 0x14141c)
    c.rect(3, 5, 12, 11, main)
    c.rect(3, 5, 12, 6, light)
    c.rect(3, 10, 12, 11, dark)
    c.rect(4, 7, 7, 9, 0xffe066)
    c.rect(9, 7, 11, 8, 0x14141c)
    c.rect(9, 9, 11, 9, 0x14141c)
    if frame:
        c.set(5, 8, 0xffffff)
        c.set(10, 8, 0xffffff)
    c.outline()
    return c.px


def make_barrel(frame=0):
    c = Canvas(20, 20)
    c.rect(4, 3, 15, 17, 0x2a6a2a)
    c.rect(5, 4, 14, 16, TOXIC)
    c.rect(5, 4, 14, 5, TOXIC_L)
    c.rect(4, 8, 15, 10, 0x1a1a1a)
    for x in range(4, 16, 3):
        c.set(x, 9, 0xffd24a)
    c.rect(5, 15, 14, 16, 0x1a4a1a)
    if frame:
        c.rect(6, 6, 8, 7, 0xd8ffb0)
        c.set(12, 13, 0x8aff8a)
    c.outline()
    return c.px


def make_fireball(frame=0):
    c = Canvas(16, 16)
    for y in range(16):
        for x in range(16):
            dx = x - 7.5
            dy = y - 7.5
            d = (dx * dx + dy * dy) ** 0.5
            if d < 7.5:
                if d < 2.0:
                    c.set(x, y, 0xffffff)
                elif d < 4.0:
                    c.set(x, y, 0xffe066)
                elif d < 6.0:
                    c.set(x, y, 0xff8a20)
                else:
                    c.set(x, y, 0xd03010)
    if frame:
        c.set(5, 5, 0xffffff)
        c.set(10, 9, 0xffffff)
    return c.px


# ---------------------------------------------------------------------- #
# props
# ---------------------------------------------------------------------- #
def make_torch(frame=0):
    c = Canvas(16, 24)
    c.rect(7, 12, 8, 22, BROWN)
    c.rect(7, 12, 8, 13, BROWN_L)
    c.rect(6, 11, 9, 12, STEEL_D)
    if frame == 0:
        c.ellipse(7, 7, 3, 5, 0xff8a20)
        c.ellipse(7, 6, 2, 3, 0xffe066)
        c.set(7, 5, 0xffffff)
    else:
        c.ellipse(8, 7, 3, 4, 0xff8a20)
        c.ellipse(8, 6, 2, 3, 0xffd24a)
        c.set(8, 5, 0xffffff)
    c.outline()
    return c.px


def make_pillar(frame=0):
    c = Canvas(16, 24)
    c.rect(3, 2, 12, 22, STEEL_D)
    c.rect(4, 3, 11, 21, STEEL)
    c.rect(5, 4, 6, 20, STEEL_L)
    for y in (6, 12, 18):
        c.rect(4, y, 11, y + 1, 0x1a2a34)
        c.set(7, y, 0x30d0e0 if frame == 0 else 0x1c7f8f)
        c.set(9, y, 0x30d0e0 if frame == 0 else 0x1c7f8f)
    c.rect(2, 1, 13, 2, STEEL_L)
    c.rect(2, 21, 13, 22, STEEL_D)
    c.outline()
    return c.px


def make_puddle(frame=0):
    c = Canvas(20, 10)
    c.ellipse(9, 6, 8, 3, 0x1a5a1a)
    c.ellipse(9, 5, 7, 3, TOXIC)
    c.ellipse(7, 4, 3, 1, TOXIC_L)
    if frame:
        c.set(13, 5, 0xd8ffb0)
        c.set(5, 6, 0x8aff8a)
    return c.px


def make_skulls(frame=0):
    c = Canvas(16, 12)
    c.ellipse(5, 7, 3, 3, BONE)
    c.ellipse(11, 8, 3, 3, BONE)
    c.set(4, 7, 0x1a1a1a)
    c.set(6, 7, 0x1a1a1a)
    c.set(10, 8, 0x1a1a1a)
    c.set(12, 8, 0x1a1a1a)
    c.rect(2, 10, 13, 10, 0x8a8a7a)
    c.outline()
    return c.px


# ---------------------------------------------------------------------- #
# boss
# ---------------------------------------------------------------------- #
def make_boss(frame=0):
    """Gateway Avatar - a large demonic entity fused with tech."""
    c = Canvas(48, 40)
    # Body - large central mass
    c.ellipse(24, 22, 18, 14, PURPLE_D)
    c.ellipse(24, 22, 16, 12, PURPLE)
    c.ellipse(24, 22, 14, 10, PURPLE_L)
    # Head
    c.ellipse(24, 10, 10, 8, PURPLE_D)
    c.ellipse(24, 10, 8, 6, PURPLE)
    c.ellipse(24, 10, 6, 4, PURPLE_L)
    # Eyes
    if frame == 0:
        c.ellipse(20, 9, 3, 2, TOXIC)
        c.ellipse(28, 9, 3, 2, TOXIC)
        c.set(20, 9, 0xffffff)
        c.set(28, 9, 0xffffff)
    else:
        c.ellipse(19, 9, 2, 3, TOXIC)
        c.ellipse(29, 9, 2, 3, TOXIC)
        c.set(19, 9, 0xffffff)
        c.set(29, 9, 0xffffff)
    # Tech implants on sides
    c.rect(4, 16, 6, 20, STEEL_D)
    c.rect(42, 16, 44, 20, STEEL_D)
    c.rect(5, 17, 7, 19, STEEL)
    c.rect(41, 17, 43, 19, STEEL)
    # LED indicators
    c.set(5, 18, 0x30d0e0 if frame == 0 else 0x1c7f8f)
    c.set(7, 18, 0x30d0e0 if frame == 0 else 0x1c7f8f)
    c.set(41, 18, 0x30d0e0 if frame == 0 else 0x1c7f8f)
    c.set(43, 18, 0x30d0e0 if frame == 0 else 0x1c7f8f)
    # Tentacles / cables
    for i in range(4):
        x = 12 + i * 8
        c.rect(x, 36, x + 1, 38, STEEL_D)
        c.set(x, 37, 0x30d0e0 if frame == 0 else 0x1c7f8f)
    # Mouth
    c.ellipse(24, 14, 6, 2, 0x1a0a0a)
    c.ellipse(24, 15, 4, 1, 0x4a1a1a)
    c.outline()
    return c.px


def make_weapon():
    c = Canvas(28, 14)
    c.rect(10, 2, 17, 3, 0x14141c)
    c.rect(9, 3, 18, 4, STEEL_D)
    c.rect(8, 4, 19, 5, STEEL)
    c.rect(7, 5, 20, 6, STEEL_L)
    c.rect(6, 6, 21, 7, STEEL)
    c.rect(5, 7, 22, 8, STEEL_D)
    c.rect(4, 8, 23, 9, STEEL)
    c.rect(3, 9, 24, 10, STEEL_D)
    c.rect(2, 10, 25, 11, STEEL)
    c.rect(1, 11, 26, 12, STEEL_D)
    c.rect(2, 12, 25, 12, 0x14141c)
    c.rect(9, 3, 10, 11, 0x2a2a34)
    c.rect(17, 3, 18, 11, 0x2a2a34)
    c.outline()
    return c.px


def make_weapon_pistol():
    c = Canvas(32, 16)
    c.rect(14, 4, 17, 5, 0x14141c)
    c.rect(13, 5, 18, 6, STEEL_D)
    c.rect(12, 6, 19, 7, STEEL)
    c.rect(11, 7, 20, 8, STEEL_L)
    c.rect(10, 8, 21, 9, STEEL)
    c.rect(9, 9, 22, 10, STEEL_D)
    c.rect(8, 10, 23, 11, STEEL)
    c.rect(7, 11, 24, 12, STEEL_D)
    c.rect(6, 12, 25, 12, 0x14141c)
    c.rect(13, 5, 14, 11, 0x2a2a34)
    c.rect(17, 5, 18, 11, 0x2a2a34)
    c.rect(15, 3, 16, 4, 0x40ff60)  # front sight
    c.outline()
    return c.px


def make_weapon_shotgun():
    c = Canvas(40, 18)
    c.rect(16, 5, 23, 6, 0x14141c)
    c.rect(15, 6, 24, 7, BROWN_D)
    c.rect(14, 7, 25, 8, BROWN)
    c.rect(13, 8, 26, 9, BROWN_L)
    c.rect(12, 9, 27, 10, BROWN)
    c.rect(11, 10, 28, 11, BROWN_D)
    c.rect(10, 11, 29, 12, BROWN)
    c.rect(9, 12, 30, 13, BROWN_D)
    c.rect(8, 13, 31, 13, 0x14141c)
    c.rect(15, 6, 16, 12, 0x2a2a34)
    c.rect(23, 6, 24, 12, 0x2a2a34)
    c.rect(17, 4, 22, 5, STEEL_L)  # barrel top
    c.rect(18, 3, 21, 4, STEEL)
    c.rect(20, 2, 20, 3, 0x40ff60)  # front sight
    c.outline()
    return c.px


def make_weapon_chaingun():
    c = Canvas(36, 16)
    c.rect(12, 4, 23, 5, 0x14141c)
    c.rect(11, 5, 24, 6, STEEL_D)
    c.rect(10, 6, 25, 7, STEEL)
    c.rect(9, 7, 26, 8, STEEL_L)
    c.rect(8, 8, 27, 9, STEEL)
    c.rect(7, 9, 28, 10, STEEL_D)
    c.rect(6, 10, 29, 11, STEEL)
    c.rect(5, 11, 30, 12, STEEL_D)
    c.rect(4, 12, 31, 12, 0x14141c)
    # barrels
    for bx in (13, 16, 19, 22):
        c.rect(bx, 5, bx+1, 11, 0x2a2a34)
    c.rect(14, 3, 21, 4, STEEL_L)  # barrel shroud
    c.outline()
    return c.px


def make_imp(frame=0, mode='normal'):
    c = Canvas(28, 28)
    # legs
    if frame == 0:
        c.rect(8, 20, 11, 25, SKIN_D)
        c.rect(16, 20, 19, 25, SKIN_D)
    else:
        c.rect(7, 20, 10, 24, SKIN_D)
        c.rect(17, 20, 20, 25, SKIN_D)
    # torso
    c.ellipse(14, 15, 8, 7, SKIN)
    c.ellipse(14, 14, 7, 5, SKIN_L)
    # arms
    c.rect(5, 14, 8, 20, SKIN)
    c.rect(20, 14, 23, 20, SKIN)
    c.rect(5, 19, 8, 20, SKIN_D)
    c.rect(20, 19, 23, 20, SKIN_D)
    # head
    c.ellipse(14, 8, 6, 5, SKIN_L)
    c.ellipse(14, 7, 5, 3, SKIN)
    # horns
    c.line(10, 4, 7, 1, BONE, 2)
    c.line(18, 4, 21, 1, BONE, 2)
    # eyes
    c.rect(11, 7, 12, 8, TOXIC)
    c.rect(16, 7, 17, 8, TOXIC)
    c.set(11, 7, 0xffffff)
    c.set(16, 7, 0xffffff)
    c.outline()

    if mode == 'attack':
        c.ellipse(6, 18, 3, 3, 0xff8a20)
        c.ellipse(22, 18, 3, 3, 0xff8a20)
        c.rect(11, 7, 12, 8, 0xffffff)
        c.rect(16, 7, 17, 8, 0xffffff)
    elif mode == 'pain':
        c.tint(0xffffff, 0.55)
        c.tint(0xff3030, 0.25)
    return c.px


def make_demon(frame=0, mode='normal'):
    c = Canvas(32, 24)
    # body - large and low
    c.ellipse(16, 16, 12, 7, SKIN_D)
    c.ellipse(16, 15, 11, 6, SKIN)
    c.ellipse(16, 14, 9, 4, SKIN_L)
    # legs
    if frame == 0:
        c.rect(8, 20, 10, 22, SKIN_D)
        c.rect(14, 20, 16, 22, SKIN_D)
        c.rect(20, 20, 22, 22, SKIN_D)
        c.rect(26, 20, 28, 22, SKIN_D)
    else:
        c.rect(7, 20, 9, 22, SKIN_D)
        c.rect(13, 20, 15, 22, SKIN_D)
        c.rect(19, 20, 21, 22, SKIN_D)
        c.rect(25, 20, 27, 22, SKIN_D)
    # head - forward jutting jaw
    c.ellipse(22, 14, 8, 5, SKIN_D)
    c.ellipse(22, 13, 7, 4, SKIN)
    c.ellipse(22, 12, 5, 2, SKIN_L)
    # teeth
    c.rect(25, 14, 29, 15, BONE)
    c.set(26, 14, 0xffffff)
    c.set(28, 14, 0xffffff)
    # eyes
    c.rect(20, 12, 21, 13, EYE)
    c.set(20, 12, 0xffffff)
    c.outline()

    if mode == 'attack':
        c.ellipse(22, 14, 4, 2, 0xff8a20)
    elif mode == 'pain':
        c.tint(0xffffff, 0.55)
        c.tint(0xff3030, 0.25)
    return c.px


def make_christmas_tree(frame=0):
    c = Canvas(24, 32)
    # trunk
    c.rect(11, 26, 12, 31, BROWN_D)
    c.rect(10, 26, 13, 27, BROWN)
    # tree layers
    colors = [0x2a8a2a, 0x3ad04a, 0x4aff5a, 0x2a8a2a, 0x3ad04a]
    for i, y in enumerate(range(4, 24, 4)):
        w = 10 - i
        c.ellipse(12, y, w, 3, colors[i % len(colors)])
    # lights - animated
    light_colors = [
        [0xff3030, 0x30ff30, 0xffd030, 0x3030ff, 0xff30ff, 0x30ffff, 0xfff0f0],
        [0x30ffff, 0xff3030, 0x30ff30, 0xffd030, 0x3030ff, 0xff30ff, 0xfff0f0],
    ][frame % 2]
    light_positions = [(9, 6), (15, 6), (8, 10), (16, 10), (7, 14), (17, 14), 
                       (6, 18), (18, 18), (8, 22), (16, 22)]
    for i, (lx, ly) in enumerate(light_positions):
        c.set(lx, ly, light_colors[i % len(light_colors)])
        c.set(lx+1, ly, light_colors[(i+1) % len(light_colors)])
    # star on top
    c.set(12, 3, 0xffd24a)
    c.set(11, 4, 0xffd24a)
    c.set(13, 4, 0xffd24a)
    c.set(12, 5, 0xffd24a)
    c.outline()
    return c.px


def make_gift_box(frame=0, variant=0):
    colors = [
        (0xff3030, 0xffd24a),  # red with gold ribbon
        (0x3060ff, 0xffffff),  # blue with white ribbon
        (0x3ad04a, 0xffd24a),  # green with gold ribbon
        (0xff30ff, 0xffffff),  # magenta with white ribbon
    ]
    main, ribbon = colors[variant % len(colors)]
    c = Canvas(16, 16)
    c.rect(2, 4, 13, 15, main)
    c.rect(2, 4, 13, 5, 0xffffff)
    c.rect(2, 14, 13, 15, 0x8a8a96)
    c.rect(6, 6, 9, 12, ribbon)
    c.rect(4, 8, 11, 9, ribbon)
    if frame == 1:  # opening
        c.rect(3, 5, 12, 7, 0xffe066)  # glow inside
        c.set(4, 6, 0xffffff)
        c.set(11, 6, 0xffffff)
    c.outline()
    return c.px


def make_marine_portrait(frame=0):
    c = Canvas(28, 28)
    # Helmet
    c.ellipse(14, 8, 9, 7, 0x3a4a3a)
    c.ellipse(14, 7, 8, 5, 0x4a5a4a)
    c.ellipse(14, 6, 6, 3, 0x5a6a5a)
    # Visor
    c.rect(8, 6, 20, 8, 0x2a3a4a)
    c.rect(9, 7, 19, 8, 0x3a5a7a)
    c.rect(10, 7, 11, 7, 0x6a9acc)
    c.rect(17, 7, 18, 7, 0x6a9acc)
    # Face/helmet interior
    c.ellipse(14, 10, 6, 4, 0x1a1a1a)
    # Armor shoulders
    c.ellipse(5, 16, 6, 4, 0x4a5a4a)
    c.ellipse(23, 16, 6, 4, 0x4a5a4a)
    c.ellipse(5, 15, 5, 3, 0x5a6a5a)
    c.ellipse(23, 15, 5, 3, 0x5a6a5a)
    # Chest plate
    c.rect(6, 18, 22, 26, 0x3a4a3a)
    c.rect(8, 19, 20, 25, 0x4a5a4a)
    c.rect(11, 20, 17, 24, 0x5a6a5a)
    # Center detail
    c.rect(13, 20, 15, 21, 0x2a3a2a)
    c.rect(13, 22, 15, 23, 0x6a9acc)
    c.set(14, 22, 0x8accee)
    # Side details
    c.rect(7, 20, 7, 24, 0x2a3a2a)
    c.rect(21, 20, 21, 24, 0x2a3a2a)
    c.outline()
    return c.px


def make_scout_portrait(frame=0):
    c = Canvas(28, 28)
    # Light helmet/headgear
    c.ellipse(14, 8, 8, 6, 0x3a4a5a)
    c.ellipse(14, 7, 7, 4, 0x4a5a6a)
    # Visor - sleek, angular
    c.rect(7, 6, 21, 9, 0x1a2a3a)
    c.rect(8, 7, 20, 8, 0x2a4a6a)
    c.rect(9, 7, 11, 7, 0x5a9adc)
    c.rect(17, 7, 19, 7, 0x5a9adc)
    # Face
    c.ellipse(14, 10, 5, 3, 0x1a1a2a)
    # Light armor shoulders
    c.ellipse(4, 16, 5, 3, 0x3a4a5a)
    c.ellipse(24, 16, 5, 3, 0x3a4a5a)
    c.ellipse(4, 15, 4, 2, 0x4a5a6a)
    c.ellipse(24, 15, 4, 2, 0x4a5a6a)
    # Chest - minimal, streamlined
    c.rect(7, 18, 21, 25, 0x2a3a4a)
    c.rect(9, 19, 19, 24, 0x3a4a5a)
    c.rect(11, 20, 17, 23, 0x4a5a6a)
    # Center line
    c.rect(13, 19, 15, 24, 0x2a3a4a)
    c.rect(13, 20, 13, 24, 0x6a9acc)
    c.rect(15, 20, 15, 24, 0x6a9acc)
    # Accent lights
    c.set(10, 20, 0x8accee)
    c.set(18, 20, 0x8accee)
    c.set(10, 23, 0x8accee)
    c.set(18, 23, 0x8accee)
    c.outline()
    return c.px


def make_heavy_portrait(frame=0):
    c = Canvas(32, 32)
    # Heavy helmet - bulky
    c.ellipse(16, 10, 11, 8, 0x2a2a2a)
    c.ellipse(16, 9, 10, 6, 0x3a3a3a)
    c.ellipse(16, 8, 8, 4, 0x4a4a4a)
    # Face guard / visor slit
    c.rect(9, 7, 23, 10, 0x1a1a1a)
    c.rect(10, 8, 22, 9, 0x2a3a2a)
    c.rect(11, 8, 13, 8, 0x8aff8a)
    c.rect(19, 8, 21, 8, 0x8aff8a)
    # Massive pauldrons
    c.ellipse(4, 18, 9, 5, 0x3a3a3a)
    c.ellipse(28, 18, 9, 5, 0x3a3a3a)
    c.ellipse(4, 17, 8, 4, 0x4a4a4a)
    c.ellipse(28, 17, 8, 4, 0x4a4a4a)
    c.ellipse(4, 16, 6, 2, 0x5a5a5a)
    c.ellipse(28, 16, 6, 2, 0x5a5a5a)
    # Rivets on pauldrons
    for rx, ry in [(2, 17), (6, 17), (2, 19), (6, 19), (26, 17), (30, 17), (26, 19), (30, 19)]:
        c.set(rx, ry, 0x6a6a6a)
    # Chest - very thick armor
    c.rect(5, 20, 27, 29, 0x2a2a2a)
    c.rect(7, 21, 25, 28, 0x3a3a3a)
    c.rect(9, 22, 23, 27, 0x4a4a4a)
    # Abdominal plates
    for i in range(4):
        y = 22 + i * 2
        c.rect(10, y, 22, y, 0x3a3a3a)
        c.rect(11, y+1, 13, y+1, 0x5a4a3a)
        c.rect(19, y+1, 21, y+1, 0x5a4a3a)
    # Center reinforcement
    c.rect(14, 21, 18, 28, 0x2a2a2a)
    c.rect(15, 22, 17, 27, 0x8a3a2a)
    c.set(16, 24, 0xcc4422)
    # Side armor panels
    c.rect(7, 22, 8, 27, 0x2a2a2a)
    c.rect(24, 22, 25, 27, 0x2a2a2a)
    c.outline()
    return c.px


def make_tech_portrait(frame=0):
    c = Canvas(28, 28)
    # High-tech helmet
    c.ellipse(14, 8, 9, 7, 0x2a1a3a)
    c.ellipse(14, 7, 8, 5, 0x3a2a4a)
    c.ellipse(14, 6, 6, 3, 0x4a3a5a)
    # Holographic visor
    c.rect(7, 6, 21, 9, 0x1a0a2a)
    c.rect(8, 7, 20, 8, 0x3a1a5a)
    # Visor glow effect
    c.rect(9, 7, 19, 7, 0xaa66ff)
    c.set(10, 7, 0xcc88ff)
    c.set(18, 7, 0xcc88ff)
    c.set(14, 7, 0xeeaaff)
    # Face
    c.ellipse(14, 10, 5, 3, 0x1a0a1a)
    # Tech pauldrons - angular
    c.rect(3, 15, 9, 18, 0x2a1a3a)
    c.rect(4, 15, 8, 17, 0x3a2a4a)
    c.rect(5, 16, 7, 17, 0x4a3a5a)
    c.rect(19, 15, 25, 18, 0x2a1a3a)
    c.rect(20, 15, 24, 17, 0x3a2a4a)
    c.rect(21, 16, 23, 17, 0x4a3a5a)
    # Circuit patterns on pauldrons
    c.set(5, 16, 0xaa66ff)
    c.set(7, 16, 0xaa66ff)
    c.set(6, 17, 0xaa66ff)
    c.set(21, 16, 0xaa66ff)
    c.set(23, 16, 0xaa66ff)
    c.set(22, 17, 0xaa66ff)
    # Chest - powered armor
    c.rect(6, 19, 22, 25, 0x2a1a3a)
    c.rect(8, 20, 20, 24, 0x3a2a4a)
    c.rect(10, 21, 18, 23, 0x4a3a5a)
    # Core reactor
    c.ellipse(14, 22, 3, 2, 0x1a0a2a)
    c.ellipse(14, 22, 2, 1, 0xcc88ff)
    c.set(14, 22, 0xeeaaff)
    # Energy conduits
    for y in [21, 22, 23]:
        c.set(10, y, 0xaa66ff)
        c.set(18, y, 0xaa66ff)
    c.set(11, 21, 0x8844cc)
    c.set(17, 21, 0x8844cc)
    c.set(11, 23, 0x8844cc)
    c.set(17, 23, 0x8844cc)
    # Side glow strips
    c.rect(6, 20, 6, 24, 0x5a2a8a)
    c.rect(22, 20, 22, 24, 0x5a2a8a)
    c.outline()
    return c.px


# ---------------------------------------------------------------------- #
# registry: name -> list of frames
# ---------------------------------------------------------------------- #
SPRITES = {
    'grunt': [make_grunt(0), make_grunt(1)],
    'grunt_attack': [make_grunt(0, 'attack')],
    'grunt_pain': [make_grunt(0, 'pain')],
    'grunt_death': _death_frames(make_grunt),

    'caster': [make_caster(0), make_caster(1)],
    'caster_attack': [make_caster(0, 'attack')],
    'caster_pain': [make_caster(0, 'pain')],
    'caster_death': _death_frames(make_caster),

    'imp': [make_imp(0), make_imp(1)],
    'imp_attack': [make_imp(0, 'attack')],
    'imp_pain': [make_imp(0, 'pain')],
    'imp_death': _death_frames(make_imp),

    'demon': [make_demon(0), make_demon(1)],
    'demon_attack': [make_demon(0, 'attack')],
    'demon_pain': [make_demon(0, 'pain')],
    'demon_death': _death_frames(make_demon),

    'health': [make_medkit(0), make_medkit(1)],
    'ammo': [make_ammo(0), make_ammo(1)],
    'armor': [make_armor(0), make_armor(1)],
    'keycard_r': [make_keycard(0, 0xff3030, 0x8a1414, 0xff8080),
                  make_keycard(1, 0xff3030, 0x8a1414, 0xff8080)],
    'keycard_b': [make_keycard(0, 0x3060ff, 0x142a8a, 0x80a0ff),
                  make_keycard(1, 0x3060ff, 0x142a8a, 0x80a0ff)],
    'barrel': [make_barrel(0), make_barrel(1)],
    'fireball': [make_fireball(0), make_fireball(1)],
    'imp_fireball': [make_fireball(0), make_fireball(1)],

    'torch': [make_torch(0), make_torch(1)],
    'pillar': [make_pillar(0), make_pillar(1)],
    'puddle': [make_puddle(0), make_puddle(1)],
    'skulls': [make_skulls(0)],
    'boss': [make_boss(0), make_boss(1)],
    'weapon': [make_weapon()],
    'weapon_pistol': [make_weapon_pistol()],
    'weapon_shotgun': [make_weapon_shotgun()],
    'weapon_chaingun': [make_weapon_chaingun()],
    'christmas_tree': [make_christmas_tree(0), make_christmas_tree(1)],
    'gift_box': [make_gift_box(0, 0), make_gift_box(1, 0),
                 make_gift_box(0, 1), make_gift_box(1, 1),
                 make_gift_box(0, 2), make_gift_box(1, 2),
                 make_gift_box(0, 3), make_gift_box(1, 3)],
    'portrait_marine': [make_marine_portrait(0)],
    'portrait_scout': [make_scout_portrait(0)],
    'portrait_heavy': [make_heavy_portrait(0)],
    'portrait_tech': [make_tech_portrait(0)],
}


def sprite_size(tex):
    return len(tex[0]), len(tex)
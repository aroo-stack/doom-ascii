"""Level data: a hand-authored multi-room map plus a small parser.

Map legend
----------
#  brick wall          =  stone wall         %  tech wall
+  door (closed)       E  exit switch        .  empty floor
P  player start
6  red blast door     7  blue blast door    L  lore terminal
<  stairs up          >  stairs down
h  health pack         a  ammo box           r  armor shard
b  explosive barrel    1  grunt enemy        2  caster enemy
i  imp enemy           d  demon enemy        3  boss enemy
t  torch               p  pillar             x  puddle        s  skulls
R  red keycard         B  blue keycard
S  secret wall         X  secret exit

The red blast door is the only way into the exit room, so the red keycard is
mandatory; the blue door guards an optional supply room.
"""

TILE_EMPTY = 0
TILE_BRICK = 1
TILE_STONE = 2
TILE_TECH = 3
TILE_DOOR = 4
TILE_EXIT = 5
TILE_DOOR_RED = 6
TILE_DOOR_BLUE = 7
TILE_TERMINAL = 8
TILE_STAIRS_UP = 9
TILE_STAIRS_DOWN = 10
TILE_SECRET = 11
TILE_SECRET_EXIT = 12
TILE_SECRET_SECTOR = 13

CHAR_TO_TILE = {
    '#': TILE_BRICK,
    '=': TILE_STONE,
    '%': TILE_TECH,
    '+': TILE_DOOR,
    'E': TILE_EXIT,
    '6': TILE_DOOR_RED,
    '7': TILE_DOOR_BLUE,
    'L': TILE_TERMINAL,
    '<': TILE_STAIRS_UP,
    '>': TILE_STAIRS_DOWN,
    'S': TILE_SECRET,
    'X': TILE_SECRET_EXIT,
}

SPAWN_CHARS = {
    'h': 'health',
    'a': 'ammo',
    'r': 'armor',
    'b': 'barrel',
    '1': 'grunt',
    '2': 'caster',
    'i': 'imp',
    'd': 'demon',
    '3': 'boss',
    't': 'torch',
    'p': 'pillar',
    'x': 'puddle',
    's': 'skulls',
    'R': 'keycard_r',
    'B': 'keycard_b',
    'T': 'christmas_tree',
    'G': 'gift_box',
}

# Lore logs keyed by the (x, y) of the terminal tile that shows them.
LOGS = {
    (5, 2): ("LOG 01  Security Chief Vance",
             "The portal in Sector 3 inverted. Do NOT open the containment "
             "door without the RED keycard. If you hear your own voice on the "
             "radio, it is not you. I sealed the north wing and gave the only "
             "card to Dr. Sarn. God forgive me, I think I heard it learning "
             "to talk."),
    (9, 8): ("LOG 02  Dr. Sarn",
             "The gateway is not a door. It is a mouth. It is still hungry. We "
             "fed it the reactor coolant and it asked for more. When it speaks "
             "it uses the voices of the dead, and it is getting better at the "
             "grammar."),
    (13, 12): ("LOG 03  Cpl. Reyes",
               "Containment is failing. Override at the terminal, then take "
               "the Hell-breach elevator. Whatever you do, do not let them "
               "reach the surface. I welded the blue door shut from the inside; "
               "the supplies in there are for whoever comes last."),
    (5, 20): ("LOG 04  [signal lost]",
              "...they wear our faces now... do not trust the ones that "
              "speak... the red card opens the last door... ...kssshhh... ...if "
              "you are reading this, you are already one of them..."),
    (12, 6): ("LOG 05  Engineer Okafor",
              "Reactor output is inverted. The coolant is not cooling, it is "
              "feeding. I rerouted the last of the fuel into the containment "
              "field and it bought us eleven minutes. Eleven minutes is a "
              "lifetime if you run."),
    (16, 12): ("LOG 06  Dr. Sarn",
               "It does not invade. It is invited. Every order we gave it, "
               "every door we opened, every voice we answered - we built the "
               "mouth ourselves. The card is not a key. It is a permission "
               "slip."),
    (7, 16): ("LOG 07  Cmdr. Ibarra",
              "By order of the UAC, Sub-Station 09 is to be scuttled. The "
              "elevator is the only way down. If you are still human when you "
              "reach it, do not look back at the relay. It will be wearing my "
              "face."),
    (16, 22): ("LOG 08  [unknown]",
               "...you made it... we knew you would... you have been here "
               "before... you will be here again... the card is warm because it "
               "is yours... ...welcome home, marine..."),
}

TOTAL_LOGS = len(LOGS)

TITLE = 'UAC  //  PHOBOS RELAY'
TITLE_SUB = 'B R E A C H   D E T E C T E D'
TITLE_TAG = 'MARS ORBIT  //  SUB-STATION 09  //  2149'
TITLE_LINES = [
    'Sub-Station 09 has gone dark.',
    'The gateway in Sector 3 is open.',
    'You are the only marine left on Phobos.',
]

BRIEFING_LINES = [
    '1. Recover the RED keycard from the north wing.',
    '2. Unlock the containment door in Sector 3.',
    '3. Reach the Hell-breach elevator. End the breach.',
    '4. Optional: read the eight lore terminals.',
]

BRIEFING_WARN = 'The relay is not empty. It is not even alone.'

# Epilogue tiers: (minimum logs read, text).
EPILOGUE = [
    (8, 'You read every log. There is nothing left to learn.'),
    (6, 'You read the truth. The truth read you back.'),
    (4, 'You know what the gateway is. It knows you know.'),
    (2, 'You escaped with questions. The relay answers in your voice.'),
    (0, 'You escaped the relay. Behind you, it keeps broadcasting.'),
]


def epilogue(logs_read):
    for need, text in EPILOGUE:
        if logs_read >= need:
            return text
    return EPILOGUE[-1][1]

RAW_MAP = [
    "########################",
    "#t.....#..t.....#......#",
    "#..P.L.#...hR...#..1B..#",
    "#......+........+......#",
    "#......#........#......#",
    "###+####...##...####+###",
    "#......#...#L...#......#",
    "#..a...#........#...a..#",
    "#......#.L.2....#......#",
    "#......####6#####......#",
    "#......#........#......#",
    "#..1...#...E....#...2..#",
    "#......#.....L..L......#",
    "###7################+###",
    "#......+...##...#......#",
    "#..r...#........#...b..#",
    "#......L...1....#......#",
    "###########+############",
    "#......#........#......#",
    "#..h...+t..a....+...h..#",
    "#....L.#........#......#",
    "#......#........#.s....#",
    "#......#........L.t....#",
    "########################",
]


def parse_map():
    """Return (grid, player_start, spawns).

    grid[y][x] is a tile id, player_start is a float (x, y) and spawns is a
    list of (kind, x, y) tuples.
    """
    width = len(RAW_MAP[0])
    grid = []
    start = None
    spawns = []

    for y, row in enumerate(RAW_MAP):
        if len(row) != width:
            raise ValueError(
                "map row %d has width %d, expected %d" % (y, len(row), width)
            )
        cells = []
        for x, ch in enumerate(row):
            if ch == 'P':
                if start is not None:
                    raise ValueError("multiple player starts in map")
                start = (x + 0.5, y + 0.5)
                cells.append(TILE_EMPTY)
            elif ch == '.':
                cells.append(TILE_EMPTY)
            elif ch in CHAR_TO_TILE:
                cells.append(CHAR_TO_TILE[ch])
            else:
                kind = SPAWN_CHARS.get(ch)
                if kind is None:
                    raise ValueError("unknown map char %r at %d,%d" % (ch, x, y))
                spawns.append((kind, x + 0.5, y + 0.5))
                cells.append(TILE_EMPTY)
        grid.append(cells)

    if start is None:
        raise ValueError("no player start 'P' in map")

    # The outer border must be solid so the DDA never walks off the grid.
    for x in range(width):
        if grid[0][x] == TILE_EMPTY or grid[-1][x] == TILE_EMPTY:
            raise ValueError("map border is not solid (row 0 / last row)")
    for y in range(len(grid)):
        if grid[y][0] == TILE_EMPTY or grid[y][-1] == TILE_EMPTY:
            raise ValueError("map border is not solid (col 0 / last col)")

    return grid, start, spawns


def flood_fill_reachable(grid, start, passable=None):
    """Return the set of open cells reachable from start.

    ``passable`` is the set of tile ids that may be walked through; it defaults
    to empty floor plus ordinary doors. Locked blast doors are excluded unless
    the caller passes them in, which is how the self-test proves the keycard
    gating is real.

    Used by the self-test to guarantee the exit is reachable.
    """
    from collections import deque

    if passable is None:
        passable = (TILE_EMPTY, TILE_DOOR)
    sx, sy = int(start[0]), int(start[1])
    seen = {(sx, sy)}
    q = deque([(sx, sy)])
    while q:
        x, y = q.popleft()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = x + dx, y + dy
            if not (0 <= ny < len(grid) and 0 <= nx < len(grid[0])):
                continue
            if (nx, ny) in seen:
                continue
            if grid[ny][nx] in passable:
                seen.add((nx, ny))
                q.append((nx, ny))
    return seen


# =====================================================================
# Campaign / Multi-floor support
# =====================================================================

class Level:
    """A single campaign level with map, spawns, and connections."""
    def __init__(self, level_id, name, raw_map, start_pos=None):
        self.level_id = level_id
        self.name = name
        self.raw_map = raw_map
        self.start_pos = start_pos  # override player start for level transitions
        self.grid = None
        self.start = None
        self.spawns = None
        self.stairs_up = []      # list of (x, y) for stairs up
        self.stairs_down = []    # list of (x, y) for stairs down
        self.exit_level = None   # level_id to go to on exit switch
        self.secret_exit_level = None  # level_id to go to on secret exit
        self._parse()

    def _parse(self):
        """Parse the raw map into grid, start, spawns, and stairs."""
        width = len(self.raw_map[0])
        grid = []
        start = self.start_pos
        spawns = []
        stairs_up = []
        stairs_down = []

        for y, row in enumerate(self.raw_map):
            if len(row) != width:
                raise ValueError(
                    "map row %d has width %d, expected %d" % (y, len(row), width)
                )
            cells = []
            for x, ch in enumerate(row):
                if ch == 'P':
                    if start is not None and self.start_pos is None:
                        raise ValueError("multiple player starts in map")
                    if self.start_pos is None:
                        start = (x + 0.5, y + 0.5)
                    cells.append(TILE_EMPTY)
                elif ch == '.':
                    cells.append(TILE_EMPTY)
                elif ch in CHAR_TO_TILE:
                    tile_id = CHAR_TO_TILE[ch]
                    cells.append(tile_id)
                    if tile_id == TILE_STAIRS_UP:
                        stairs_up.append((x, y))
                    elif tile_id == TILE_STAIRS_DOWN:
                        stairs_down.append((x, y))
                else:
                    kind = SPAWN_CHARS.get(ch)
                    if kind is None:
                        raise ValueError("unknown map char %r at %d,%d" % (ch, x, y))
                    spawns.append((kind, x + 0.5, y + 0.5))
                    cells.append(TILE_EMPTY)
            grid.append(cells)

        if start is None:
            raise ValueError("no player start 'P' in map")

        # The outer border must be solid so the DDA never walks off the grid.
        for x in range(width):
            if grid[0][x] == TILE_EMPTY or grid[-1][x] == TILE_EMPTY:
                raise ValueError("map border is not solid (row 0 / last row)")
        for y in range(len(grid)):
            if grid[y][0] == TILE_EMPTY or grid[y][-1] == TILE_EMPTY:
                raise ValueError("map border is not solid (col 0 / last col)")

        self.grid = grid
        self.start = start
        self.spawns = spawns
        self.stairs_up = stairs_up
        self.stairs_down = stairs_down
        # Count secrets in this level
        self.total_secrets = sum(1 for row in grid for t in row if t in (TILE_SECRET, TILE_SECRET_SECTOR))


# Campaign levels
RAW_MAP_E1M1 = [
    "########################",
    "#t.....#..t.....#......#",
    "#..P.L.#...hR...#..1B..#",
    "#......+........+......#",
    "#......#........#......#",
    "###+####...##...####+###",
    "#......#...#L...#......#",
    "#..a...#........#...a..#",
    "#......#.L.2....#......#",
    "#......####6#####......#",
    "#......#........#......#",
    "#..1...#...E....#...2..#",
    "#......#.....L..L......#",
    "###7################+###",
    "#......+...##...#......#",
    "#..r...#........#...b..#",
    "#......L...1....#......#",
    "###########+############",
    "#......#........#......#",
    "#..h...+t..a....+...h..#",
    "#....L.#........#......#",
    "#......#........#.s....#",
    "#......#........L.t....#",
    "########################",
    "########################",
    "#......................#",
    "#..S...................#",  # Secret wall entrance
    "#......................#",
    "########################",
    "#......................#",
    "#.......T..............#",  # Christmas tree
    "#....GGGG..............#",  # Gifts
    "#......................#",
    "########################",
]

# E1M2: Reactor Depths - expanded blue key area, reactor puzzle
RAW_MAP_E1M2 = [
    "########################",
    "#..........#...........#",
    "#..P.......+...........#",
    "#.........#............#",
    "####+######...######+###",
    "#.......#...#L....#....#",
    "#..h....#.......#..a...#",
    "#.......#.L.2......#...#",
    "#.......####7#####..>..#",
    "#.......#........#.....#",
    "#..1....#...E....#..2..#",
    "#.......#.....L..L.....#",
    "###6################+###",
    "#.......+...##...#.....#",
    "#..r....#........#..b..#",
    "#.......L...1....#.....#",
    "###########+############",
    "#.......#........#.....#",
    "#..h...+t..a....+..h...#",
    "#....L.#........#......#",
    "#.......#........#.s...#",
    "#.......#........L.t...#",
    "########################",
]

# E1M3: Hell Breach - boss level
RAW_MAP_E1M3 = [
    "########################",
    "#......................#",
    "#..P..................<#",  # stairs up to E1M2
    "#......................#",
    "####+###################",
    "#......................#",
    "#..........3...........#",  # boss spawn
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#..........X...........#",  # secret exit
    "########################",
]

# Secret level E1M9: Hidden Christmas Workshop
RAW_MAP_E1M9 = [
    "########################",
    "#......................#",
    "#..P........T..........#",
    "#...........GGGG.......#",
    "#......###.GGGG.###....#",
    "#......#...........#...#",
    "#......#...........#...#",
    "#......#...3.......#...#",  # mini-boss
    "#......#...........#...#",
    "#......#...........#...#",
    "#######..........#######",  # 7# + 10 dots + 7# = 24
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "########################",
]

# Secret level E2M9: Deimos Anomaly Secret
RAW_MAP_E2M9 = [
    "########################",
    "#......................#",
    "#..P...........X.......#",  # secret exit
    "#...........####.......#",
    "#.........#......#.....#",
    "#.........#..3...#.....#",  # mini-boss
    "#.........#......#.....#",
    "#.........########.....#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "########################",
]

# Secret level E3M9: Hell's Maw Secret
RAW_MAP_E3M9 = [
    "########################",
    "#......................#",
    "#..P...................#",
    "#...........###........#",
    "#.........#.....#......#",
    "#.........#.3...#......#",  # mini-boss
    "#.........#.....#......#",
    "#.........#######......#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "########################",
]

# Episode 2: Deimos Anomaly
RAW_MAP_E2M1 = [
    "########################",
    "#......................#",
    "#..P.......i...........#",
    "#.........###..........#",
    "#.........#...#...h....#",
    "#.........#.i.#.......a#",
    "#.........###...#......#",
    "#.........#......#.....#",
    "#.........#...d..#.....#",  # demon
    "#.........########.....#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "########################",
]

RAW_MAP_E2M2 = [
    "########################",
    "#......................#",
    "#..P.....i.......d.....#",
    "#....###...............#",
    "#....#...#...###.......#",
    "#....#.i.#...#..i......#",
    "#....#...###...#....h..#",
    "#....#..........###....#",
    "#....#.....d..#..#.....#",
    "#....#######..#..#.....#",
    "#.............#..#.....#",
    "#.............#..#.....#",
    "#.............####.....#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "########################",
]

RAW_MAP_E2M3 = [
    "########################",
    "#......................#",
    "#..P...................#",
    "#....#######...........#",
    "#....#......#...i......#",
    "#....#..d..#..........a#",
    "#....#......###..i.....#",
    "#....#...........#.....#",
    "#....#......3....#.....#",  # cyberdemon boss variant
    "#....#######...#######.#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#..........X...........#",  # secret exit
    "########################",
]

# Episode 3: Hell's Maw
RAW_MAP_E3M1 = [
    "########################",
    "#......................#",
    "#..P......d........i...#",
    "#....###...............#",
    "#....#...#...###.......#",
    "#....#.d.#...#..d......#",
    "#....#...###...#....h..#",
    "#....#..........###....#",
    "#....#.....i..#..#.....#",
    "#....#######..#..#.....#",
    "#.............#..#.....#",
    "#.............#..#.....#",
    "#.............####.....#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "########################",
]

RAW_MAP_E3M2 = [
    "########################",
    "#......................#",
    "#..P.....i.......d.....#",
    "#....###...............#",
    "#....#...#...###.......#",
    "#....#.i.#...#..d......#",
    "#....#...###...#....h..#",
    "#....#..........###....#",
    "#....#.....i..#..#.....#",
    "#....#######..#..#.....#",
    "#.............#..#.....#",
    "#.............#..#.....#",
    "#.............####.....#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "########################",
]

RAW_MAP_E3M3 = [
    "########################",
    "#......................#",
    "#..P...................#",
    "#....#######...........#",
    "#....#......#...i......#",
    "#....#..d..#..........a#",
    "#....#......###..d.....#",
    "#....#...........#.....#",
    "#....#......3....#.....#",  # spider mastermind boss variant
    "#....#######...#######.#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#......................#",
    "#..........X...........#",  # secret exit
    "########################",
]

# Create level instances
LEVELS = {
    'e1m1': Level('e1m1', 'Phobos Relay - Entry', RAW_MAP_E1M1),
    'e1m2': Level('e1m2', 'Phobos Relay - Reactor Depths', RAW_MAP_E1M2),
    'e1m3': Level('e1m3', 'Phobos Relay - Hell Breach', RAW_MAP_E1M3),
    'e1m9': Level('e1m9', 'Secret: Christmas Workshop', RAW_MAP_E1M9),
    'e2m1': Level('e2m1', 'Deimos Anomaly - Entry', RAW_MAP_E2M1),
    'e2m2': Level('e2m2', 'Deimos Anomaly - Reactor', RAW_MAP_E2M2),
    'e2m3': Level('e2m3', 'Deimos Anomaly - Hell Breach', RAW_MAP_E2M3),
    'e2m9': Level('e2m9', 'Secret: Deimos Anomaly', RAW_MAP_E2M9),
    'e3m1': Level('e3m1', "Hell's Maw - Entry", RAW_MAP_E3M1),
    'e3m2': Level('e3m2', "Hell's Maw - Reactor", RAW_MAP_E3M2),
    'e3m3': Level('e3m3', "Hell's Maw - Hell Breach", RAW_MAP_E3M3),
    'e3m9': Level('e3m9', "Secret: Hell's Maw", RAW_MAP_E3M9),
}

# Set up level connections
LEVELS['e1m1'].exit_level = 'e1m2'
LEVELS['e1m2'].exit_level = 'e1m3'
LEVELS['e1m3'].exit_level = 'e2m1'
LEVELS['e1m3'].secret_exit_level = 'e1m9'
LEVELS['e1m9'].exit_level = 'e1m2'
LEVELS['e2m1'].exit_level = 'e2m2'
LEVELS['e2m2'].exit_level = 'e2m3'
LEVELS['e2m3'].exit_level = 'e3m1'
LEVELS['e2m3'].secret_exit_level = 'e2m9'
LEVELS['e2m9'].exit_level = 'e3m1'
LEVELS['e3m1'].exit_level = 'e3m2'
LEVELS['e3m2'].exit_level = 'e3m3'
LEVELS['e3m3'].secret_exit_level = 'e3m9'
LEVELS['e3m9'].exit_level = None  # End of campaign

# Episode structure
EPISODES = {
    1: ['e1m1', 'e1m2', 'e1m3'],
    2: ['e2m1', 'e2m2', 'e2m3'],
    3: ['e3m1', 'e3m2', 'e3m3'],
}
#!/usr/bin/env python3
"""Entry point for the ASCII raycasting FPS.

Usage:
    python3 main.py                 # play at the default 100x40
    python3 main.py --cols 120 --rows 45
    python3 main.py --bench 300     # headless performance check
    python3 main.py --selftest      # map + runtime smoke test
    python3 main.py --input-test    # show what keys/mouse your terminal sends
    python3 main.py --profile 1000  # profile N frames and print stats
    python3 main.py --skip-intro    # skip loading screen
"""

import argparse
import math
import sys
import time

from doom_ascii import config as C
from doom_ascii.game import Game
from doom_ascii.input import Input
from doom_ascii.loading import run_loading_sequence
from doom_ascii.map_data import (LEVELS, LOGS, TILE_DOOR, TILE_DOOR_BLUE, TILE_DOOR_RED,
                                 TILE_EMPTY, flood_fill_reachable, parse_map)


def press(game, key):
    game.input.pressed.add(key)


def make_test_game():
    """Create a Game instance with level loaded, ready for testing."""
    g = Game(100, 40)
    g.selected_character = 'marine'
    g.load_level('e1m1')
    g.state = 'play'
    return g


def selftest():
    grid, start, spawns = parse_map()
    reach = flood_fill_reachable(grid, start)
    open_all = flood_fill_reachable(
        grid, start, (TILE_EMPTY, TILE_DOOR, TILE_DOOR_RED, TILE_DOOR_BLUE))
    no_red = flood_fill_reachable(
        grid, start, (TILE_EMPTY, TILE_DOOR, TILE_DOOR_BLUE))
    exit_cells = [(x, y) for y, row in enumerate(grid) for x, t in enumerate(row)
                  if t == 5]
    assert exit_cells, 'no exit switch in map'

    def touches(cells, x, y):
        return any((x + dx, y + dy) in cells
                   for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))

    for ex, ey in exit_cells:
        assert touches(open_all, ex, ey), 'exit at %d,%d is unreachable' % (ex, ey)
    for kind, x, y in spawns:
        assert (int(x), int(y)) in open_all, \
            '%s at %d,%d unreachable' % (kind, x, y)

    # keycard gating: both cards must be reachable, the exit must not be
    # reachable until the red blast door is opened.
    cards = {k: (int(x), int(y)) for k, x, y in spawns
             if k in ('keycard_r', 'keycard_b')}
    assert set(cards) == {'keycard_r', 'keycard_b'}, 'missing keycard spawn'
    assert cards['keycard_r'] in no_red, 'red keycard is behind the red door'
    assert cards['keycard_b'] in no_red, 'blue keycard is behind the blue door'
    for ex, ey in exit_cells:
        assert touches(open_all, ex, ey), 'exit unreachable with doors open'
        assert not touches(no_red, ex, ey), 'exit reachable without red keycard'

    game = Game(100, 40)
    assert game.state == 'character_select', 'game should open on character select'
    # Skip character select
    game.selected_character = 'marine'
    game.load_level('e1m1')
    assert game.state == 'title', 'game should be on title after character select'
    assert not game.is_wall(game.player.x, game.player.y), 'spawn inside a wall'
    for e in game.enemies:
        assert math.hypot(e.x - game.player.x, e.y - game.player.y) > 0.6, \
            'enemy spawned on top of the player'
    for b in game.barrels:
        assert math.hypot(b.x - game.player.x, b.y - game.player.y) > 0.6, \
            'barrel spawned on top of the player'
    for it in game.items:
        assert math.hypot(it.x - game.player.x, it.y - game.player.y) > 0.6, \
            'item spawned on top of the player'

    # title -> briefing -> play
    press(game, '\r')
    assert game.handle_global_input() and game.state == 'briefing'
    press(game, '\r')
    assert game.handle_global_input() and game.state == 'play'

    # automap toggle
    press(game, '\t')
    game.handle_global_input()
    assert game.automap, 'TAB did not open the automap'
    press(game, '\t')
    game.handle_global_input()
    assert not game.automap, 'TAB did not close the automap'

    # fog of war starts mostly dark and reveals the starting room
    revealed = sum(row.count(True) for row in game.seen)
    assert 0 < revealed < len(game.seen) * len(game.seen[0]), 'bad fog of war'

    # auto-opening doors
    g2 = make_test_game()
    g2.player.x, g2.player.y = 11.5, 18.5        # south of the door at (11,17)
    g2.update(1.0 / 60.0)
    assert g2.grid[17][11] == 0, 'nearby door did not auto-open'

    # keycard-locked blast doors
    g4 = make_test_game()
    g4.player.x, g4.player.y = 11.5, 8.5          # north of the red door (11,9)
    g4.interact()
    assert g4.grid[9][11] == TILE_DOOR_RED, 'red door opened without a keycard'
    g4.player.keys.add('keycard_r')
    g4.interact()
    assert g4.grid[9][11] == TILE_EMPTY, 'red door ignored the keycard'

    # keycard pickup
    g6 = make_test_game()
    g6.player.x, g6.player.y = 12.5, 2.5          # red keycard spawn
    g6._pickups()
    assert 'keycard_r' in g6.player.keys, 'keycard was not picked up'

    # lore terminal
    g5 = make_test_game()
    g5.player.x, g5.player.y = 5.5, 3.5           # south of the terminal (5,2)
    g5.interact()
    assert g5.log is not None, 'terminal did not show a log'
    assert g5.logs_read == {(5, 2)}, 'log was not recorded'

    # ENTER closes an open log
    g5.input.pressed.add('\r')
    g5.handle_global_input()
    assert g5.log is None, 'ENTER did not close the log'

    # every log sits on a terminal tile that can actually be reached
    terms = {(x, y) for y, row in enumerate(grid) for x, t in enumerate(row)
             if t == 8}
    assert set(LOGS) == terms, 'LOGS keys do not match the terminal tiles'
    assert len(terms) == 8, 'expected 8 lore terminals'
    for tx, ty in terms:
        assert touches(open_all, tx, ty), \
            'terminal at %d,%d is unreachable' % (tx, ty)
        spot = next(((tx + dx + 0.5, ty + dy + 0.5)
                     for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0))
                     if (tx + dx, ty + dy) in open_all), None)
        assert spot is not None, 'no floor beside terminal %d,%d' % (tx, ty)
        gt = make_test_game()
        gt.player.x, gt.player.y = spot
        gt.interact()
        assert gt.log is not None, 'terminal %d,%d showed no log' % (tx, ty)
        assert (tx, ty) in gt.logs_read

    # edge panning
    g3 = make_test_game()
    g3.input.cols = 100
    g3.input.mouse_x = 1                           # left edge
    a0 = g3.player.angle
    g3.update(1.0 / 60.0)
    assert g3.player.angle < a0, 'left edge did not pan left'
    g3.input.mouse_x = 100                         # right edge
    a1 = g3.player.angle
    g3.update(1.0 / 60.0)
    assert g3.player.angle > a1, 'right edge did not pan right'

    for i in range(240):
        game.update(1.0 / 60.0)
        frame = game.draw()
        assert frame, 'empty frame'
    ms, fps = game.bench(120)
    print('selftest OK: %d enemies, %d items, %d barrels, %d logs' %
          (len(game.enemies), len(game.items), len(game.barrels), len(LOGS)))
    print('render+update: %.2f ms/frame  (%.1f fps)' % (ms, fps))
    return 0


def input_test(duration=6.0):
    """Print the raw bytes and parsed keys the terminal sends.

    Use this to diagnose turning problems: press the arrow keys, Q/E, WASD,
    move the mouse and click. Ctrl+C or ESC stops.
    """
    inp = Input()
    inp.start()
    print('\nMove the mouse, press arrows / Q E / WASD, click. ESC stops.\n')
    t0 = time.time()
    seen_raw = 0
    last_mouse = 0.0
    try:
        while time.time() - t0 < duration:
            inp.poll()
            now = time.time() - t0
            while seen_raw < len(inp.raw_log):
                print('  raw: %r' % inp.raw_log[seen_raw])
                seen_raw += 1
            if inp.pressed:
                print('  keys: %s' % sorted(inp.pressed))
            if inp.mouse_dx and now - last_mouse > 0.1:
                print('  mouse_dx: %.1f' % inp.mouse_dx)
                last_mouse = now
            inp.mouse_dx = 0.0
            inp.mouse_dy = 0.0
            inp.end_frame()
            time.sleep(0.005)
    except KeyboardInterrupt:
        pass
    finally:
        inp.stop()
    print('\ninput test finished')
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description='ASCII raycasting FPS')
    ap.add_argument('--cols', type=int, default=0, help='terminal columns')
    ap.add_argument('--rows', type=int, default=0, help='terminal rows')
    ap.add_argument('--bench', type=int, default=0, metavar='N',
                    help='render N frames headlessly and report speed')
    ap.add_argument('--profile', type=int, default=0, metavar='N',
                    help='profile N frames and print function timing stats')
    ap.add_argument('--selftest', action='store_true', help='run smoke tests')
    ap.add_argument('--input-test', action='store_true',
                    help='show raw keys/mouse events from this terminal')
    ap.add_argument('--skip-intro', action='store_true',
                    help='skip loading screen and melt transition')
    args = ap.parse_args(argv)

    if args.selftest:
        return selftest()

    if args.input_test:
        return input_test()

    if args.profile:
        return profile(args.profile)

    cols = args.cols or C.COLS
    rows = args.rows or C.ROWS
    game = Game(cols, rows)

    if args.bench:
        ms, fps = game.bench(args.bench)
        print('render+update: %.2f ms/frame  (%.1f fps) at %dx%d' %
              (ms, fps, cols, rows))
        return 0

    # Enter alt screen for selection screens
    out = sys.stdout.buffer
    out.write(b'\x1b[?1049h\x1b[?25l\x1b[?7l\x1b[2J')
    out.flush()

    # Run character/difficulty selection first
    while game.state in ('character_select', 'difficulty_select'):
        game.input.poll()
        if not game.handle_global_input():
            return 0
        frame = game.draw()
        out.write(frame.encode('utf-8'))
        out.flush()
        time.sleep(1/60)

    # Now we have class and difficulty selected
    class_id = game.selected_character
    difficulty = game.difficulty
    
    # Determine episode and level name from current level
    level_id = game.current_level_id
    level = LEVELS.get(level_id)
    if level:
        level_name = level.name
        if level_id.startswith('e1'):
            episode = 1
        elif level_id.startswith('e2'):
            episode = 2
        elif level_id.startswith('e3'):
            episode = 3
        else:
            episode = 1
    else:
        level_name = 'E1M1: PHOBOS RELAY'
        episode = 1

    # Define initialization steps for loading screen
    # These run during the loading screen with progress updates
    def step_raycast():
        game.renderer._build_ray_cache()
    
    def step_level_load():
        game.load_level(level_id)
    
    def step_textures():
        game.renderer._build_shaded_walls()
        game.renderer._build_shaded_sprites()
    
    def step_entities():
        # Enemies/items already spawned in load_level
        pass
    
    def step_finalize():
        game.renderer._precache_ansi()

    init_steps = [
        ('Building raycast tables...', step_raycast),
        ('Loading level geometry...', step_level_load),
        ('Pre-shading wall textures...', step_textures),
        ('Spawning enemies (Imp/Demon)...', step_entities),
        ('Finalizing renderer...', step_finalize),
    ]

    run_loading_sequence(cols, rows, class_id, difficulty, episode, level_name,
                         init_steps, args.skip_intro)

    game.run()
    return 0


def profile(frames):
    """Profile the game loop for N frames and print timing stats."""
    import cProfile
    import pstats
    import io
    from doom_ascii.game import Game

    cols, rows = C.COLS, C.ROWS
    game = Game(cols, rows)
    game.selected_character = 'marine'
    game.load_level('e1m1')

    # Warm up
    for _ in range(10):
        game.update(1.0 / 60.0)
        game.draw()

    profiler = cProfile.Profile()
    profiler.enable()

    for _ in range(frames):
        game.update(1.0 / 60.0)
        game.draw()

    profiler.disable()

    # Print stats
    s = io.StringIO()
    ps = pstats.Stats(profiler, stream=s).sort_stats('cumulative')
    ps.print_stats(30)
    print(s.getvalue())

    # Also print per-function time
    s2 = io.StringIO()
    ps2 = pstats.Stats(profiler, stream=s2).sort_stats('time')
    ps2.print_stats(20)
    print('\n--- By internal time ---')
    print(s2.getvalue())

    return 0


if __name__ == '__main__':
    sys.exit(main())
"""Non-blocking raw-terminal keyboard and mouse input.

Terminals report key presses but not releases, so a key is considered held
for KEY_HOLD seconds after its most recent (auto-repeat) press.

Arrow keys are normalised to 'UP' 'DOWN' 'LEFT' 'RIGHT' so the game never
cares which escape sequence a terminal uses:

    \\x1b[A / \\x1bOA   up        \\x1b[C / \\x1bOC   right
    \\x1b[B / \\x1bOB   down      \\x1b[D / \\x1bOD   left

CSI sequences with modifiers (\\x1b[1;2C) and sequences split across reads
are handled. A lone ESC is flushed after ESC_TIMEOUT so it can never wedge
the parser. Single characters are lower-cased so Caps Lock is harmless.

SGR any-event mouse tracking (\\x1b[?1003h\\x1b[?1006h) is enabled on start
and always disabled on stop. Motion packets (\\x1b[<35;x;yM) accumulate
horizontal deltas in mouse_dx; a left press (\\x1b[<0;x;yM) sets the
'MOUSE1' key / mouse_shoot flag.
"""

import os
import select
import sys
import time

try:  # POSIX
    import termios
    import tty
    _POSIX = True
except ImportError:  # Windows
    _POSIX = False

from . import config as C

ESC_TIMEOUT = 0.08

ARROWS = {
    '\x1b[A': 'UP',
    '\x1b[B': 'DOWN',
    '\x1b[C': 'RIGHT',
    '\x1b[D': 'LEFT',
    '\x1bOA': 'UP',
    '\x1bOB': 'DOWN',
    '\x1bOC': 'RIGHT',
    '\x1bOD': 'LEFT',
}

_CSI_FINAL = {
    'A': 'UP',
    'B': 'DOWN',
    'C': 'RIGHT',
    'D': 'LEFT',
    'H': 'HOME',
    'F': 'END',
}

_TILDE = {
    '1': 'HOME',
    '2': 'INSERT',
    '3': 'DELETE',
    '4': 'END',
    '5': 'PGUP',
    '6': 'PGDN',
    '7': 'HOME',
    '8': 'END',
}

_WIN_SCAN = {
    'H': 'UP',
    'P': 'DOWN',
    'K': 'LEFT',
    'M': 'RIGHT',
    'G': 'HOME',
    'O': 'END',
    'R': 'PGUP',
    'S': 'PGDN',
    'I': 'INSERT',
    ';': 'DELETE',
}

MOUSE_ON = '\x1b[?1003h\x1b[?1006h'
MOUSE_OFF = '\x1b[?1003l\x1b[?1006l'


class Input:
    def __init__(self):
        self.fd = sys.stdin.fileno() if _POSIX else None
        self.saved = None
        self.buf = ''
        self.down = {}
        self.pressed = set()
        self.now = time.perf_counter()
        self.enabled = False
        self._esc_since = None
        self._msvcrt = None

        # mouse state
        self.mouse_dx = 0.0
        self.mouse_dy = 0.0
        self.mouse_shoot = False
        self.mouse_x = None
        self.mouse_y = None
        self.cols = 0
        self._last_mouse_x = None
        self._last_mouse_y = None
        self._mouse_on = False

        # diagnostics: recent raw chunks (for --input-test)
        self.raw_log = []

    # ------------------------------------------------------------------ #
    # lifecycle
    # ------------------------------------------------------------------ #
    def start(self):
        if _POSIX:
            try:
                self.saved = termios.tcgetattr(self.fd)
                tty.setraw(self.fd)
                self.enabled = True
            except Exception:
                self.enabled = False
        else:
            try:
                import msvcrt
                self._msvcrt = msvcrt
                self.enabled = True
            except Exception:
                self.enabled = False
        self._enable_mouse()

    def stop(self):
        # Always disable mouse tracking first, even if start() failed, so the
        # sequence can never leak into the shell after an exit or crash.
        self._disable_mouse()
        if _POSIX and self.saved is not None:
            try:
                termios.tcsetattr(self.fd, termios.TCSADRAIN, self.saved)
            except Exception:
                pass
            self.saved = None
        self.enabled = False

    @staticmethod
    def _enable_mouse():
        try:
            sys.stdout.write(MOUSE_ON)
            sys.stdout.flush()
        except Exception:
            pass

    @staticmethod
    def _disable_mouse():
        try:
            sys.stdout.write(MOUSE_OFF)
            sys.stdout.flush()
        except Exception:
            pass

    # ------------------------------------------------------------------ #
    # polling
    # ------------------------------------------------------------------ #
    def poll(self):
        self.now = time.perf_counter()
        try:
            import shutil
            self.cols = shutil.get_terminal_size((80, 24)).columns
        except Exception:
            pass
        if not self.enabled:
            return
        if _POSIX:
            self._poll_posix()
        else:
            self._poll_windows()
        self._parse()

    def _poll_posix(self):
        while True:
            try:
                r, _, _ = select.select([self.fd], [], [], 0)
            except Exception:
                break
            if not r:
                break
            try:
                data = os.read(self.fd, 128)
            except OSError:
                break
            if not data:
                break
            text = data.decode('utf-8', 'ignore')
            self.buf += text
            self.raw_log.append(text)
            if len(self.raw_log) > 64:
                del self.raw_log[0]

    def _poll_windows(self):
        m = self._msvcrt
        while m.kbhit():
            ch = m.getwch()
            if ch in ('\x00', '\xe0'):
                key = _WIN_SCAN.get(m.getwch())
                if key:
                    self._press(key)
            elif ch == '\r':
                self._press('\n')
            else:
                self._press(ch)

    # ------------------------------------------------------------------ #
    # escape-sequence parsing
    # ------------------------------------------------------------------ #
    def _parse(self):
        b = self.buf
        while b:
            ch = b[0]
            if ch != '\x1b':
                self._esc_since = None
                self._press(ch)
                b = b[1:]
                continue

            # A lone ESC at the head of the buffer: wait briefly for the rest
            # of a sequence, then emit it as a normal key.
            if len(b) == 1:
                if self._esc_since is None:
                    self._esc_since = self.now
                if self.now - self._esc_since > ESC_TIMEOUT:
                    self._press('ESC')
                    self._esc_since = None
                    b = ''
                break

            nxt = b[1]
            if nxt == '[':
                key, consumed = self._parse_csi(b)
                if consumed is None:  # incomplete, wait for more bytes
                    break
                self._esc_since = None
                if key:
                    self._press(key)
                b = b[consumed:]
                continue

            if nxt == 'O':
                if len(b) < 3:
                    break
                self._esc_since = None
                key = ARROWS.get(b[:3])
                if key:
                    self._press(key)
                b = b[3:]
                continue

            # ESC followed by something that is not a sequence.
            self._esc_since = None
            self._press('ESC')
            b = b[1:]

        self.buf = b

    def _parse_csi(self, b):
        """Return (key_or_None, consumed), or (None, None) if incomplete."""
        i = 2  # skip ESC [
        while i < len(b):
            c = b[i]
            if ('0' <= c <= '9') or c == ';' or c == '?' or c == '<':
                i += 1
                continue
            if '@' <= c <= '~':
                params = b[2:i]
                final = c
                if final in ('M', 'm') and params.startswith('<'):
                    return self._parse_mouse(params, final), i + 1
                if final in _CSI_FINAL:
                    return _CSI_FINAL[final], i + 1
                if final == '~':
                    first = params.split(';')[0]
                    return _TILDE.get(first), i + 1
                return None, i + 1
            return None, i + 1
        return None, None  # incomplete

    def _parse_mouse(self, params, final):
        """Parse one SGR mouse packet; return a key name or None."""
        try:
            btn_s, x_s, y_s = params[1:].split(';')
            btn = int(btn_s)
            x = int(x_s)
            y = int(y_s)
        except Exception:
            return None

        if self._last_mouse_x is None:  # ignore first packet's jump
            self._last_mouse_x = x
            self._last_mouse_y = y
            self.mouse_x = x
            self.mouse_y = y
            return None

        dx = x - self._last_mouse_x
        dy = y - self._last_mouse_y
        # Ignore teleport-sized jumps (cursor left and re-entered the window).
        if abs(dx) <= C.MOUSE_JUMP:
            self.mouse_dx += dx
        if abs(dy) <= C.MOUSE_JUMP:
            self.mouse_dy += dy
        self._last_mouse_x = x
        self._last_mouse_y = y
        self.mouse_x = x
        self.mouse_y = y

        if final == 'M' and btn == 0:
            self.mouse_shoot = True
            return 'MOUSE1'
        return None

    # ------------------------------------------------------------------ #
    # key state
    # ------------------------------------------------------------------ #
    @staticmethod
    def _norm(key):
        key = ARROWS.get(key, key)
        if len(key) == 1:
            key = key.lower()
        return key

    def _press(self, key):
        key = self._norm(key)
        self.down[key] = self.now
        self.pressed.add(key)

    def is_down(self, key):
        key = self._norm(key)
        return (self.now - self.down.get(key, -1.0)) < C.KEY_HOLD

    def hit(self, key):
        return self._norm(key) in self.pressed

    def end_frame(self):
        self.pressed.clear()
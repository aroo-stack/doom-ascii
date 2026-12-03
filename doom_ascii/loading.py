#!/usr/bin/env python3
"""Loading screen with UAC readout, progress bar, and DOOM-style melt transition.

Pure Python 3.14+ stdlib. Zero dependencies.
"""

import sys
import time
import random
import math


class LoadingScreen:
    """UAC-themed loading screen with progress bar and melt transition."""
    
    # Color palette (0xRRGGBB)
    COL_BG = 0x050508
    COL_PANEL_BG = 0x080a0f
    COL_BORDER = 0x00ff88
    COL_BORDER_DIM = 0x006644
    COL_TEXT = 0xd8d8e0
    COL_TEXT_DIM = 0x6a6a7a
    COL_ACCENT = 0x00ff88
    COL_ACCENT_DIM = 0x008844
    COL_WARN = 0xffaa00
    COL_DANGER = 0xff3333
    COL_BAR_BG = 0x1a1a24
    COL_BAR_FILL = 0x00ff88
    COL_BAR_FILL_DIM = 0x006633
    COL_CLASS_MARINE = 0x4ade80
    COL_CLASS_SCOUT = 0x60a5fa
    COL_CLASS_HEAVY = 0xfbbf24
    COL_CLASS_TECH = 0xa78bfa
    
    # Half-block characters
    HB_TOP = '\u2580'      # ▀
    HB_BOTTOM = '\u2584'   # ▄
    HB_FULL = '\u2588'     # █
    HB_UPPER = '\u2580'    # ▀
    HB_LOWER = '\u2584'    # ▄
    
    # Melt columns characters
    MELT_CHARS = [' ', '░', '▒', '▓', '█']
    
    def __init__(self, cols=80, rows=30, skip_intro=False):
        self.cols = max(60, cols)
        self.rows = max(24, rows)
        self.skip_intro = skip_intro
        self.out = sys.stdout.buffer
        self._melt_state = None
        self._frame_buffer = None
        
    def _rgb(self, color):
        """Convert 0xRRGGBB to (r,g,b) tuple."""
        return ((color >> 16) & 255, (color >> 8) & 255, color & 255)
    
    def _fg(self, color):
        r, g, b = self._rgb(color)
        return f'\033[38;2;{r};{g};{b}m'
    
    def _bg(self, color):
        r, g, b = self._rgb(color)
        return f'\033[48;2;{r};{g};{b}m'
    
    def _reset(self):
        return '\033[0m'
    
    def _move(self, y, x):
        return f'\033[{y};{x}H'
    
    def _clear(self):
        return '\033[2J\033[H'
    
    def _hide_cursor(self):
        return '\033[?25l'
    
    def _show_cursor(self):
        return '\033[?25h'
    
    def _alt_screen_on(self):
        return '\033[?1049h'
    
    def _alt_screen_off(self):
        return '\033[?1049l'
    
    def _draw_box(self, cells, top, left, width, height, border_color, bg_color, title=None):
        """Draw a box with double-line border using half-blocks."""
        br, bg, bb = self._rgb(border_color)
        bgr, bgg, bgb = self._rgb(bg_color)
        
        # Top border
        cells[top][left] = (self.HB_FULL, border_color, bg_color)
        for x in range(1, width - 1):
            cells[top][left + x] = (self.HB_FULL, border_color, bg_color)
        cells[top][left + width - 1] = (self.HB_FULL, border_color, bg_color)
        
        # Bottom border
        cells[top + height - 1][left] = (self.HB_FULL, border_color, bg_color)
        for x in range(1, width - 1):
            cells[top + height - 1][left + x] = (self.HB_FULL, border_color, bg_color)
        cells[top + height - 1][left + width - 1] = (self.HB_FULL, border_color, bg_color)
        
        # Side borders
        for y in range(1, height - 1):
            cells[top + y][left] = (self.HB_FULL, border_color, bg_color)
            cells[top + y][left + width - 1] = (self.HB_FULL, border_color, bg_color)
        
        # Fill interior
        for y in range(1, height - 1):
            for x in range(1, width - 1):
                cells[top + y][left + x] = (' ', bg_color, bg_color)
        
        # Title
        if title:
            title_str = f' {title} '
            tx = left + (width - len(title_str)) // 2
            for i, ch in enumerate(title_str):
                if 0 <= tx + i < self.cols:
                    cells[top][tx + i] = (ch, border_color, bg_color)
    
    def _draw_text(self, cells, y, x, text, fg_color, bg_color=None):
        """Draw text at position."""
        if bg_color is None:
            bg_color = self.COL_PANEL_BG
        for i, ch in enumerate(text):
            if 0 <= y < self.rows and 0 <= x + i < self.cols:
                cells[y][x + i] = (ch, fg_color, bg_color)
    
    def _draw_progress_bar(self, cells, y, x, width, progress, label=''):
        """Draw a progress bar with half-block fill."""
        # Background
        for i in range(width):
            cells[y][x + i] = (' ', self.COL_BAR_BG, self.COL_BAR_BG)
        
        # Fill
        fill_width = int(width * progress)
        for i in range(fill_width):
            cells[y][x + i] = (self.HB_FULL, self.COL_BAR_FILL, self.COL_BAR_BG)
        
        # Border
        cells[y][x - 1] = ('[', self.COL_BORDER_DIM, self.COL_PANEL_BG) if x > 0 else ('', 0, 0)
        cells[y][x + width] = (']', self.COL_BORDER_DIM, self.COL_PANEL_BG) if x + width < self.cols else ('', 0, 0)
        
        # Percentage text
        pct_text = f'{progress * 100:5.1f}%'
        self._draw_text(cells, y, x + width + 2, pct_text, self.COL_ACCENT, self.COL_PANEL_BG)
        
        # Label
        if label:
            self._draw_text(cells, y - 1, x, label, self.COL_TEXT_DIM, self.COL_PANEL_BG)
    
    def _build_readout_panel(self, cells, class_id, difficulty, episode, level_name):
        """Build the UAC terminal readout panel."""
        panel_w = min(52, self.cols - 4)
        panel_h = 14
        panel_left = (self.cols - panel_w) // 2
        panel_top = (self.rows - panel_h) // 2 - 2
        
        # Class color mapping
        class_colors = {
            'marine': self.COL_CLASS_MARINE,
            'scout': self.COL_CLASS_SCOUT,
            'heavy': self.COL_CLASS_HEAVY,
            'tech': self.COL_CLASS_TECH,
        }
        class_names = {
            'marine': 'MARINE',
            'scout': 'SCOUT',
            'heavy': 'HEAVY',
            'tech': 'TECH',
        }
        difficulty_names = [
            "I'M TOO YOUNG TO DIE",
            'HURT ME PLENTY',
            'ULTRA-VIOLENCE'
        ]
        
        class_color = class_colors.get(class_id, self.COL_CLASS_MARINE)
        class_name = class_names.get(class_id, 'MARINE')
        diff_name = difficulty_names[difficulty] if 0 <= difficulty < 3 else 'UNKNOWN'
        
        # Draw panel box
        self._draw_box(cells, panel_top, panel_left, panel_w, panel_h, 
                       self.COL_BORDER, self.COL_PANEL_BG, 'UAC DEPLOYMENT READOUT')
        
        # Content lines
        content_y = panel_top + 2
        content_x = panel_left + 2
        
        # Class
        self._draw_text(cells, content_y, content_x, 'CLASS:', self.COL_TEXT_DIM, self.COL_PANEL_BG)
        self._draw_text(cells, content_y, content_x + 8, class_name, class_color, self.COL_PANEL_BG)
        
        # Difficulty
        self._draw_text(cells, content_y + 1, content_x, 'DIFFICULTY:', self.COL_TEXT_DIM, self.COL_PANEL_BG)
        self._draw_text(cells, content_y + 1, content_x + 13, diff_name, self.COL_WARN, self.COL_PANEL_BG)
        
        # Episode/Level
        self._draw_text(cells, content_y + 2, content_x, 'EPISODE:', self.COL_TEXT_DIM, self.COL_PANEL_BG)
        self._draw_text(cells, content_y + 2, content_x + 10, f'E{episode}', self.COL_ACCENT, self.COL_PANEL_BG)
        self._draw_text(cells, content_y + 3, content_x, 'LEVEL:', self.COL_TEXT_DIM, self.COL_PANEL_BG)
        self._draw_text(cells, content_y + 3, content_x + 8, level_name, self.COL_TEXT, self.COL_PANEL_BG)
        
        # Status line
        self._draw_text(cells, content_y + 5, content_x, 'STATUS:', self.COL_TEXT_DIM, self.COL_PANEL_BG)
        self._draw_text(cells, content_y + 5, content_x + 9, 'INITIALIZING...', self.COL_ACCENT, self.COL_PANEL_BG)
        
        # Separator
        sep_y = content_y + 7
        for i in range(panel_w - 4):
            cells[sep_y][content_x + i] = (self.HB_FULL, self.COL_BORDER_DIM, self.COL_PANEL_BG)
        
        # Progress bar area
        self._draw_text(cells, sep_y + 2, content_x, 'PROGRESS', self.COL_TEXT_DIM, self.COL_PANEL_BG)
        
        return panel_top, panel_left, panel_w, panel_h, content_x, sep_y + 3
    
    def _render_cells(self, cells):
        """Render cell buffer to terminal using half-blocks."""
        # Build output string
        out_parts = [self._hide_cursor(), self._move(1, 1)]
        
        for y in range(self.rows):
            line_parts = []
            last_fg = None
            last_bg = None
            
            for x in range(self.cols):
                cell = cells[y][x]
                if isinstance(cell, tuple) and len(cell) == 3:
                    ch, fg, bg = cell
                    if fg != last_fg or bg != last_bg:
                        if last_fg is not None:
                            line_parts.append(self._reset())
                        line_parts.append(self._fg(fg))
                        line_parts.append(self._bg(bg))
                        last_fg, last_bg = fg, bg
                    line_parts.append(ch)
                else:
                    if last_fg is not None:
                        line_parts.append(self._reset())
                        last_fg = last_bg = None
                    line_parts.append(' ')
            
            if last_fg is not None:
                line_parts.append(self._reset())
            out_parts.append(''.join(line_parts))
            if y < self.rows - 1:
                out_parts.append('\n')
        
        self.out.write(''.join(out_parts).encode('utf-8'))
        self.out.flush()
    
    def _create_empty_cells(self):
        """Create empty cell buffer."""
        return [[(' ', self.COL_BG, self.COL_BG) for _ in range(self.cols)] for _ in range(self.rows)]
    
    def run_loading(self, class_id, difficulty, episode, level_name, init_steps, on_skip=None):
        """Run the loading sequence with progress tracking and melt transition.
        
        Args:
            class_id: 'marine', 'scout', 'heavy', or 'tech'
            difficulty: 0=ITYTD, 1=HMP, 2=UV
            episode: 1, 2, or 3
            level_name: level display name
            init_steps: list of (label, callable) tuples for initialization
            on_skip: optional callback when user presses key to skip
            
        Returns:
            True if completed normally, False if skipped
        """
        if self.skip_intro:
            # Just run init steps without visual loading
            for label, step_fn in init_steps:
                step_fn()
            return True
        
        # Enter alt screen
        self.out.write(self._alt_screen_on().encode('utf-8'))
        self.out.write(self._clear().encode('utf-8'))
        self.out.write(self._hide_cursor().encode('utf-8'))
        self.out.flush()
        
        cells = self._create_empty_cells()
        
        # Build static UI elements
        (panel_top, panel_left, panel_w, panel_h, 
         content_x, progress_y) = self._build_readout_panel(
            cells, class_id, difficulty, episode, level_name
        )
        
        progress_w = panel_w - 6
        total_steps = len(init_steps)
        
        # Initial render
        self._render_cells(cells)
        time.sleep(0.3)
        
        # Run initialization steps with progress updates
        for i, (label, step_fn) in enumerate(init_steps):
            # Update progress bar
            progress = (i + 1) / total_steps
            self._draw_progress_bar(cells, progress_y, content_x, progress_w, progress, label)
            
            # Update status text
            self._draw_text(cells, progress_y - 3, content_x, 'STATUS:', self.COL_TEXT_DIM, self.COL_PANEL_BG)
            self._draw_text(cells, progress_y - 3, content_x + 9, f'{label:<30}', self.COL_TEXT, self.COL_PANEL_BG)
            
            # Render
            self._render_cells(cells)
            
            # Execute step
            try:
                step_fn()
            except Exception as e:
                # Show error but continue
                self._draw_text(cells, progress_y - 3, content_x + 9, f'ERROR: {str(e)[:30]}', self.COL_DANGER, self.COL_PANEL_BG)
                self._render_cells(cells)
                time.sleep(1.0)
            
            # Small delay for visual feedback
            time.sleep(0.08)
        
        # Complete
        self._draw_progress_bar(cells, progress_y, content_x, progress_w, 1.0, 'COMPLETE')
        self._draw_text(cells, progress_y - 3, content_x + 9, 'INITIALIZATION COMPLETE     ', self.COL_ACCENT, self.COL_PANEL_BG)
        self._render_cells(cells)
        time.sleep(0.4)
        
        # Melt transition
        self._melt_transition(cells)
        
        # Exit alt screen (handled by game renderer)
        self.out.write(self._show_cursor().encode('utf-8'))
        self.out.flush()
        
        return True
    
    def _melt_transition(self, cells, duration=1.2):
        """Classic DOOM vertical column melt effect.
        
        Each column "melts" down at a different random rate.
        """
        # Create melt state for each column
        melt_heights = [0] * self.cols
        target_heights = [random.randint(self.rows // 2, self.rows) for _ in range(self.cols)]
        melt_speeds = [random.uniform(0.8, 1.5) for _ in range(self.cols)]
        
        start_time = time.perf_counter()
        
        # Capture the "final frame" (current cells) as the target
        target_cells = [row[:] for row in cells]
        
        while True:
            elapsed = time.perf_counter() - start_time
            if elapsed >= duration:
                break
            
            progress = elapsed / duration
            
            # Create melted frame
            melt_cells = self._create_empty_cells()
            
            for x in range(self.cols):
                # How far this column has melted
                melt_dist = int(target_heights[x] * min(1.0, progress * melt_speeds[x]))
                
                # Copy from target_cells with vertical offset
                for y in range(self.rows):
                    src_y = y - melt_dist
                    if src_y >= 0:
                        melt_cells[y][x] = target_cells[src_y][x]
                    else:
                        # Above the melt line - show "melting" artifacts
                        if src_y > -3:
                            artifact_char = random.choice(['░', '▒', '▓', '█', '▀', '▄'])
                            melt_cells[y][x] = (artifact_char, self.COL_BORDER_DIM, self.COL_BG)
                        else:
                            melt_cells[y][x] = target_cells[0][x]
            
            self._render_cells(melt_cells)
            time.sleep(0.01)  # ~100 FPS for smooth melt
        
        # Final frame - ensure target is shown
        self._render_cells(target_cells)
        time.sleep(0.1)


def run_loading_sequence(cols, rows, class_id, difficulty, episode, level_name, 
                          init_steps, skip_intro=False):
    """Convenience function to run loading screen.
    
    Args:
        cols, rows: terminal dimensions
        class_id: character class
        difficulty: 0/1/2
        episode: 1/2/3
        level_name: display name
        init_steps: list of (label, callable)
        skip_intro: bool
        
    Returns:
        True if completed, False if skipped
    """
    screen = LoadingScreen(cols, rows, skip_intro)
    return screen.run_loading(class_id, difficulty, episode, level_name, init_steps)


if __name__ == '__main__':
    # Demo
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--cols', type=int, default=80)
    ap.add_argument('--rows', type=int, default=30)
    ap.add_argument('--skip', action='store_true')
    args = ap.parse_args()
    
    def demo_step_1():
        time.sleep(0.15)
    def demo_step_2():
        time.sleep(0.2)
    def demo_step_3():
        time.sleep(0.1)
    def demo_step_4():
        time.sleep(0.15)
    def demo_step_5():
        time.sleep(0.1)
    
    steps = [
        ('Building raycast tables...', demo_step_1),
        ('Initializing BSP sectors...', demo_step_2),
        ('Spawning enemies (Imp/Demon)...', demo_step_3),
        ('Loading boss AI...', demo_step_4),
        ('Finalizing renderer...', demo_step_5),
    ]
    
    run_loading_sequence(args.cols, args.rows, 'marine', 1, 1, 'E1M1: PHOBOS RELAY', steps, args.skip)
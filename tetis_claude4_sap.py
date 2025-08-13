import sys
import random
import pygame
from pygame.locals import (
    K_LEFT, K_RIGHT, K_DOWN, K_UP, K_SPACE, K_ESCAPE,
    K_p, K_r, K_LCTRL, K_RCTRL, QUIT, KEYDOWN
)

# -----------------------------
# Configuration
# -----------------------------
COLS = 10
VISIBLE_ROWS = 20
HIDDEN_ROWS = 2
ROWS = VISIBLE_ROWS + HIDDEN_ROWS  # total rows including hidden spawn rows
CELL = 30
MARGIN = 16
PANEL_W = 220
FPS = 60

# Gravity / speed
START_FALL_INTERVAL = 1.0  # seconds per automatic drop at level 1
MIN_FALL_INTERVAL = 0.05
LEVEL_LINES = 10  # lines per level increase
SOFT_DROP_FACTOR = 0.12  # fraction of fall interval when holding DOWN

# Movement repeat (DAS/ARR)
DAS_MS = 150
ARR_MS = 40

# Scoring (classic style)
LINE_SCORES = {1: 100, 2: 300, 3: 500, 4: 800}

# Colors
BG = (18, 18, 24)
GRID_BG = (28, 28, 36)
GRID_LINES = (45, 45, 56)
WHITE = (240, 240, 240)
DIM = (160, 160, 180)

COLORS = {
    'I': (0, 240, 240),
    'O': (240, 240, 0),
    'T': (160, 0, 240),
    'S': (0, 240, 0),
    'Z': (240, 0, 0),
    'J': (0, 0, 240),
    'L': (240, 160, 0),
}

# 4x4 matrices for tetromino shapes (rotation state 0)
SHAPE_MATS = {
    'I': [
        [0, 0, 0, 0],
        [1, 1, 1, 1],
        [0, 0, 0, 0],
        [0, 0, 0, 0],
    ],
    'O': [
        [0, 1, 1, 0],
        [0, 1, 1, 0],
        [0, 0, 0, 0],
        [0, 0, 0, 0],
    ],
    'T': [
        [0, 1, 0, 0],
        [1, 1, 1, 0],
        [0, 0, 0, 0],
        [0, 0, 0, 0],
    ],
    'S': [
        [0, 1, 1, 0],
        [1, 1, 0, 0],
        [0, 0, 0, 0],
        [0, 0, 0, 0],
    ],
    'Z': [
        [1, 1, 0, 0],
        [0, 1, 1, 0],
        [0, 0, 0, 0],
        [0, 0, 0, 0],
    ],
    'J': [
        [1, 0, 0, 0],
        [1, 1, 1, 0],
        [0, 0, 0, 0],
        [0, 0, 0, 0],
    ],
    'L': [
        [0, 0, 1, 0],
        [1, 1, 1, 0],
        [0, 0, 0, 0],
        [0, 0, 0, 0],
    ],
}

# Basic wall-kick offsets to try when rotating
KICKS_DEFAULT = [(0, 0), (-1, 0), (1, 0), (-2, 0), (2, 0), (0, -1)]
KICKS_I = [(0, 0), (-1, 0), (1, 0), (-2, 0), (2, 0), (0, -1), (-1, -1), (1, -1)]

# -----------------------------
# Utility functions
# -----------------------------

def rotate_cw(mat):
    return [list(row) for row in zip(*mat[::-1])]


def rotate_ccw(mat):
    return [list(row) for row in zip(*mat)][::-1]


# -----------------------------
# Classes
# -----------------------------
class Tetromino:
    def __init__(self, name, x, y):
        self.name = name
        self.color = COLORS[name]
        self.matrix = [row[:] for row in SHAPE_MATS[name]]
        self.x = x  # top-left of 4x4 matrix in board coords
        self.y = y
        self.rotation = 0  # 0..3

    def cells(self, offx=0, offy=0, mat=None):
        mat = mat or self.matrix
        out = []
        for r in range(4):
            for c in range(4):
                if mat[r][c]:
                    out.append((self.x + c + offx, self.y + r + offy))
        return out

    def try_move(self, board, dx, dy):
        cs = self.cells(offx=dx, offy=dy)
        if board.can_place(cs):
            self.x += dx
            self.y += dy
            return True
        return False

    def try_rotate(self, board, clockwise=True):
        if self.name == 'O':
            return True  # O doesn't rotate visually; keep stable
        new_mat = rotate_cw(self.matrix) if clockwise else rotate_ccw(self.matrix)
        kicks = KICKS_I if self.name == 'I' else KICKS_DEFAULT
        for ox, oy in kicks:
            cs = self.cells(offx=ox, offy=oy, mat=new_mat)
            if board.can_place(cs):
                self.matrix = new_mat
                self.x += ox
                self.y += oy
                self.rotation = (self.rotation + (1 if clockwise else -1)) % 4
                return True
        return False

    def hard_drop(self, board):
        dist = 0
        while self.try_move(board, 0, 1):
            dist += 1
        return dist


class SevenBag:
    def __init__(self, seed=None):
        self.rng = random.Random(seed)
        self.bag = []

    def next_piece(self):
        if not self.bag:
            self.bag = list(SHAPE_MATS.keys())
            self.rng.shuffle(self.bag)
        return self.bag.pop()


class Board:
    def __init__(self):
        self.grid = [[None for _ in range(COLS)] for _ in range(ROWS)]

    def inside_x(self, x):
        return 0 <= x < COLS

    def inside_y(self, y):
        return y < ROWS  # allow y < 0 during spawn

    def can_place(self, cells):
        for x, y in cells:
            if not self.inside_x(x) or not self.inside_y(y):
                return False
            if y >= 0 and self.grid[y][x] is not None:
                return False
        return True

    def lock_piece(self, piece):
        for x, y in piece.cells():
            if y < 0:
                # piece locked above visible area -> game over state will be handled by spawner
                continue
            self.grid[y][x] = piece.color
        return self.clear_lines()

    def clear_lines(self):
        new_rows = []
        cleared = 0
        for r in range(ROWS):
            if all(self.grid[r][c] is not None for c in range(COLS)):
                cleared += 1
            else:
                new_rows.append(self.grid[r])
        for _ in range(cleared):
            new_rows.insert(0, [None for _ in range(COLS)])
        self.grid = new_rows
        return cleared

    def draw(self, surf, ox, oy, cell_size, rounded=True):
        # grid background
        pygame.draw.rect(surf, GRID_BG, (ox - 2, oy - 2 + HIDDEN_ROWS * cell_size, COLS * cell_size + 4, VISIBLE_ROWS * cell_size + 4), border_radius=12 if rounded else 6)
        # cells
        for r in range(HIDDEN_ROWS, ROWS):
            for c in range(COLS):
                x = ox + c * cell_size
                y = oy + r * cell_size
                clr = self.grid[r][c]
                rect = pygame.Rect(x, y, cell_size, cell_size)
                if clr is None:
                    pygame.draw.rect(surf, GRID_LINES, rect, 1, border_radius=8 if rounded else 0)
                else:
                    pygame.draw.rect(surf, clr, rect, border_radius=8 if rounded else 0)
                    pygame.draw.rect(surf, (255,255,255,40), rect, 2, border_radius=8 if rounded else 0)

    def draw_ghost(self, surf, piece, ox, oy, cell):
        ghost = Tetromino(piece.name, piece.x, piece.y)
        ghost.matrix = [row[:] for row in piece.matrix]
        ghost.hard_drop(self)
        for x, y in ghost.cells():
            if y < HIDDEN_ROWS:
                continue
            rx = ox + x * cell
            ry = oy + y * cell
            rect = pygame.Rect(rx, ry, cell, cell)
            pygame.draw.rect(surf, (80, 80, 90), rect, 1)


# -----------------------------
# Game
# -----------------------------
class TetrisGame:
    def __init__(self):
        pygame.init()
        w = MARGIN * 3 + COLS * CELL + PANEL_W
        h = MARGIN * 2 + VISIBLE_ROWS * CELL
        self.screen = pygame.display.set_mode((w, h))
        pygame.display.set_caption("Tetris 2035")
        self.clock = pygame.time.Clock()
        # Use a modern font if available, fallback to system sans-serif
        # Try modern system fonts for best appearance
        font_choices = [
            "Segoe UI",      # Windows
            "San Francisco", # macOS
            "Liberation Sans", # Linux
            "Arial",         # fallback
        ]
        # Dynamically scale font size to fit HUD and big text
        panel_width = PANEL_W - MARGIN
        hud_font_size = 28
        big_font_size = 48
        for fname in font_choices:
            try:
                font = pygame.font.SysFont(fname, hud_font_size, bold=True)
                bigfont = pygame.font.SysFont(fname, big_font_size, bold=True)
                # Shrink font if too wide for panel
                while font.size("SCORE")[0] > panel_width - 24 and hud_font_size > 16:
                    hud_font_size -= 2
                    font = pygame.font.SysFont(fname, hud_font_size, bold=True)
                while bigfont.size("999999")[0] > panel_width - 24 and big_font_size > 24:
                    big_font_size -= 2
                    bigfont = pygame.font.SysFont(fname, big_font_size, bold=True)
                self.font = font
                self.bigfont = bigfont
                break
            except:
                continue
        else:
            self.font = pygame.font.Font(None, 24)
            self.bigfont = pygame.font.Font(None, 32)

        self.board = Board()
        self.bag = SevenBag()
        self.curr = self.spawn_piece()
        self.next_name = self.bag.next_piece()

        self.score = 0
        self.lines = 0
        self.level = 1
        self.paused = False
        self.game_over = False

        self.fall_timer = 0.0
        self.left_pressed = False
        self.right_pressed = False
        self.left_timer = 0
        self.right_timer = 0

    def fall_interval(self):
        # exponential speed-up by level
        base = START_FALL_INTERVAL * (0.88 ** (self.level - 1))
        return max(MIN_FALL_INTERVAL, base)

    def spawn_piece(self):
        name = self.bag.next_piece()
        # center 4x4 matrix roughly in the middle; y starts above visible area
        x = COLS // 2 - 2
        y = -2
        piece = Tetromino(name, x, y)
        return piece

    def hold_soft_interval(self):
        return max(MIN_FALL_INTERVAL, self.fall_interval() * SOFT_DROP_FACTOR)

    def try_lock_and_spawn(self):
        cleared = self.board.lock_piece(self.curr)
        if cleared:
            self.lines += cleared
            self.score += LINE_SCORES.get(cleared, 100 * cleared)
            self.level = 1 + self.lines // LEVEL_LINES
        self.curr = Tetromino(self.next_name, COLS // 2 - 2, -2)
        self.next_name = self.bag.next_piece()
        if not self.board.can_place(self.curr.cells()):
            self.game_over = True

    def handle_keydown(self, key):
        if key == K_LEFT:
            if self.curr.try_move(self.board, -1, 0):
                pass
            self.left_pressed = True
            self.left_timer = 0
        elif key == K_RIGHT:
            if self.curr.try_move(self.board, 1, 0):
                pass
            self.right_pressed = True
            self.right_timer = 0
        elif key == K_DOWN:
            # soft step
            self.curr.try_move(self.board, 0, 1)
        elif key == K_UP:
            self.curr.try_rotate(self.board, clockwise=True)
        elif key == K_SPACE:
            self.curr.try_rotate(self.board, clockwise=False)
        elif key in (K_LCTRL, K_RCTRL):
            dropped = self.curr.hard_drop(self.board)
            self.score += max(0, dropped) * 2  # small bonus per cell hard-dropped
            self.try_lock_and_spawn()
            self.fall_timer = 0.0
        elif key == K_p:
            self.paused = not self.paused
        elif key == K_ESCAPE:
            pygame.quit()
            sys.exit(0)
        elif key == K_r and self.game_over:
            self.reset()

    def handle_keyup(self, key):
        if key == K_LEFT:
            self.left_pressed = False
            self.left_timer = 0
        elif key == K_RIGHT:
            self.right_pressed = False
            self.right_timer = 0

    def reset(self):
        self.board = Board()
        self.bag = SevenBag()
        self.curr = self.spawn_piece()
        self.next_name = self.bag.next_piece()
        self.score = 0
        self.lines = 0
        self.level = 1
        self.paused = False
        self.game_over = False
        self.fall_timer = 0.0
        self.left_pressed = self.right_pressed = False
        self.left_timer = self.right_timer = 0

    def process_events(self):
        for event in pygame.event.get():
            if event.type == QUIT:
                pygame.quit()
                sys.exit(0)
            elif event.type == KEYDOWN:
                self.handle_keydown(event.key)
            elif event.type == pygame.KEYUP:
                self.handle_keyup(event.key)

    def update_movement_repeat(self, dt_ms):
        # Handle left/right autorepeat
        keys = pygame.key.get_pressed()
        # DOWN soft-drop adjusts gravity timer only; handled in update()

        if self.left_pressed or keys[K_LEFT]:
            if not self.left_pressed:
                # transitioned from not-pressed to pressed due to polling
                self.left_pressed = True
                self.left_timer = 0
                if self.curr.try_move(self.board, -1, 0):
                    pass
            else:
                self.left_timer += dt_ms
                trigger = (self.left_timer >= DAS_MS)
                if trigger:
                    # after DAS, move every ARR
                    while self.left_timer >= DAS_MS + ARR_MS:
                        if not self.curr.try_move(self.board, -1, 0):
                            break
                        self.left_timer -= ARR_MS
                        # ensure we don't accumulate too much
                    # also perform one move when crossing DAS threshold
                    if self.left_timer >= DAS_MS:
                        if self.curr.try_move(self.board, -1, 0):
                            # set timer to DAS to require ARR to pass before next move
                            self.left_timer = DAS_MS
        else:
            self.left_pressed = False
            self.left_timer = 0

        if self.right_pressed or keys[K_RIGHT]:
            if not self.right_pressed:
                self.right_pressed = True
                self.right_timer = 0
                if self.curr.try_move(self.board, 1, 0):
                    pass
            else:
                self.right_timer += dt_ms
                if self.right_timer >= DAS_MS:
                    while self.right_timer >= DAS_MS + ARR_MS:
                        if not self.curr.try_move(self.board, 1, 0):
                            break
                        self.right_timer -= ARR_MS
                    if self.right_timer >= DAS_MS:
                        if self.curr.try_move(self.board, 1, 0):
                            self.right_timer = DAS_MS
        else:
            self.right_pressed = False
            self.right_timer = 0

    def update(self, dt):
        if self.paused or self.game_over:
            return
        # autorepeat horizontal movement
        self.update_movement_repeat(self.clock.get_time())

        # gravity
        keys = pygame.key.get_pressed()
        interval = self.hold_soft_interval() if keys[K_DOWN] else self.fall_interval()
        self.fall_timer += dt
        while self.fall_timer >= interval:
            self.fall_timer -= interval
            if not self.curr.try_move(self.board, 0, 1):
                # lock piece
                self.try_lock_and_spawn()
                break

    def draw_piece(self, surf, piece, ox, oy, cell, outline=True, rounded=True):
        for x, y in piece.cells():
            if y < HIDDEN_ROWS:
                continue
            rx = ox + x * cell
            ry = oy + y * cell
            rect = pygame.Rect(rx, ry, cell, cell)
            pygame.draw.rect(surf, piece.color, rect, border_radius=8 if rounded else 0)
            pygame.draw.rect(surf, (255,255,255,60), rect, 2, border_radius=8 if rounded else 0)

    def draw_next(self, surf, ox, oy):
        pygame.draw.rect(surf, GRID_BG, (ox, oy, PANEL_W - MARGIN, 140), border_radius=6)
        label = self.font.render("NEXT", False, WHITE)
        surf.blit(label, (int(ox + 10), int(oy + 8)))
        # draw next piece centered in a 4x4 mini-grid
        mat = SHAPE_MATS[self.next_name]
        color = COLORS[self.next_name]
        mini = 22
        start_x = ox + (PANEL_W - MARGIN - 4 * mini) // 2
        start_y = oy + 40
        for r in range(4):
            for c in range(4):
                if mat[r][c]:
                    rect = pygame.Rect(int(start_x + c * mini), int(start_y + r * mini), mini, mini)
                    pygame.draw.rect(surf, color, rect)
                    pygame.draw.rect(surf, (0, 0, 0), rect, 2)

    def draw_hud(self, surf, panel_x, top_y):
        self.draw_next(surf, panel_x, top_y)
        y = top_y + 160
        pygame.draw.rect(surf, GRID_BG, (panel_x, y, PANEL_W - MARGIN, 180), border_radius=6)
        y += 10
        surf.blit(self.font.render(f"SCORE", False, DIM), (int(panel_x + 12), int(y)))
        y += 26
        surf.blit(self.bigfont.render(f"{self.score}", False, WHITE), (int(panel_x + 12), int(y)))
        y += 46
        surf.blit(self.font.render(f"LEVEL", False, DIM), (int(panel_x + 12), int(y)))
        surf.blit(self.font.render(f"LINES", False, DIM), (int(panel_x + 120), int(y)))
        y += 24
        surf.blit(self.font.render(f"{self.level}", False, WHITE), (int(panel_x + 12), int(y)))
        surf.blit(self.font.render(f"{self.lines}", False, WHITE), (int(panel_x + 120), int(y)))

        y += 56
        pygame.draw.rect(surf, GRID_BG, (panel_x, y - 8, PANEL_W - MARGIN, 130), border_radius=6)
        surf.blit(self.font.render("CONTROLS", False, DIM), (int(panel_x + 12), int(y)))
        y += 24
        controls = [
            "←/→: Move",
            "↓: Soft drop",
            "↑: Rotate CW",
            "Space: Rotate CCW",
            "Ctrl: Hard drop",
            "P: Pause",
            "Esc: Quit",
            "R: Restart (when over)",
        ]
        for line in controls:
            surf.blit(self.font.render(line, False, WHITE), (int(panel_x + 12), int(y)))
            y += 20

    def render(self):
        # Gradient background
        for y in range(self.screen.get_height()):
            ratio = y / self.screen.get_height()
            r = int(30 * (1 - ratio) + 10 * ratio)
            g = int(30 * (1 - ratio) + 10 * ratio)
            b = int(60 * (1 - ratio) + 20 * ratio)
            pygame.draw.line(self.screen, (r, g, b), (0, y), (self.screen.get_width(), y))
        grid_x = MARGIN
        grid_y = MARGIN - HIDDEN_ROWS * CELL
        self.board.draw(self.screen, grid_x, grid_y, CELL, rounded=True)
        # ghost then current piece for clarity
        self.board.draw_ghost(self.screen, self.curr, grid_x, grid_y, CELL)
        self.draw_piece(self.screen, self.curr, grid_x, grid_y, CELL, rounded=True)
        # HUD
        panel_x = MARGIN * 2 + COLS * CELL
        self.draw_hud(self.screen, panel_x, MARGIN)

        if self.paused:
            self.draw_center_text("PAUSED", sub="Press P to resume")
        if self.game_over:
            self.draw_center_text("GAME OVER", sub="Press R to restart")

        pygame.display.flip()

    def draw_center_text(self, title, sub=""):
        w, h = self.screen.get_size()
        overlay = pygame.Surface((w, h), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 140))
        self.screen.blit(overlay, (0, 0))
        t = self.bigfont.render(title, False, WHITE)
        self.screen.blit(t, (int(w // 2 - t.get_width() // 2), int(h // 2 - t.get_height())))
        if sub:
            s = self.font.render(sub, False, WHITE)
            self.screen.blit(s, (int(w // 2 - s.get_width() // 2), int(h // 2 + 10)))

    def run(self):
        while True:
            dt = self.clock.tick(FPS) / 1000.0
            self.process_events()
            self.update(dt)
            self.render()


# -----------------------------
# Main
# -----------------------------
if __name__ == "__main__":
    game = TetrisGame()
    game.run()

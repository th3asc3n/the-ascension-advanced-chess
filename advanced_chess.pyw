from __future__ import annotations

import array
import math
import os
import random
import subprocess
import sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from threading import RLock
from functools import wraps

# Keep source launches silent too if Windows associates .pyw with python.exe.
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
if (__name__ == "__main__" and os.name == "nt" and not getattr(sys, "frozen", False)
        and os.environ.get("SDL_VIDEODRIVER") != "dummy"
        and Path(sys.executable).stem.casefold() == "python"):
    windowless_python = Path(sys.executable).with_name("pythonw.exe")
    if windowless_python.is_file():
        subprocess.Popen([str(windowless_python), str(Path(__file__).resolve()), *sys.argv[1:]],
                         creationflags=subprocess.CREATE_NO_WINDOW, close_fds=True)
        sys.exit(0)

from opening_catalog import OpeningCatalog
from position_analysis import analyse, static_score, terminal_score, meter_value, MATE, Analysis, Candidate
from move_advice import hint_text
from chess_panels import MoveHistory, button as themed_button
from opening_browser import OpeningBrowser
from puzzle_training import load_bank, prove, mates
from puzzle_coach import PuzzleCoach
from game_clock import GameClock
from chess_variants import VARIANTS, TRAINING, create as create_variant, engine_supports
from chess_rules import Adjudicator, GameResult
from chess_preferences import load_elo, save_elo, load_engine_path, save_engine_path, load_last_engine_path
from engine_paths import resolve_engine_path, engine_reference, discover_engines, picker_location, engine_is_executable
from platform_support import application_folder, font as platform_font, macos_engine_picker
from strength_levels import MIN_ELO, MAX_ELO, elo_to_slider, slider_to_elo, strength_band, native_bounds, training_error_probability
from window_startup import maximize_display

import pygame
import chess
import chess.engine

# The Ascension Advanced Chess: offline ECO lessons, compact history and automatic game endings.
# The matching 5.2.3 source was recovered from the user's rebuild kit.

VERSION = "1.1.2"
APP_TITLE = f"The Ascension Advanced Chess v{VERSION}"
APP_COPYRIGHT = "© 2026 The Ascension"

# Portable Windows diagnostic: preserves the real error if the window fails to start.
def _advanced_crash_hook(exc_type, exc_value, exc_tb):
    import traceback
    try:
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        log_dir = os.path.join(base, "The Ascension Advanced Chess")
        os.makedirs(log_dir, exist_ok=True)
        log_file = os.path.join(log_dir, "crash_report.txt")
        with open(log_file, "a", encoding="utf-8") as stream:
            stream.write(f"\n=== The Ascension Advanced Chess v{VERSION} error ===\n")
            stream.write("".join(traceback.format_exception(exc_type, exc_value, exc_tb)))
        if os.name == "nt" and os.environ.get("SDL_VIDEODRIVER") != "dummy":
            import ctypes
            ctypes.windll.user32.MessageBoxW(0,
                "The Ascension Advanced Chess could not continue. Error details saved to:\n" + log_file,
                "The Ascension Advanced Chess - Error", 0x10)
    except Exception:
        pass

sys.excepthook = _advanced_crash_hook


pygame.mixer.pre_init(44100, -16, 1, 512)
pygame.init()

APP_ICON_PATH = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / "data/app_icon.png"
APP_ICON = pygame.image.load(APP_ICON_PATH)
pygame.display.set_icon(APP_ICON)

# Stable virtual canvas. The game draws here first, then scales to the real window.
VW, VH = 1180, 880
MIN_WINDOW_W, MIN_WINDOW_H = 920, 660

_display_info = pygame.display.Info()
_desktop_w = max(1000, int(getattr(_display_info, "current_w", VW) or VW))
_desktop_h = max(760, int(getattr(_display_info, "current_h", VH) or VH))
START_W = max(MIN_WINDOW_W, min(_desktop_w - 80, int(_desktop_w * 0.94)))
START_H = max(MIN_WINDOW_H, min(_desktop_h - 120, int(_desktop_h * 0.88)))

screen = pygame.display.set_mode((START_W, START_H), pygame.RESIZABLE)
pygame.display.set_caption(APP_TITLE)
STARTUP_MAXIMIZED = maximize_display(pygame)
clock = pygame.time.Clock()
canvas = pygame.Surface((VW, VH))

board = chess.Board()
move_log: list[str] = []
rules = Adjudicator()

selected_square = None
dragging = False
drag_pos = (0, 0)
drag_piece = None
last_move = None

flipped = False
one_player = True
human_color = chess.WHITE
message = "White to move"

pending_promotion = None
promotion_buttons: list[tuple[pygame.Rect, chess.PieceType]] = []
ai_wait_frames = 0

sound_on = True
show_hints = True
game_over_sound_played = False

engine_requested = False
stockfish_engine: chess.engine.SimpleEngine | None = None
stockfish_path: str | None = None
engine_status = "Engine: Built-in AI"
engine_last_error = ""
engine_candidates: list[str] = []
engine_candidate_index = -1

undo_count = 0
engine_busy = False
advantage_score = 0.0          # -1.0 losing, 0.0 neutral, +1.0 winning from player perspective
advantage_display = 0.0        # smoothed visual bar value
advantage_source = "Built-in"
advantage_cp = 0
advantage_depth = 0
advantage_mate = None
hint_analysis = None
hint_signature = None
analysis_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="position")
analysis_future = None
analysis_request = None
analysis_pending = None
engine_lock = RLock()

current_menu = "main"          # main | puzzles | games | openings
current_game_mode = "Normal Chess"
current_puzzle = None
puzzle_solution: list[str] = []
puzzle_progress = 0
puzzle_solved = False
puzzle_bank_ready = False
game_clock = GameClock()
clock_switch_rect = pygame.Rect(242, 34, 280, 34)


# v5.2 corrected: classic filled Unicode piece silhouettes.
# Use the solid black-piece glyph shapes for both colors, then color them white/black.
# Classic Unicode chess glyphs restored from the original v5 look.
# White and black use their own traditional symbols; no vector pieces and no glyph swapping.
PIECE_UNICODE = {
    "K": "♔", "Q": "♕", "R": "♖", "B": "♗", "N": "♘", "P": "♙",
    "k": "♚", "q": "♛", "r": "♜", "b": "♝", "n": "♞", "p": "♟",
}

PIECE_VALUES = {
    chess.PAWN: 100,
    chess.KNIGHT: 320,
    chess.BISHOP: 330,
    chess.ROOK: 500,
    chess.QUEEN: 900,
    chess.KING: 0,
}


PUZZLES = []  # Fixed, exhaustively proved bank loaded from data/puzzles.json.

# ============================================================
# Sound: procedural wood-like chessboard sounds, no external wav files needed.
# ============================================================

def clamp(x, lo, hi):
    return max(lo, min(hi, x))


def _normalize_float_samples(raw, target_rms=0.18, peak_limit=0.92):
    if not raw:
        return array.array("h")
    rms = math.sqrt(sum(x * x for x in raw) / len(raw))
    if rms <= 1e-9:
        scale = 1.0
    else:
        scale = target_rms / rms
    peak = max(abs(x * scale) for x in raw) if raw else 0.0
    if peak > peak_limit:
        scale *= peak_limit / peak
    out = array.array("h")
    for x in raw:
        out.append(int(clamp(x * scale, -0.98, 0.98) * 32767))
    return out


def _noise(seed, i):
    # Deterministic rough noise without external wav files.
    n = (i * 1103515245 + seed * 12345) & 0x7fffffff
    return (n / 0x7fffffff) * 2.0 - 1.0


def make_wood_sound(kind: str = "move") -> pygame.mixer.Sound:
    sample_rate = 44100

    # Short wooden transients. These are deliberately not musical beeps.
    if kind == "move":
        duration = 0.155
        hits = [(0.000, 1.00, 118.0), (0.032, 0.46, 178.0)]
        click_gain = 0.72
        body_gain = 0.88
        target_rms = 0.176
        seed = 101
    elif kind == "capture":
        duration = 0.215
        hits = [(0.000, 1.00, 102.0), (0.046, 0.70, 156.0), (0.094, 0.50, 214.0)]
        click_gain = 0.90
        body_gain = 0.98
        target_rms = 0.176
        seed = 202
    elif kind == "check":
        duration = 0.255
        hits = [(0.000, 1.00, 125.0), (0.064, 0.58, 190.0), (0.136, 0.38, 255.0)]
        click_gain = 0.76
        body_gain = 0.86
        target_rms = 0.176
        seed = 303
    elif kind == "win":
        duration = 0.560
        hits = [(0.000, 0.70, 132.0), (0.120, 0.75, 165.0), (0.245, 0.82, 198.0), (0.370, 0.85, 246.0)]
        click_gain = 0.55
        body_gain = 0.86
        target_rms = 0.176
        seed = 404
    elif kind == "lose":
        duration = 0.620
        hits = [(0.000, 0.86, 154.0), (0.150, 0.78, 116.0), (0.325, 0.72, 82.0)]
        click_gain = 0.56
        body_gain = 0.90
        target_rms = 0.176
        seed = 505
    else:  # draw
        duration = 0.420
        hits = [(0.000, 0.78, 130.0), (0.145, 0.70, 130.0)]
        click_gain = 0.55
        body_gain = 0.84
        target_rms = 0.176
        seed = 606

    n_samples = int(sample_rate * duration)
    raw = []

    for i in range(n_samples):
        t = i / sample_rate
        s = 0.0
        for hit_time, amp, base_freq in hits:
            dt = t - hit_time
            if dt < 0.0:
                continue

            # Contact click: fast noisy impact.
            click_env = math.exp(-dt * 360.0)
            click = _noise(seed, i) * click_env * click_gain

            # Wood/body resonance: short, low, non-musical knock.
            body_env = math.exp(-dt * 38.0)
            low = math.sin(2.0 * math.pi * base_freq * dt) * 0.72
            mid = math.sin(2.0 * math.pi * (base_freq * 1.72) * dt) * 0.22
            high = math.sin(2.0 * math.pi * (base_freq * 3.15) * dt) * 0.08
            body = (low + mid + high) * body_env * body_gain

            # Tiny room/tap tail.
            tail = math.sin(2.0 * math.pi * 74.0 * dt) * math.exp(-dt * 13.0) * 0.035
            s += amp * (click + body + tail)

        # Remove harsh high edges a little and keep each sound equal-loudness normalized below.
        raw.append(s)

    samples = _normalize_float_samples(raw, target_rms=target_rms, peak_limit=0.92)
    return pygame.mixer.Sound(buffer=samples.tobytes())


SOUNDS = {
    "move": make_wood_sound("move"),
    "capture": make_wood_sound("capture"),
    "check": make_wood_sound("check"),
    "win": make_wood_sound("win"),
    "lose": make_wood_sound("lose"),
    "draw": make_wood_sound("draw"),
}


def play_sound(name: str):
    if not sound_on:
        return
    snd = SOUNDS.get(name)
    if snd:
        try:
            snd.set_volume(sound_volume_slider.volume())
        except Exception:
            pass
        snd.play()


def play_result_sound():
    global game_over_sound_played
    if game_over_sound_played or game_result() is None:
        return
    game_over_sound_played = True
    update_message()
    if advantage_source != "Final position":
        update_advantage()

    if game_result().winner is not None:
        winner = game_result().winner
        if one_player:
            play_sound("win" if winner == human_color else "lose")
        else:
            play_sound("win")
    else:
        play_sound("draw")


# ============================================================
# UI helpers
# ============================================================

def get_app_dir() -> str:
    try:
        return os.path.dirname(os.path.abspath(sys.argv[0]))
    except Exception:
        return os.getcwd()


def get_fonts(square_size: int):
    piece_font = platform_font(pygame, "Segoe UI Symbol", int(square_size * 0.76))
    ui_font = platform_font(pygame, "Consolas", 18, bold=True)
    small_font = platform_font(pygame, "Consolas", 15)
    tiny_font = platform_font(pygame, "Consolas", 13)
    return piece_font, ui_font, small_font, tiny_font


def fitted_font(text: str, max_w: int, max_h: int, start_size: int, bold: bool = False, name: str = "Consolas"):
    size = start_size
    while size >= 8:
        f = platform_font(pygame, name, size, bold=bold)
        tw, th = f.size(str(text))
        if tw <= max_w and th <= max_h:
            return f
        size -= 1
    return platform_font(pygame, name, 8, bold=bold)


def draw_text(surface, text, pos, font, color=(230, 230, 220)):
    img = font.render(str(text), True, color)
    surface.blit(img, pos)


def draw_text_fit(surface, text, rect: pygame.Rect, start_size: int, color, bold=False, center=True):
    font = fitted_font(str(text), rect.width - 6, rect.height - 4, start_size, bold=bold)
    img = font.render(str(text), True, color)
    if center:
        x = rect.centerx - img.get_width() // 2
        y = rect.centery - img.get_height() // 2
    else:
        x = rect.left
        y = rect.top
    surface.blit(img, (x, y))
    return font


def wrap_text(text, font, max_width):
    words = str(text).split()
    lines = []
    current = ""
    for word in words:
        test = word if not current else current + " " + word
        if font.size(test)[0] <= max_width:
            current = test
        else:
            if current:
                lines.append(current)
            while font.size(word)[0] > max_width and len(word) > 1:
                cut = len(word)
                while cut > 1 and font.size(word[:cut])[0] > max_width:
                    cut -= 1
                lines.append(word[:cut])
                word = word[cut:]
            current = word
    if current:
        lines.append(current)
    return lines


def draw_wrapped(surface, text, x, y, font, color, max_width, max_y):
    for line in wrap_text(text, font, max_width):
        if y + font.get_height() > max_y:
            break
        draw_text(surface, line, (x, y), font, color)
        y += font.get_height() + 3
    return y


class Button:
    def __init__(self, label, action):
        self.label = label
        self.action = action
        self.rect = pygame.Rect(0, 0, 10, 10)

    def draw(self, surf, hover=False):
        active = {"one_player": one_player, "two_players": not one_player,
                  "play_white": human_color == chess.WHITE, "play_black": human_color == chess.BLACK,
                  "sound": sound_on, "hints": show_hints,
                  "engine": bool(engine_requested and stockfish_engine and engine_supports(stockfish_engine, board))}.get(self.action, False)
        game_actions = {"game_pawns": "Pawns Only", "game_knights": "Knights Only", "game_bishops": "Bishops Only", "game_rooks": "Rooks Only", "game_queens": "Queens Only", "game_random": "Random Army"}
        if self.action.startswith("variant:") or self.action in game_actions:
            active = current_game_mode == (self.action.split(":", 1)[1] if self.action.startswith("variant:") else game_actions[self.action])
        off = self.action in ("sound", "hints", "engine") and not active
        themed_button(surf, self.rect, self.label, active, hover, off)



class EloSlider:
    def __init__(self):
        self.value = elo_to_slider(load_elo())
        self.dragging = False
        self.rect = pygame.Rect(0, 0, 10, 10)

    def elo(self):
        # Nominal difficulty; native Elo only when an external engine supports it.
        return slider_to_elo(self.value)

    def title(self):
        return strength_band(self.elo())

    def knob_x(self):
        return int(self.rect.left + (self.value / 100.0) * self.rect.width)

    def set_from_mouse(self, mx):
        t = (mx - self.rect.left) / max(1, self.rect.width)
        self.value = clamp(t, 0.0, 1.0) * 100.0

    def handle_event(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            hit = pygame.Rect(self.rect.left - 10, self.rect.top - 14, self.rect.width + 20, 34)
            if hit.collidepoint(event.pos):
                self.dragging = True
                self.set_from_mouse(event.pos[0])
                persist_difficulty()
                return True
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            was_dragging = self.dragging
            self.dragging = False
            if was_dragging:
                persist_difficulty()
                return True
        if event.type == pygame.MOUSEMOTION and self.dragging:
            self.set_from_mouse(event.pos[0])
            return True
        return False

    def draw(self, surf, font):
        label = f"ELO Level: {self.elo()} | {self.title()}"
        draw_text_fit(surf, label, pygame.Rect(self.rect.left, self.rect.top - 22, self.rect.width, 20), 14, (255, 220, 145))
        pygame.draw.line(surf, (90, 80, 60), (self.rect.left, self.rect.centery), (self.rect.right, self.rect.centery), 5)
        kx = self.knob_x()
        pygame.draw.circle(surf, (255, 190, 55), (kx, self.rect.centery), 9)
        pygame.draw.circle(surf, (255, 245, 190), (kx, self.rect.centery), 4)



class VolumeSlider:
    def __init__(self):
        self.value = 20.0
        self.dragging = False
        self.rect = pygame.Rect(0, 0, 10, 10)

    def volume(self):
        return clamp(self.value / 100.0, 0.0, 1.0)

    def knob_x(self):
        return int(self.rect.left + (self.value / 100.0) * self.rect.width)

    def set_from_mouse(self, mx):
        t = (mx - self.rect.left) / max(1, self.rect.width)
        self.value = clamp(t, 0.0, 1.0) * 100.0

    def handle_event(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            hit = pygame.Rect(self.rect.left, self.rect.top - 14, self.rect.width, 34)
            if hit.collidepoint(event.pos):
                self.dragging = True
                self.set_from_mouse(event.pos[0])
                play_sound("move")
                return True
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            if self.dragging:
                play_sound("move")
            self.dragging = False
        if event.type == pygame.MOUSEMOTION and self.dragging:
            self.set_from_mouse(event.pos[0])
            return True
        return False

    def draw(self, surf, font):
        label = f"Sound Volume: {int(self.value)}%"
        draw_text_fit(surf, label, pygame.Rect(self.rect.left - 22, self.rect.top - 22, self.rect.width + 44, 20), 14, (255, 220, 145))
        pygame.draw.line(surf, (90, 80, 60), (self.rect.left, self.rect.centery), (self.rect.right, self.rect.centery), 5)
        draw_text_fit(surf, "-", pygame.Rect(self.rect.left - 24, self.rect.top - 1, 18, 20), 20, (230, 220, 190))
        draw_text_fit(surf, "+", pygame.Rect(self.rect.right + 6, self.rect.top - 1, 18, 20), 20, (230, 220, 190))
        kx = self.knob_x()
        pygame.draw.circle(surf, (255, 190, 55), (kx, self.rect.centery), 9)
        pygame.draw.circle(surf, (255, 245, 190), (kx, self.rect.centery), 4)

elo_slider = EloSlider()
sound_volume_slider = VolumeSlider()


def persist_difficulty():
    return save_elo(elo_slider.elo())

buttons = [
    Button("New Game", "new"),
    Button("1 Player", "one_player"),
    Button("2 Players", "two_players"),
    Button("White", "play_white"),
    Button("Black", "play_black"),
    Button("Flip Board", "flip"),
    Button("Hints: On", "hints"),
    Button("Sound: On", "sound"),
    Button("Chess Engine: Built-In", "engine"),
    Button("Puzzles", "puzzles_menu"),
    Button("Games", "games_menu"),
    Button("Openings", "openings_menu"),
    Button("Force CPU", "cpu_now"),
    Button("Undo Move: 0", "undo"),
    Button("Exit", "exit"),

    Button("Mate in 1", "puzzle_mate1"),
    Button("Mate in 2", "puzzle_mate2"),
    Button("Random Puzzle", "puzzle_random"),
    Button("Show Hint", "puzzle_hint"),
    Button("Show Solution", "puzzle_solution"),

    Button("Pawns Only", "game_pawns"),
    Button("Knights Only", "game_knights"),
    Button("Bishops Only", "game_bishops"),
    Button("Rooks Only", "game_rooks"),
    Button("Queens Only", "game_queens"),
    Button("Random Army", "game_random"),

    *[Button(name, "variant:" + name) for name in VARIANTS],
    *[Button(name, "variant:" + name) for name in TRAINING],
    Button("Back / Exit Mode", "back_main"),
]

# ============================================================
# Layout / coordinates
# ============================================================

def get_layout():
    side_w = 350
    board_size = 720
    square_size = board_size // 8
    board_rect = pygame.Rect(24, 88, board_size, board_size)
    side_rect = pygame.Rect(770, 40, side_w, 800)
    return board_rect, side_rect, square_size


def screen_to_virtual(pos):
    sw, sh = screen.get_size()
    x, y = pos
    return int(x * VW / max(1, sw)), int(y * VH / max(1, sh))


def square_to_rect(square, board_rect, square_size):
    file = chess.square_file(square)
    rank = chess.square_rank(square)
    if not flipped:
        col = file
        row = 7 - rank
    else:
        col = 7 - file
        row = rank
    return pygame.Rect(board_rect.left + col * square_size, board_rect.top + row * square_size, square_size, square_size)


def mouse_to_square(pos, board_rect, square_size):
    mx, my = pos
    if not board_rect.collidepoint(mx, my):
        return None
    col = (mx - board_rect.left) // square_size
    row = (my - board_rect.top) // square_size
    if not flipped:
        file = col
        rank = 7 - row
    else:
        file = 7 - col
        rank = row
    if 0 <= file <= 7 and 0 <= rank <= 7:
        return chess.square(file, rank)
    return None


# ============================================================
# Generic UCI engine integration
# ============================================================

def engine_app_folder():
    return application_folder()


def engine_base_folder() -> str:
    return str(engine_app_folder() / "engines")


def choose_engine_executable_dialog():
    """User-approved engine selection. No broad scanning and no auto-launching."""
    app_root = engine_app_folder()
    start_dir, initial_file = picker_location(app_root, load_engine_path(), load_last_engine_path(),
                                            find_uci_engine_candidates())
    root = None
    try:
        if sys.platform == "darwin":
            path = macos_engine_picker(start_dir, initial_file).get("path", "")
        else:
            import tkinter as tk
            from tkinter import filedialog
            root = tk.Tk()
            root.withdraw()
            root.attributes("-topmost", True)
            path = filedialog.askopenfilename(
                title="Select UCI chess engine .exe" if os.name == "nt" else "Select UCI chess engine executable",
                initialdir=start_dir,
                initialfile=initial_file,
                filetypes=([("Chess engine executable", "*.exe"), ("All files", "*.*")] if os.name == "nt" else [("Executable files", "*"), ("All files", "*")]),
            )
    except Exception as e:
        set_message(f"Engine picker failed: {e}")
        return None
    finally:
        if root is not None:
            root.destroy()
    if not path:
        return None
    path = str(resolve_engine_path(path, app_root))
    if not os.path.isfile(path):
        set_message("Engine file not found.")
        return None
    if os.name == "nt" and not path.lower().endswith(".exe"):
        set_message("Choose a Windows .exe UCI engine.")
        return None
    if os.name != "nt" and not engine_is_executable(path):
        set_message("Select an executable UCI engine for this operating system.")
        return None
    return path


def find_uci_engine_candidates():
    root = engine_app_folder()
    folders = [root / "engines"]
    for value in (load_engine_path(), load_last_engine_path()):
        path = resolve_engine_path(value, root)
        if path:
            folders.append(path if path.is_dir() else path.parent)
    return [str(p) for p in discover_engines(folders, exclude=[Path(sys.executable)])]


def find_stockfish_executable():
    return next((p for p in find_uci_engine_candidates() if "stockfish" in Path(p).stem.casefold()), None)


def engine_display_name(path):
    if not path:
        return "UCI Engine"
    name = os.path.splitext(os.path.basename(path))[0]
    if stockfish_engine is not None and path == stockfish_path:
        name = str(getattr(stockfish_engine, "id", {}).get("name", name))
    if len(name) > 28:
        name = name[:25] + "..."
    return name


def hidden_engine_popen_args():
    """Prevent a UCI engine from opening its own console window on Windows."""
    if os.name == "nt" and hasattr(subprocess, "CREATE_NO_WINDOW"):
        return {"creationflags": subprocess.CREATE_NO_WINDOW}
    return {}


def serialized_engine(function):
    @wraps(function)
    def locked(*args, **kwargs):
        with engine_lock:
            return function(*args, **kwargs)
    return locked


@serialized_engine
def configure_stockfish_strength():
    if stockfish_engine is None:
        return False
    elo = elo_slider.elo()
    try:
        opts = stockfish_engine.options
        config = {}
        if "Threads" in opts:
            config["Threads"] = clamp(1, opts["Threads"].min or 1, opts["Threads"].max or 1)
        if "Hash" in opts:
            config["Hash"] = clamp(32, opts["Hash"].min or 1, opts["Hash"].max or 32)
        if "UCI_LimitStrength" in opts:
            config["UCI_LimitStrength"] = False
        if "UCI_LimitStrength" in opts and "UCI_Elo" in opts:
            uci_opt = opts["UCI_Elo"]
            lo = int(getattr(uci_opt, "min", 1320) or 1320)
            hi = int(getattr(uci_opt, "max", 3190) or 3190)
            if elo >= lo:
                config["UCI_LimitStrength"] = True
                config["UCI_Elo"] = clamp(elo, lo, hi)
            else:
                # Anchor below-range training at the weakest native target.
                # Never silently run full strength or increase Skill Level.
                config["UCI_LimitStrength"] = True
                config["UCI_Elo"] = lo
                if "Skill Level" in opts:
                    config["Skill Level"] = opts["Skill Level"].min or 0
        elif "Skill Level" in opts:
            option = opts["Skill Level"]
            config["Skill Level"] = round((option.min or 0) + elo_to_slider(elo) / 100 * ((option.max or 20) - (option.min or 0)))
        if config:
            stockfish_engine.configure(config)
        return True
    except Exception as e:
        set_engine_error(f"Engine config error: {e}")
        return False


def set_engine_error(text: str):
    global engine_last_error, engine_status, engine_requested
    engine_last_error = str(text)
    engine_status = "Engine: Built-in fallback"
    engine_requested = False


@serialized_engine
def start_engine_path(path: str):
    """Start one user-selected UCI engine hidden. Validate before marking active."""
    global stockfish_engine, stockfish_path, engine_status, engine_last_error
    stop_stockfish()
    try:
        executable = resolve_engine_path(path, engine_app_folder())
        if not executable or not executable.is_file():
            raise FileNotFoundError("Engine executable not found; select the extracted .exe")
        if os.name == "nt" and executable.suffix.casefold() != ".exe":
            raise ValueError("Select a Windows UCI engine .exe")
        stockfish_engine = chess.engine.SimpleEngine.popen_uci(str(executable), cwd=str(executable.parent),
                                                             timeout=5.0, **hidden_engine_popen_args())
        stockfish_path = str(executable)
        if not configure_stockfish_strength():
            stop_stockfish()
            return False
        engine_status = f"Engine: {engine_display_name(path)} ready"
        engine_last_error = ""
        return True
    except Exception as e:
        stockfish_engine = None
        stockfish_path = None
        engine_last_error = f"{os.path.basename(path)}: {e}"
        return False


def start_stockfish():
    return cycle_engine_mode(force_engine=True)


@serialized_engine
def stop_stockfish():
    global stockfish_engine, stockfish_path
    if stockfish_engine is not None:
        try:
            stockfish_engine.quit()
        except Exception:
            pass
    stockfish_engine = None
    stockfish_path = None


def cycle_engine_mode(force_engine: bool = False):
    """Engine button: Built-In -> user-selected hidden UCI engine -> Built-In."""
    global engine_requested, engine_status, engine_candidate_index, engine_busy
    if engine_busy:
        set_message("Engine is busy. Try again after the move finishes.")
        return False

    if engine_requested and stockfish_engine is not None:
        engine_busy = True
        try:
            stop_stockfish()
            engine_candidate_index = -1
            engine_requested = False
            engine_status = "Engine: Built-In"
            save_engine_path(None)
            set_message("Built-in AI active.")
            update_advantage()
            return True
        finally:
            engine_busy = False

    path = choose_engine_executable_dialog()
    if not path:
        engine_requested = False
        engine_status = "Engine: Built-In"
        set_message("Engine selection cancelled. Built-in AI active.")
        return False

    engine_busy = True
    try:
        if start_engine_path(path):
            engine_candidate_index = 0
            engine_requested = True
            save_engine_path(engine_reference(stockfish_path, engine_app_folder()))
            set_message(f"UCI engine active: {engine_display_name(path)}")
            update_advantage()
            play_sound("move")
            return True
        stop_stockfish()
        engine_candidate_index = -1
        engine_requested = False
        engine_status = "Engine: Built-In"
        set_message("Selected file did not answer as UCI. Built-in AI active.")
        update_advantage()
        return False
    finally:
        engine_busy = False


def load_engine_from_folder():
    return cycle_engine_mode(force_engine=True)


def open_stockfish_download():
    return cycle_engine_mode(force_engine=True)


def initialize_preferred_engine(path=None, force=False):
    global engine_requested
    if not force and pygame.display.get_driver() == "dummy":
        return False
    path = path or load_engine_path()
    if not path:
        return False
    path = resolve_engine_path(path, engine_app_folder())
    if not path.is_file():
        set_engine_error("Saved UCI engine is unavailable; built-in estimate active.")
        return False
    engine_requested = start_engine_path(path)
    return engine_requested


def strength_feedback():
    engine = stockfish_engine if engine_requested else None
    if engine is None or not engine_supports(engine, board):
        return "Strength: training estimate"
    bounds = native_bounds(engine)
    if bounds is None:
        return "Strength: engine skill estimate"
    lo, hi = bounds
    target = elo_slider.elo()
    if target < lo:
        return f"Strength: training estimate (native floor {lo})"
    if target > hi:
        return f"Strength: engine maximum {hi}"
    return f"Strength: native ELO target {target}"


@serialized_engine
def stockfish_move_if_available():
    global engine_status, engine_busy
    if not engine_requested or stockfish_engine is None or not engine_supports(stockfish_engine, board):
        return None
    if engine_busy:
        return None
    engine_busy = True
    try:
        if not configure_stockfish_strength():
            stop_stockfish()
            set_message("UCI strength configuration failed. Built-in AI active.")
            return None
        elo = elo_slider.elo()
        think_time = 0.20 + clamp((elo - 1320) / (MAX_ELO - 1320), 0.0, 1.0) * 0.80
        result = stockfish_engine.play(board, chess.engine.Limit(time=think_time), game=rules)
        engine_status = f"Engine: {engine_display_name(stockfish_path)}"
        bounds = native_bounds(stockfish_engine)
        if bounds and random.random() < training_error_probability(elo, bounds[0]):
            return random.choice(list(board.legal_moves))
        return result.move
    except Exception as e:
        set_engine_error(f"Engine play error: {e}")
        stop_stockfish()
        set_message("UCI engine stopped. Built-in AI active.")
        return None
    finally:
        engine_busy = False


# ============================================================
# Game logic
# ============================================================

def game_result():
    result = rules.result(board)
    if result is not None:
        game_clock.stop()
        return result
    if current_puzzle is None and (current_menu != "openings" or opening_browser.live):
        game_clock.settle()
        if game_clock.mode != "Off" and game_clock.flagged is not None:
            winner = not game_clock.flagged
            game_clock.stop()
            if board.has_insufficient_material(winner):
                return GameResult("Draw on time: opponent cannot checkmate.")
            return GameResult(("White" if winner else "Black") + " wins on time.", winner)
    return None


def reset_adjudication():
    global rules
    rules = Adjudicator()


def is_human_turn():
    if current_puzzle is not None and puzzle_coach.replay:
        return False
    if (game_clock.mode != "Off" and clock_enabled_here()
            and (game_clock.running is None or game_clock.pending_turn is not None)):
        return False
    if game_result() is not None:
        return False
    if current_menu == "openings":
        if opening_browser.replaying:
            return False
        if opening_browser.live:
            return not one_player or board.turn == human_color
        return (opening_browser.practice and (not one_player or board.turn == opening_browser.side)
                and opening_browser.expected_move() is not None)
    if not one_player:
        return True
    return board.turn == human_color


def update_message():
    global message
    result = game_result()
    if result is not None:
        message = result.reason
    elif board.is_check():
        side = "White" if board.turn == chess.WHITE else "Black"
        message = f"{side} to move - CHECK."
    else:
        side = "White" if board.turn == chess.WHITE else "Black"
        message = f"{side} to move."


def legal_moves_from(square):
    return [m for m in board.legal_moves if m.from_square == square]


def play_move_sound(move, was_capture):
    if game_result() is not None:
        play_result_sound()
        return
    if board.is_check():
        play_sound("check")
    elif was_capture:
        play_sound("capture")
    else:
        play_sound("move")


def make_normal_move(move):
    global last_move
    if game_result() is not None:
        update_message()
        return False
    if (game_clock.mode != "Off" and clock_enabled_here()
            and (game_clock.running is None or game_clock.pending_turn is not None)):
        set_message("Press Space to start or hand over the clock.")
        return False
    if move not in board.legal_moves:
        set_message("Illegal move")
        return False
    was_capture = board.is_capture(move)
    san = board.san(move)
    if clock_enabled_here():
        game_clock.record()
    board.push(move)
    if current_puzzle is None and (current_menu != "openings" or opening_browser.live):
        game_clock.moved(board.turn, rules.result(board) is not None)
    move_log.append(san)
    last_move = move
    if current_menu == "openings" and opening_browser.live:
        opening_browser.record_live_move()
    update_message()
    update_advantage()
    if game_result() is not None:
        play_result_sound()
    else:
        play_move_sound(move, was_capture)
    return True


def set_message(text):
    global message
    message = str(text)


def attempt_move(from_sq, to_sq):
    global pending_promotion
    if game_result() is not None:
        update_message()
        return False
    if not is_human_turn():
        set_message("Press Space to start or hand over the clock." if game_clock.mode != "Off" and clock_enabled_here()
                    and (game_clock.running is None or game_clock.pending_turn is not None) else "Computer to move.")
        return False
    if from_sq is None or to_sq is None:
        set_message("Invalid square")
        return False
    piece = board.piece_at(from_sq)
    if piece is None:
        set_message("No piece selected")
        return False
    if one_player and piece.color != human_color:
        set_message("That is the computer side.")
        return False

    promo_moves = [m for m in board.legal_moves if m.from_square == from_sq and m.to_square == to_sq and m.promotion is not None]
    if promo_moves:
        pending_promotion = (from_sq, to_sq)
        set_message("Choose promotion piece.")
        return True

    move = chess.Move(from_sq, to_sq)
    if current_menu == "openings":
        return opening_browser.attempt(move)
    if current_puzzle is not None:
        return attempt_puzzle_move(move)
    return make_normal_move(move)


def promote_to(piece_type):
    global pending_promotion
    if game_result() is not None:
        pending_promotion = None
        update_message()
        return
    if pending_promotion is None:
        return
    from_sq, to_sq = pending_promotion
    pending_promotion = None
    move = chess.Move(from_sq, to_sq, promotion=piece_type)
    if current_menu == "openings":
        opening_browser.attempt(move)
    elif current_puzzle is not None:
        attempt_puzzle_move(move)
    else:
        make_normal_move(move)


def undo_move():
    global last_move, selected_square, dragging, drag_piece, pending_promotion, game_over_sound_played, undo_count
    pending_promotion = None
    selected_square = None
    dragging = False
    drag_piece = None
    game_over_sound_played = False
    if current_menu == "openings" and not opening_browser.live:
        opening_browser.practice = False
        opening_browser.seek(opening_browser.ply - 1)
        return
    rules.clear()
    if len(board.move_stack) == 0:
        set_message("No moves to undo.")
        update_advantage()
        play_sound("move")
        return
    undo_count += 1
    pop_count = 2 if one_player and board.turn == human_color and len(board.move_stack) >= 2 else 1
    if clock_enabled_here():
        game_clock.undo(pop_count)
    for _ in range(pop_count):
        if len(board.move_stack) > 0:
            board.pop()
            if move_log:
                move_log.pop()
    last_move = board.move_stack[-1] if board.move_stack else None
    if current_puzzle is not None:
        globals()["puzzle_progress"] = len(board.move_stack)
        globals()["puzzle_solved"] = board.is_checkmate()
        puzzle_coach.cancel()
        if puzzle_coach.session:
            puzzle_coach.session.played = [m.uci() for m in board.move_stack]
    update_message()
    update_advantage()
    play_sound("move")


def reset_game():
    global selected_square, dragging, drag_piece, last_move, pending_promotion, ai_wait_frames, game_over_sound_played, undo_count
    global current_puzzle, puzzle_solution, puzzle_progress, puzzle_solved, current_game_mode, current_menu, flipped
    global board
    board = chess.Board()
    game_clock.reset()
    puzzle_coach.cancel()
    reset_adjudication()
    current_puzzle = None
    puzzle_solution = []
    puzzle_progress = 0
    puzzle_solved = False
    current_game_mode = "Normal Chess"
    current_menu = "main"
    flipped = one_player and human_color == chess.BLACK
    move_log.clear()
    selected_square = None
    dragging = False
    drag_piece = None
    last_move = None
    pending_promotion = None
    ai_wait_frames = 0
    game_over_sound_played = False
    undo_count = 0
    update_message()
    update_advantage()


def evaluate_board():
    return static_score(board)


def compute_builtin_white_score():
    return float(static_score(board))


def normalize_advantage_score(white_score_cp):
    return meter_value(white_score_cp, human_color, one_player)


def analysis_signature():
    engine = stockfish_engine if engine_requested else None
    return (type(board), board.chess960, board.root().fen(), tuple(board.move_stack), board.fen(), engine, game_result(), rules)


def analyse_snapshot(snapshot, selected_engine, source, game_context=None):
    if selected_engine is not None and not engine_supports(selected_engine, snapshot):
        selected_engine = None
    if game_context is None:
        game_context = rules
    if selected_engine is not None:
        try:
            with engine_lock:
                opts = selected_engine.options
                full = {}
                if "UCI_LimitStrength" in opts:
                    full["UCI_LimitStrength"] = False
                if "Skill Level" in opts:
                    full["Skill Level"] = opts["Skill Level"].max
                if "UCI_ShowWDL" in opts:
                    full["UCI_ShowWDL"] = True
                count = min(3, opts["MultiPV"].max or 1) if "MultiPV" in opts else 1
                infos = selected_engine.analyse(snapshot, chess.engine.Limit(time=0.5),
                                                multipv=count if count > 1 else None,
                                                options=full, info=chess.engine.INFO_ALL, game=game_context)
            if isinstance(infos, dict):
                infos = [infos]
            candidates = []
            depths = {}
            mates = {}
            for info in infos:
                pv = tuple(info.get("pv", ()))
                check = snapshot.copy()
                legal_pv = []
                for move in pv:
                    if move not in check.legal_moves:
                        break
                    legal_pv.append(move)
                    check.push(move)
                if not legal_pv or "score" not in info:
                    continue
                score = info["score"].white()
                wdl = info.get("wdl")
                white_wdl = wdl.white() if wdl is not None else None
                stats = ((white_wdl.wins, white_wdl.draws, white_wdl.losses)
                         if white_wdl is not None else None)
                move = legal_pv[0]
                candidates.append(Candidate(move, score.score(mate_score=MATE), tuple(legal_pv), stats))
                depths[move] = info.get("depth", 0)
                mates[move] = score.mate()
            if not candidates:
                raise ValueError("Engine returned no legal principal variation")
            candidates.sort(key=lambda candidate: candidate.white_cp, reverse=snapshot.turn)
            best = candidates[0]
            mate = mates[best.move]
            return Analysis(best.white_cp, depths[best.move], 0, best.move,
                            mate * 2 if mate is not None else None, tuple(candidates)), source
        except Exception:
            result = analyse(snapshot, seconds=0.5, multipv=3)
            return result, "Built-in quick estimate (UCI fallback)" if result.depth == 0 else "Built-in (UCI fallback)"
    result = analyse(snapshot, seconds=0.5, multipv=3)
    label = "Built-in variant estimate" if type(snapshot).uci_variant != "chess" else "Built-in quick estimate" if result.depth == 0 else "Built-in estimate"
    return result, label


def submit_analysis():
    global analysis_future, analysis_request, analysis_pending
    if analysis_pending is None:
        return
    signature, snapshot, selected_engine, source, game_context = analysis_pending
    analysis_pending = None
    analysis_request = signature
    analysis_future = analysis_pool.submit(analyse_snapshot, snapshot, selected_engine, source, game_context)


def update_advantage():
    global advantage_score, advantage_source, advantage_cp, advantage_depth, advantage_mate, advantage_display
    global analysis_pending, hint_analysis, hint_signature
    hint_analysis = hint_signature = None
    result = game_result()
    advantage_cp = (0 if result.winner is None else MATE if result.winner else -MATE) if result else static_score(board)
    advantage_score = normalize_advantage_score(advantage_cp)
    advantage_depth = 0
    advantage_mate = 0 if board.is_checkmate() else None
    advantage_source = "Static estimate; analyzing..."
    if result is not None:
        advantage_display = advantage_score
        advantage_source = "Final position"
        analysis_pending = None
        return
    selected_engine = stockfish_engine if engine_requested and stockfish_engine and engine_supports(stockfish_engine, board) else None
    source = engine_display_name(stockfish_path) if selected_engine else "Built-in estimate"
    analysis_pending = (analysis_signature(), board.copy(), selected_engine, source, rules)
    if analysis_future is None:
        submit_analysis()


def poll_analysis():
    global analysis_future, advantage_score, advantage_source, advantage_cp, advantage_depth, advantage_mate
    global hint_analysis, hint_signature
    if analysis_future is not None and analysis_future.done():
        try:
            result, source = analysis_future.result()
            if analysis_request == analysis_signature() and game_result() is None:
                if result.best_move not in board.legal_moves:
                    result = analyse(board, seconds=0, max_depth=0, multipv=1)
                    source = "Built-in quick estimate (analysis unavailable)"
                advantage_cp = result.white_cp
                advantage_depth = result.depth
                advantage_mate = result.mate
                advantage_score = normalize_advantage_score(advantage_cp)
                advantage_source = source
                hint_analysis = result
                hint_signature = analysis_request
        except Exception:
            # A completed worker failure must also finish the UI's pending state.
            # Never apply a failed/stale position's estimate to a newer board.
            if analysis_request == analysis_signature() and game_result() is None:
                hint_analysis = analyse(board, seconds=0, max_depth=0, multipv=1)
                hint_signature = analysis_request
                advantage_cp = hint_analysis.white_cp
                advantage_depth = hint_analysis.depth
                advantage_mate = hint_analysis.mate
                advantage_score = normalize_advantage_score(advantage_cp)
                advantage_source = "Built-in quick estimate (analysis unavailable)"
        analysis_future = None
    if analysis_future is None:
        submit_analysis()


def ai_settings_from_elo():
    elo = elo_slider.elo()
    if elo < 700:
        return 1, 0.75, 520
    if elo < 1000:
        return 1, 0.48, 310
    if elo < 1320:
        return 1, 0.28, 180
    if elo < 1600:
        return 2, 0.15, 90
    if elo < 1900:
        return 2, 0.08, 45
    return 3, 0.04, 20


def choose_builtin_ai_move():
    legal = list(board.legal_moves)
    if not legal:
        return None
    _, random_chance, _ = ai_settings_from_elo()
    # Difficulty affects opponent choices, never the advantage analysis.
    if random.random() < random_chance:
        return random.choice(legal)
    result = analyse(board, seconds=0.10 + clamp((elo_slider.elo() - 400) / 2000, 0, 1) * 0.30, max_depth=4)
    return result.best_move or legal[0]


def choose_ai_move():
    move = stockfish_move_if_available()
    if move is not None and move in board.legal_moves:
        return move
    return choose_builtin_ai_move()


def make_ai_move():
    if game_result() is not None:
        update_message()
        play_result_sound()
        return
    move = choose_ai_move()
    if move is not None:
        make_normal_move(move)
        if one_player and board.turn == human_color and game_clock.pending_turn is not None:
            game_clock.space(board.turn, game_result() is not None)
    else:
        update_message()



# ============================================================
# Puzzles, fun games, and openings
# ============================================================

def setup_variant(name):
    global board, current_game_mode, current_menu, current_puzzle, last_move, undo_count, flipped
    board = create_variant(name)
    current_game_mode, current_menu, current_puzzle = name, "games", None
    last_move, undo_count = None, 0
    flipped = one_player and human_color == chess.BLACK
    move_log.clear()
    clear_player_selection()
    reset_adjudication()
    game_clock.reset()
    puzzle_coach.cancel()
    update_message()
    update_advantage()


def clock_enabled_here():
    return current_puzzle is None and (current_menu != "openings" or opening_browser.live)


def clock_event(event):
    if not clock_enabled_here():
        return False
    if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and clock_switch_rect.collidepoint(event.pos):
        index = min(2, max(0, (event.pos[0] - clock_switch_rect.x) * 3 // clock_switch_rect.width))
        game_clock.set_mode(game_clock.MODES[index], board.turn)
        return True
    if event.type == pygame.KEYDOWN and event.key == pygame.K_SPACE and not getattr(event, "repeat", False):
        return game_clock.space(board.turn, game_result() is not None)
    return False


def draw_clock_panel(surface):
    for color, rect in ((chess.WHITE, pygame.Rect(24, 34, 200, 34)), (chess.BLACK, pygame.Rect(540, 34, 204, 34))):
        pygame.draw.rect(surface, (44, 84, 52) if game_clock.running == color else (30, 29, 26), rect, border_radius=8)
        pygame.draw.rect(surface, (170, 140, 70), rect, 1, border_radius=8)
        draw_text_fit(surface, ("White  " if color else "Black  ") + game_clock.label(color), rect, 16, (245, 230, 180))
    for index, mode in enumerate(game_clock.MODES):
        rect = pygame.Rect(clock_switch_rect.x + index * clock_switch_rect.width // 3, clock_switch_rect.y, clock_switch_rect.width // 3, 15)
        draw_text_fit(surface, mode, rect, 11, (245, 230, 180) if game_clock.mode == mode else (165, 160, 140))
    left, right, cy = clock_switch_rect.x + 46, clock_switch_rect.right - 46, clock_switch_rect.y + 25
    pygame.draw.line(surface, (80, 72, 52), (left, cy), (right, cy), 7)
    for index in range(3):
        pygame.draw.circle(surface, (170, 140, 70), (left + index * (right - left) // 2, cy), 3)
    knob_x = left + game_clock.MODES.index(game_clock.mode) * (right - left) // 2
    pygame.draw.circle(surface, (255, 202, 74), (knob_x, cy), 8)
    pygame.draw.circle(surface, (255, 235, 160), (knob_x, cy), 4)
    hint = "10 + 5 | Space: " + ("switch clock" if game_clock.mode == "Manual" else "start / pause")
    if not clock_enabled_here():
        hint = "Clock paused during study"
    draw_text_fit(surface, hint, pygame.Rect(24, 70, 720, 14), 10, (190, 181, 153))


def current_opening_name():
    entry = opening_catalog.recognize(board)
    return f"{entry.name} ({entry.eco})" if entry else ""


def opening_status_line():
    return opening_catalog.status(board)


def _san_line_from_uci(fen, moves):
    try:
        temp = chess.Board(fen)
        san_moves = []
        for u in moves:
            m = chess.Move.from_uci(u)
            if m not in temp.legal_moves:
                san_moves.append(u)
                break
            san_moves.append(temp.san(m))
            temp.push(m)
        return " ".join(san_moves)
    except Exception:
        return " ".join(moves)


def solution_text_for(puzzle=None):
    p = puzzle or current_puzzle
    if not p:
        return "No puzzle loaded."
    return "Solution: " + _san_line_from_uci(p["fen"], p.get("solution", []))


def hint_text_for(puzzle=None):
    p = puzzle or current_puzzle
    if not p:
        return "No puzzle loaded."
    try:
        idx = puzzle_progress
        if idx >= len(p.get("solution", [])):
            return "Puzzle already solved."
        temp = chess.Board(p["fen"])
        for u in p["solution"][:idx]:
            m = chess.Move.from_uci(u)
            if m in temp.legal_moves:
                temp.push(m)
        next_move = chess.Move.from_uci(p["solution"][idx])
        if next_move in temp.legal_moves:
            return "Hint: " + temp.san(next_move)
        return "Hint: " + p["solution"][idx]
    except Exception:
        try:
            return "Hint: " + p.get("solution", ["?"])[puzzle_progress]
        except Exception:
            return "Hint unavailable."


def mate_moves_for(bd):
    return [chess.Move.from_uci(token) for token in mates(bd)]


def puzzle_is_valid(p):
    try:
        return bool(prove(p["fen"], p["type"]))
    except (KeyError, ValueError):
        return False


def ensure_puzzle_bank(kind=None):
    global puzzle_bank_ready
    puzzle_bank_ready = True


def choose_puzzle(kind):
    pool = [p for p in PUZZLES if kind is None or p["type"] == kind]
    # Avoid immediate repeats while preserving the selected difficulty band.
    alternatives = [p for p in pool if p is not current_puzzle]
    pool = alternatives or pool
    near = [p for p in pool if abs(p["rating"] - elo_slider.elo()) <= 650]
    return random.choice(near or pool) if pool else None


def load_puzzle(kind: str | None = None):
    global current_puzzle, puzzle_solution, puzzle_progress, puzzle_solved, current_menu
    global selected_square, dragging, drag_piece, last_move, pending_promotion, ai_wait_frames
    global one_player, undo_count, current_game_mode, human_color, flipped
    global board
    p = choose_puzzle(kind)
    if not p:
        set_message("No valid puzzle available yet. Try Random again.")
        return
    try:
        board = chess.Board(p["fen"])
    except Exception as e:
        set_message(f"Puzzle load failed: {e}")
        return
    if not puzzle_is_valid(p):
        set_message("Rejected invalid puzzle. Try again.")
        return
    reset_adjudication()
    move_log.clear()
    current_puzzle = p
    game_clock.stop()
    puzzle_coach.loaded(p, kind)
    puzzle_solution = list(p["solution"])
    puzzle_progress = 0
    puzzle_solved = False
    current_game_mode = "Puzzle"
    one_player = True
    human_color = board.turn
    flipped = (human_color == chess.BLACK)
    selected_square = None
    dragging = False
    drag_piece = None
    last_move = None
    pending_promotion = None
    ai_wait_frames = 0
    undo_count = 0
    current_menu = "puzzles"
    set_message(f"{p['type']}: {p['name']}  Rating ~{p['rating']}. Find the move.")
    update_advantage()


def attempt_puzzle_move(move):
    return puzzle_coach.attempt(move)


def make_puzzle_cpu_reply():
    puzzle_coach.reply()


def exit_mode_to_main():
    global current_menu
    if current_puzzle is not None or current_game_mode != "Normal Chess":
        reset_game()
        current_menu = "main"
        set_message("Returned to normal chess.")
    else:
        current_menu = "main"
        update_message()


def clear_custom_board():
    global board
    board = chess.Board(None)
    game_clock.reset()
    puzzle_coach.cancel()
    board.turn = chess.WHITE
    board.castling_rights = chess.BB_EMPTY
    board.ep_square = None
    board.halfmove_clock = 0
    board.fullmove_number = 1


def place_piece(file_idx, rank_idx, piece_type, color):
    board.set_piece_at(chess.square(file_idx, rank_idx), chess.Piece(piece_type, color))


def setup_fun_game(kind: str):
    global current_game_mode, current_puzzle, puzzle_solution, puzzle_progress, puzzle_solved
    global selected_square, dragging, drag_piece, last_move, pending_promotion, ai_wait_frames, undo_count, current_menu, flipped
    current_puzzle = None
    puzzle_solution = []
    puzzle_progress = 0
    puzzle_solved = False
    current_game_mode = kind
    undo_count = 0
    move_log.clear()
    selected_square = None
    dragging = False
    drag_piece = None
    last_move = None
    pending_promotion = None
    ai_wait_frames = 0
    flipped = one_player and human_color == chess.BLACK

    clear_custom_board()
    reset_adjudication()
    place_piece(4, 0, chess.KING, chess.WHITE)
    place_piece(4, 7, chess.KING, chess.BLACK)
    if kind == "Pawns Only":
        for f in range(8):
            place_piece(f, 1, chess.PAWN, chess.WHITE)
            place_piece(f, 6, chess.PAWN, chess.BLACK)
    elif kind in ("Knights Only", "Bishops Only", "Rooks Only", "Queens Only"):
        ptype = {
            "Knights Only": chess.KNIGHT,
            "Bishops Only": chess.BISHOP,
            "Rooks Only": chess.ROOK,
            "Queens Only": chess.QUEEN,
        }[kind]
        for f in (0, 1, 2, 3, 5, 6, 7):
            place_piece(f, 0, ptype, chess.WHITE)
            place_piece(f, 7, ptype, chess.BLACK)

    current_menu = "games"
    update_message()
    set_message(f"Game mode: {kind}")
    update_advantage()


def setup_random_fun_game():
    global current_game_mode, current_puzzle, puzzle_solution, puzzle_progress, puzzle_solved
    global selected_square, dragging, drag_piece, last_move, pending_promotion, ai_wait_frames, undo_count, current_menu, flipped
    piece_pool = [chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT]
    for _ in range(80):
        clear_custom_board()
        reset_adjudication()
        place_piece(4, 0, chess.KING, chess.WHITE)
        place_piece(4, 7, chess.KING, chess.BLACK)
        for f in range(8):
            if random.random() < 0.75:
                place_piece(f, 1, chess.PAWN, chess.WHITE)
            if random.random() < 0.75:
                place_piece(f, 6, chess.PAWN, chess.BLACK)
        for f in (0, 1, 2, 3, 5, 6, 7):
            if random.random() < 0.80:
                place_piece(f, 0, random.choice(piece_pool), chess.WHITE)
            if random.random() < 0.80:
                place_piece(f, 7, random.choice(piece_pool), chess.BLACK)
        try:
            if board.status() == chess.STATUS_VALID and not board.is_check():
                break
        except Exception:
            pass
    current_puzzle = None
    puzzle_solution = []
    puzzle_progress = 0
    puzzle_solved = False
    current_game_mode = "Random Army"
    undo_count = 0
    reset_adjudication()
    move_log.clear()
    selected_square = None
    dragging = False
    drag_piece = None
    last_move = None
    pending_promotion = None
    ai_wait_frames = 0
    flipped = one_player and human_color == chess.BLACK
    current_menu = "games"
    update_message()
    set_message("Game mode: Random Army")
    update_advantage()

# ============================================================
# Buttons
# ============================================================

def clear_player_selection():
    global selected_square, dragging, drag_piece, pending_promotion, ai_wait_frames
    selected_square = drag_piece = pending_promotion = None
    dragging = False
    ai_wait_frames = 0


def button_action(action):
    global one_player, human_color, flipped, sound_on, show_hints, engine_requested, engine_status
    global current_menu
    if action == "new":
        reset_game()
    elif action == "undo":
        undo_move()
    elif action in ("one_player", "two_players", "play_white", "play_black"):
        if action in ("one_player", "two_players"):
            one_player = action == "one_player"
        else:
            human_color = action == "play_white"
        if one_player:
            flipped = human_color == chess.BLACK
        clear_player_selection()
        update_message()
        update_advantage()
    elif action == "flip":
        flipped = not flipped
    elif action == "hints":
        show_hints = not show_hints
    elif action == "sound":
        sound_on = not sound_on
        if sound_on:
            play_sound("move")
    elif action == "engine":
        cycle_engine_mode()
    elif action == "puzzles_menu":
        current_menu = "puzzles"
        set_message("Puzzles: ELO slider picks the closest valid mate puzzle.")
    elif action == "games_menu":
        current_menu = "games"
        set_message("Games: choose a fun chess setup. Back exits the current mode.")
    elif action == "openings_menu":
        opening_browser.enter()
    elif action == "back_main":
        exit_mode_to_main()
    elif action == "puzzle_mate1":
        load_puzzle("Mate in 1")
    elif action == "puzzle_mate2":
        load_puzzle("Mate in 2")
    elif action == "puzzle_random":
        load_puzzle(None)
    elif action == "puzzle_hint":
        puzzle_coach.start(hint=True)
    elif action == "puzzle_solution":
        puzzle_coach.start()
    elif action.startswith("variant:"):
        setup_variant(action.split(":", 1)[1])
    elif action == "game_pawns":
        setup_fun_game("Pawns Only")
    elif action == "game_knights":
        setup_fun_game("Knights Only")
    elif action == "game_bishops":
        setup_fun_game("Bishops Only")
    elif action == "game_rooks":
        setup_fun_game("Rooks Only")
    elif action == "game_queens":
        setup_fun_game("Queens Only")
    elif action == "game_random":
        setup_random_fun_game()
    elif action == "cpu_now":
        if game_result() is None:
            if current_puzzle is not None:
                make_puzzle_cpu_reply()
            else:
                make_ai_move()
        else:
            update_message()
    elif action == "exit":
        persist_difficulty()
        stop_stockfish()
        pygame.quit()
        sys.exit()

def visible_actions():
    if current_menu == "puzzles":
        return ["puzzle_mate1", "puzzle_mate2", "puzzle_random", "puzzle_hint", "puzzle_solution", "back_main"]
    if current_menu == "games":
        return ["game_pawns", "game_knights", "game_bishops", "game_rooks", "game_queens", "game_random"] + ["variant:" + name for name in (*VARIANTS, *TRAINING)] + ["back_main"]
    if current_menu == "openings":
        return []
    return ["new", "one_player", "two_players", "play_white", "play_black", "flip", "hints", "sound", "engine", "puzzles_menu", "games_menu", "openings_menu", "cpu_now", "undo", "exit"]

def layout_buttons(side_rect):
    x, w, top = side_rect.left + 18, side_rect.width - 36, side_rect.top
    h, gap = 27, 5
    labels = {
        "mode": "Mode: 1 Player" if one_player else "Mode: 2 Player",
        "human_color": "Human: White" if human_color else "Human: Black",
        "sound": "Sound: On" if sound_on else "Sound: Off",
        "hints": "Hints: On" if show_hints else "Hints: Off",
        "engine": "Chess Engine: " + (engine_display_name(stockfish_path) if engine_requested and stockfish_engine and engine_supports(stockfish_engine, board) else "Built-In (variant)" if type(board).uci_variant != "chess" else "Built-In"),
        "undo": f"Undo Move: {undo_count}",
        "back_main": "Back / Exit Mode",
    }
    for b in buttons:
        b.label = labels.get(b.action, b.label)
        b.rect = pygame.Rect(0, 0, 0, 0)
    sound_volume_slider.rect = pygame.Rect(0, 0, 0, 0)
    elo_slider.rect = pygame.Rect(0, 0, 0, 0)
    if current_menu == "openings":
        opening_browser.layout(side_rect)
        return
    y = top + 50
    for action in visible_actions():
        if current_menu == "main" and action in ("undo", "exit"):
            continue
        b = next(b for b in buttons if b.action == action)
        if action == "back_main":
            b.rect = pygame.Rect(x, side_rect.bottom - 60, w, h)
            continue
        if action in ("one_player", "play_white"):
            b.rect = pygame.Rect(x, y, (w - gap) // 2, h)
        elif action in ("two_players", "play_black"):
            left_w = (w - gap) // 2
            b.rect = pygame.Rect(x + left_w + gap, y, w - left_w - gap, h)
            y += h + gap
        else:
            b.rect = pygame.Rect(x, y, w, h)
            y += h + gap
    if current_menu == "main":
        sound_volume_slider.rect = pygame.Rect(x + 24, top + 428, w - 48, 18)
        elo_slider.rect = pygame.Rect(x, top + 478, w, 18)
        next(b for b in buttons if b.action == "undo").rect = pygame.Rect(x, top + 547, w, h)
        next(b for b in buttons if b.action == "exit").rect = pygame.Rect(x, top + 579, w, h)
        move_history.layout(side_rect)


# ============================================================
# Drawing
# ============================================================


def _piece_scale_point(rect, x, y, scale, offset=(0.0, 0.0)):
    ox, oy = offset
    return (int((x + ox) * rect.width * scale / 100.0), int((y + oy) * rect.height * scale / 100.0))


def _piece_scale_rect(rect, x1, y1, x2, y2, scale, offset=(0.0, 0.0)):
    ox, oy = offset
    return pygame.Rect(
        int((x1 + ox) * rect.width * scale / 100.0),
        int((y1 + oy) * rect.height * scale / 100.0),
        int((x2 - x1) * rect.width * scale / 100.0),
        int((y2 - y1) * rect.height * scale / 100.0),
    )


# Vector-piece drawing helpers removed in v5.2 FIXED.
# Piece rendering below uses the original v5 Unicode style only.

def current_hint():
    if current_puzzle is not None:
        move = puzzle_coach.cue
        return Candidate(move, 0) if move and move in board.legal_moves else None
    if (not show_hints or not is_human_turn() or pending_promotion is not None
            or hint_signature != analysis_signature() or hint_analysis is None
            or hint_analysis.best_move not in board.legal_moves):
        return None
    # Guided lessons display their recorded move; engine advice resumes in live play.
    if current_menu == "openings" and not opening_browser.live:
        return None
    return hint_analysis.candidates[0] if hint_analysis.candidates else Candidate(hint_analysis.best_move, hint_analysis.white_cp)


def draw_piece(surface, piece, rect, piece_font, turned_over=False, win_chance=None, drawn_king=False):
    """Original v5-style Unicode chess pieces.

    This intentionally removes the failed custom/vector piece set. It uses the
    original chess glyph family and original warm-white / near-black schema,
    with only a subtle offset shadow for contrast.
    """
    symbol = PIECE_UNICODE[piece.symbol()]

    if piece.color == chess.WHITE:
        color = (245, 240, 220)     # original warm-white piece color
        shadow = (30, 30, 30)       # original subtle dark shadow
    else:
        color = (25, 25, 25)        # original near-black piece color
        shadow = (225, 225, 210)    # original subtle warm shadow

    if drawn_king:
        color = (245, 55, 55)
        shadow = (55, 10, 10)

    text = piece_font.render(symbol, True, color)
    shadow_text = piece_font.render(symbol, True, shadow)

    if turned_over:
        text = pygame.transform.rotate(text, 180)
        shadow_text = pygame.transform.rotate(shadow_text, 180)

    tx = rect.centerx - text.get_width() // 2
    ty = rect.centery - text.get_height() // 2 - 2

    surface.blit(shadow_text, (tx + 2, ty + 2))
    surface.blit(text, (tx, ty))
    if win_chance is not None:
        # Clip a gold glyph to its visible bounds, filling from the top downward.
        tint = piece_font.render(symbol, True, (250, 185, 45))
        if turned_over:
            tint = pygame.transform.rotate(tint, 180)
        bounds = tint.get_bounding_rect(min_alpha=1)
        height = round(bounds.height * max(0.0, min(1.0, win_chance)))
        if height:
            region = pygame.Rect(bounds.x, bounds.y, bounds.width, height)
            surface.blit(tint, (tx + region.x, ty + region.y), region)
        badge = pygame.Rect(rect.left + 3, rect.bottom - 20, rect.width - 6, 17)
        pygame.draw.rect(surface, (30, 35, 30), badge, border_radius=4)
        draw_text_fit(surface, f"Win {win_chance:.0%}", badge, 11, (255, 220, 145))


def draw_promotion_overlay(surface):
    global promotion_buttons
    if pending_promotion is None:
        return
    overlay = pygame.Surface((VW, VH), pygame.SRCALPHA)
    overlay.fill((0, 0, 0, 165))
    surface.blit(overlay, (0, 0))
    box = pygame.Rect(VW // 2 - 220, VH // 2 - 105, 440, 210)
    pygame.draw.rect(surface, (32, 30, 26), box, border_radius=14)
    pygame.draw.rect(surface, (210, 170, 70), box, 3, border_radius=14)
    _, ui_font, small_font, _ = get_fonts(70)
    title = ui_font.render("Choose Promotion", True, (255, 220, 130))
    surface.blit(title, (box.centerx - title.get_width() // 2, box.top + 24))
    promotions = {m.promotion for m in board.legal_moves if (m.from_square, m.to_square) == pending_promotion}
    options = [(chess.piece_name(pt).title(), pt) for pt in (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT, chess.KING) if pt in promotions]
    promotion_buttons = []
    bx = box.left + 24
    by = box.top + 86
    bw = (box.width - 48 - 12 * (len(options) - 1)) // max(1, len(options))
    bh = 58
    for name, piece_type in options:
        rect = pygame.Rect(bx, by, bw, bh)
        promotion_buttons.append((rect, piece_type))
        pygame.draw.rect(surface, (68, 58, 42), rect, border_radius=10)
        pygame.draw.rect(surface, (210, 170, 70), rect, 2, border_radius=10)
        draw_text_fit(surface, name, rect.inflate(-8, -6), 15, (245, 230, 190), bold=False)
        bx += bw + 12


def draw_menu_title(surface, rect):
    draw_text_fit(surface, APP_TITLE, rect, 18, (255, 210, 90), bold=True)


def draw_advantage_bar(surface):
    global advantage_display
    # Smooth the bar so the score does not jump violently after every move.
    advantage_display += (advantage_score - advantage_display) * 0.16

    bar_rect = pygame.Rect(1130, 68, 28, 720)
    center_y = bar_rect.centery
    pygame.draw.rect(surface, (22, 22, 24), bar_rect, border_radius=9)
    pygame.draw.rect(surface, (90, 82, 62), bar_rect, 2, border_radius=9)

    # Neutral center line.
    pygame.draw.line(surface, (235, 235, 225), (bar_rect.left - 3, center_y), (bar_rect.right + 3, center_y), 2)

    fill_max = (bar_rect.height // 2) - 8
    amount = int(abs(advantage_display) * fill_max)
    if amount > 2:
        if advantage_display >= 0:
            fill = pygame.Rect(bar_rect.left + 5, center_y - amount, bar_rect.width - 10, amount)
            color = (60, 190, 96)
        else:
            fill = pygame.Rect(bar_rect.left + 5, center_y, bar_rect.width - 10, amount)
            color = (210, 58, 58)
        pygame.draw.rect(surface, color, fill, border_radius=6)

    small = platform_font(pygame, "Consolas", 11, bold=True)
    if one_player:
        top_label = "YOU+"
        bot_label = "CPU+"
    else:
        top_label = "W+"
        bot_label = "B+"
    draw_text_fit(surface, top_label, pygame.Rect(bar_rect.left - 14, bar_rect.top - 28, bar_rect.width + 28, 18), 11, (80, 230, 120))
    draw_text_fit(surface, "=", pygame.Rect(bar_rect.left - 8, center_y - 18, bar_rect.width + 16, 18), 12, (245, 245, 235))
    draw_text_fit(surface, bot_label, pygame.Rect(bar_rect.left - 14, bar_rect.bottom + 8, bar_rect.width + 28, 18), 11, (235, 82, 82))


def draw_game():
    board_rect, side_rect, square_size = get_layout()
    piece_font, ui_font, small_font, tiny_font = get_fonts(square_size)
    layout_buttons(side_rect)

    canvas.fill((18, 18, 20))
    light = (232, 216, 182)
    dark = (118, 82, 52)
    selected = (255, 215, 80)
    move_dot = (55, 140, 220)
    capture_ring = (230, 80, 80)
    last_col = (120, 180, 90)
    check_col = (255, 40, 40)
    checked_king_square = board.king(board.turn) if board.is_check() else None
    result = game_result()
    drawn_game = result is not None and result.winner is None
    if result is not None:
        clear_player_selection()
    recommendation = current_hint()

    # Board squares
    for row in range(8):
        for col in range(8):
            square = chess.square(col, 7 - row) if not flipped else chess.square(7 - col, row)
            rect = pygame.Rect(board_rect.left + col * square_size, board_rect.top + row * square_size, square_size, square_size)
            color = light if (col + row) % 2 == 0 else dark
            pygame.draw.rect(canvas, color, rect)

    # Last move
    if last_move is not None:
        for sq in [last_move.from_square, last_move.to_square]:
            rect = square_to_rect(sq, board_rect, square_size)
            overlay = pygame.Surface((square_size, square_size), pygame.SRCALPHA)
            overlay.fill((*last_col, 95))
            canvas.blit(overlay, rect.topleft)

    # The existing check cue remains; a confirmed draw marks both kings.
    king_cues = {checked_king_square} if checked_king_square is not None else set()
    if drawn_game:
        king_cues.update(sq for sq, piece in board.piece_map().items() if piece.piece_type == chess.KING)
    for king_square in king_cues:
        rect = square_to_rect(king_square, board_rect, square_size)
        overlay = pygame.Surface((square_size, square_size), pygame.SRCALPHA)
        overlay.fill((*check_col, 115))
        canvas.blit(overlay, rect.topleft)
        pygame.draw.rect(canvas, (255, 20, 20), rect, 5)

    if recommendation is not None:
        for sq in (recommendation.move.from_square, recommendation.move.to_square):
            rect = square_to_rect(sq, board_rect, square_size).inflate(-8, -8)
            pygame.draw.rect(canvas, (40, 190, 150), rect, 4, border_radius=8)
        dst = square_to_rect(recommendation.move.to_square, board_rect, square_size)
        pygame.draw.circle(canvas, (40, 190, 150), dst.center, 13, 3)

    # Selected square + optional legal move hints
    if selected_square is not None:
        rect = square_to_rect(selected_square, board_rect, square_size)
        pygame.draw.rect(canvas, selected, rect, 4)
        if show_hints:
            for move in legal_moves_from(selected_square):
                dst_rect = square_to_rect(move.to_square, board_rect, square_size)
                if board.piece_at(move.to_square) is not None:
                    pygame.draw.circle(canvas, capture_ring, dst_rect.center, square_size // 3, 5)
                else:
                    pygame.draw.circle(canvas, move_dot, dst_rect.center, max(7, square_size // 10))

    # Coordinates
    for i in range(8):
        if not flipped:
            file_label = chr(ord("a") + i)
            rank_label = str(8 - i)
        else:
            file_label = chr(ord("h") - i)
            rank_label = str(i + 1)
        draw_text(canvas, file_label, (board_rect.left + i * square_size + square_size - 18, board_rect.bottom - 22), tiny_font, (35, 35, 35))
        draw_text(canvas, rank_label, (board_rect.left + 5, board_rect.top + i * square_size + 4), tiny_font, (35, 35, 35))

    # Pieces
    for square in chess.SQUARES:
        piece = board.piece_at(square)
        if piece is None:
            continue
        if (dragging and square == selected_square) or (puzzle_coach.animation and square == puzzle_coach.animation[0].from_square):
            continue
        drawn_king = drawn_game and piece.piece_type == chess.KING
        turned = piece.piece_type == chess.KING and (drawn_king or square == checked_king_square)
        draw_piece(canvas, piece, square_to_rect(square, board_rect, square_size), piece_font, turned_over=turned,
                   win_chance=(recommendation.winning_chance(board.turn)
                               if recommendation is not None and square == recommendation.move.from_square else None),
                   drawn_king=drawn_king)

    if puzzle_coach.animation:
        move, piece, began, duration = puzzle_coach.animation
        source = square_to_rect(move.from_square, board_rect, square_size)
        target = square_to_rect(move.to_square, board_rect, square_size)
        fraction = clamp((puzzle_coach.now() - began) / duration, 0, 1)
        target_rect = source.move(round((target.x - source.x) * fraction), round((target.y - source.y) * fraction))
        draw_piece(canvas, piece, target_rect, piece_font)
    if puzzle_coach.cue:
        start = square_to_rect(puzzle_coach.cue.from_square, board_rect, square_size).center
        end = square_to_rect(puzzle_coach.cue.to_square, board_rect, square_size).center
        pygame.draw.line(canvas, (40, 178, 137), start, end, 5)
        angle = math.atan2(end[1] - start[1], end[0] - start[0])
        points = [end] + [(end[0] - 17 * math.cos(angle + delta), end[1] - 17 * math.sin(angle + delta)) for delta in (-.5, .5)]
        pygame.draw.polygon(canvas, (40, 178, 137), points)
    if dragging and drag_piece is not None:
        fake_rect = pygame.Rect(0, 0, square_size, square_size)
        fake_rect.center = drag_pos
        draw_piece(canvas, drag_piece, fake_rect, piece_font)

    pygame.draw.rect(canvas, (20, 20, 20), board_rect, 3)

    # Side menu
    pygame.draw.rect(canvas, (28, 28, 32), side_rect, border_radius=12)
    pygame.draw.rect(canvas, (75, 70, 60), side_rect, 2, border_radius=12)

    panel_clip = side_rect.inflate(-14, -14)
    old_clip = canvas.get_clip()
    canvas.set_clip(panel_clip)

    x = side_rect.left + 18
    y = side_rect.top + 14
    panel_w = side_rect.width - 36
    panel_bottom = side_rect.bottom - 14

    title_rect = pygame.Rect(x, side_rect.top + 8, panel_w, 25)
    draw_menu_title(canvas, title_rect)
    draw_text_fit(canvas, APP_COPYRIGHT, pygame.Rect(x, side_rect.bottom - 20, panel_w, 14), 10, (190, 181, 153))
    y += 31

    if current_puzzle is not None and current_menu != "openings":
        info_line = f"Puzzle: {current_puzzle['type']} ~{current_puzzle['rating']}"
    elif current_game_mode != "Normal Chess" and current_menu != "openings":
        info_line = "Game: " + current_game_mode
    else:
        info_line = opening_status_line()
    if current_menu == "main":
        draw_text_fit(canvas, opening_status_line(), pygame.Rect(x, side_rect.top + 509, panel_w, 29), 12, (255, 220, 145))
    elif current_menu != "openings":
        draw_text_fit(canvas, info_line, pygame.Rect(x, side_rect.top + 32, panel_w, 16), 12, (255, 220, 145))

    vmouse = screen_to_virtual(pygame.mouse.get_pos())
    for b in buttons:
        if b.rect.width > 0 and b.rect.height > 0:
            b.draw(canvas, b.rect.collidepoint(vmouse))

    if current_menu == "main":
        sound_volume_slider.draw(canvas, small_font)
        elo_slider.draw(canvas, small_font)

        move_history.draw(canvas, side_rect, board)
    elif current_menu == "openings":
        opening_browser.draw(canvas, side_rect)
    else:
        detail_y = side_rect.top + (674 if current_menu == "games" else 245)
        descriptions = {**VARIANTS, **TRAINING}
        detail = descriptions[current_game_mode][1] if current_game_mode in descriptions and current_menu == "games" else message
        if current_menu == "puzzles" and puzzle_coach.replay:
            detail = puzzle_coach.notation or "Replaying solution..."
        draw_wrapped(canvas, detail, x, detail_y, small_font,
                     (220, 230, 240), panel_w, side_rect.bottom - 78)
        if current_menu == "puzzles" and puzzle_coach.replay:
            draw_text_fit(canvas, "Replay loops; choose a puzzle to resume.", pygame.Rect(x, detail_y + 75, panel_w, 24), 11, (226, 190, 101))

    canvas.set_clip(old_clip)

    # Game state and analysis share the unused margin over the board.
    status_rect = pygame.Rect(board_rect.x, 5, board_rect.width, 24)
    draw_text_fit(canvas, message, status_rect, 15, (220, 230, 240))
    pov_cp = advantage_cp if not one_player or human_color else -advantage_cp
    if board.is_checkmate():
        evaluation = "Checkmate"
    elif game_result() is not None:
        result = game_result()
        evaluation = "Draw | 0.00" if result.winner is None else ("White wins" if result.winner else "Black wins")
    elif advantage_mate is not None:
        mate_sign = 1 if (advantage_cp >= 0) == (not one_player or human_color) else -1
        evaluation = (f"{'+' if mate_sign > 0 else '-'}M{(abs(advantage_mate) + 1) // 2}" if type(board).uci_variant == "chess"
                      else f"{'Your' if mate_sign > 0 else 'Opponent'} objective in {(abs(advantage_mate) + 1) // 2}")
    else:
        evaluation = f"{pov_cp / 100:+.2f} pawns"
    analysis_label = f"Advantage: {evaluation} | {advantage_source}"
    if advantage_depth:
        analysis_label += f" | depth {advantage_depth}"
    analysis_label += " | " + strength_feedback()
    if show_hints and is_human_turn() and (current_menu != "openings" or opening_browser.live):
        advice = hint_text(board, hint_analysis if hint_signature == analysis_signature() else None, opening_catalog)
        if recommendation is not None and recommendation.white_wdl is not None:
            chance = recommendation.winning_chance(board.turn)
            total = sum(recommendation.white_wdl)
            if chance is not None:
                analysis_label += f" | Model: win {chance:.0%}, draw {recommendation.white_wdl[1] / total:.0%}"
        draw_text_fit(canvas, advice, pygame.Rect(board_rect.x, 812, board_rect.width, 18), 12, (125, 230, 190))
        draw_text_fit(canvas, analysis_label, pygame.Rect(board_rect.x, 832, board_rect.width, 18), 11, (205, 198, 176))
    else:
        draw_text_fit(canvas, analysis_label, pygame.Rect(board_rect.x, 820, board_rect.width, 23), 13, (205, 198, 176))
    draw_advantage_bar(canvas)
    draw_clock_panel(canvas)

    draw_promotion_overlay(canvas)

    sw, sh = screen.get_size()
    if sw <= 0 or sh <= 0:
        return
    scaled = pygame.transform.smoothscale(canvas, (sw, sh))
    screen.blit(scaled, (0, 0))
    pygame.display.flip()


DATA_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / "data"
opening_catalog = OpeningCatalog(DATA_DIR)
move_history = MoveHistory()
opening_browser = OpeningBrowser(opening_catalog, globals())
puzzle_coach = PuzzleCoach(globals())
PUZZLES[:] = load_bank(DATA_DIR)


def advance_computer_turn():
    global ai_wait_frames
    if current_puzzle is not None:
        puzzle_coach.tick()
        if puzzle_coach.replay:
            return
    if current_menu == "openings" and opening_browser.replaying:
        opening_browser.tick()
        return
    if (game_clock.mode != "Off" and clock_enabled_here()
            and (game_clock.running is None or game_clock.pending_turn is not None)):
        ai_wait_frames = 0
        return
    if game_result() is not None or pending_promotion is not None:
        ai_wait_frames = 0
        return
    if current_menu == "openings" and not opening_browser.live:
        waiting = (one_player and opening_browser.practice and opening_browser.expected_move()
                   and board.turn != opening_browser.side)
        if waiting:
            ai_wait_frames += 1
            if ai_wait_frames >= 18:
                ai_wait_frames = 0
                opening_browser.auto_reply()
        else:
            ai_wait_frames = 0
        return
    if one_player and not is_human_turn():
        ai_wait_frames += 1
        if ai_wait_frames >= 18:
            ai_wait_frames = 0
            if current_puzzle is not None:
                make_puzzle_cpu_reply()
            else:
                make_ai_move()
    else:
        ai_wait_frames = 0


def run():
    global screen, selected_square, dragging, drag_piece, drag_pos, ai_wait_frames, current_menu
    initialize_preferred_engine()
    update_message()
    update_advantage()
    try:
        while True:
            board_rect, side_rect, square_size = get_layout()
            layout_buttons(side_rect)
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    persist_difficulty()
                    stop_stockfish()
                    pygame.quit()
                    sys.exit()

                # Important: do not recreate the display on resize/maximize.
                if event.type in (pygame.VIDEORESIZE, getattr(pygame, "WINDOWSIZECHANGED", -1)):
                    continue

                if hasattr(event, "pos"):
                    event.pos = screen_to_virtual(event.pos)

                if pending_promotion is not None:
                    if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        for rect, piece_type in promotion_buttons:
                            if rect.collidepoint(event.pos):
                                promote_to(piece_type)
                                break
                    continue

                mouse = screen_to_virtual(pygame.mouse.get_pos())
                if current_menu == "openings" and opening_browser.event(event, mouse):
                    continue
                if clock_event(event):
                    continue
                if current_menu == "main" and move_history.event(event, mouse, board, game_result()):
                    continue

                # Center mouse-wheel press also performs Undo Move and updates the Undo counter.
                # Wheel scroll up/down are button 4/5 and intentionally do not undo.
                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 2:
                    if not engine_busy:
                        undo_move()
                    else:
                        set_message("Engine is busy. Undo after the move finishes.")
                    continue

                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    clicked_button = False
                    for b in buttons:
                        if b.rect.width > 0 and b.rect.height > 0 and b.rect.collidepoint(event.pos):
                            button_action(b.action)
                            clicked_button = True
                            break
                    if clicked_button:
                        continue

                if current_menu == "main" and sound_volume_slider.handle_event(event):
                    continue

                if current_menu == "main" and elo_slider.handle_event(event):
                    continue

                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    sq = mouse_to_square(event.pos, board_rect, square_size)
                    if sq is not None:
                        piece = board.piece_at(sq)
                        if selected_square is not None and sq != selected_square:
                            moved = attempt_move(selected_square, sq)
                            if moved:
                                selected_square = None
                                dragging = False
                                drag_piece = None
                            else:
                                if piece is not None and piece.color == board.turn and is_human_turn():
                                    selected_square = sq
                                    drag_piece = piece
                                    dragging = True
                                    drag_pos = event.pos
                                else:
                                    selected_square = None
                                    dragging = False
                                    drag_piece = None
                        elif piece is not None and piece.color == board.turn and is_human_turn():
                            selected_square = sq
                            drag_piece = piece
                            dragging = True
                            drag_pos = event.pos

                elif event.type == pygame.MOUSEMOTION:
                    if dragging:
                        drag_pos = event.pos

                elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                    if dragging and selected_square is not None:
                        target_sq = mouse_to_square(event.pos, board_rect, square_size)
                        if target_sq is not None and target_sq != selected_square:
                            attempt_move(selected_square, target_sq)
                            selected_square = None
                            drag_piece = None
                        dragging = False

            poll_analysis()
            advance_computer_turn()

            play_result_sound()
            draw_game()
            clock.tick(30)
    finally:
        persist_difficulty()
        analysis_pool.shutdown(wait=True, cancel_futures=True)
        stop_stockfish()


if __name__ == "__main__":
    run()

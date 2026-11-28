"""Alphabetical opening study with the same controls and palette as play."""
import math
import pygame
import chess
from chess_panels import ScrollArea, button, font, text, wrapped, BG, EDGE, GOLD, TEXT, MUTED
from opening_catalog import history_for, move_explanation, search_key


class OpeningBrowser:
    def __init__(self, catalog, game):
        self.catalog, self.g = catalog, game
        self.query = ""
        self.results = catalog.search("")
        self.selected = None
        self.ply = 0
        self.side = chess.WHITE
        self.one_player = True
        self.practice = self.live = self.focus = self.replaying = False
        self.saved = None
        self.expanded = set()
        self.rows = []
        self.list_scroll, self.notes_scroll = ScrollArea(), ScrollArea()
        self.controls = {}
        self.search_rect = pygame.Rect(0, 0, 0, 0)
        self.note_lines = []
        self.feedback = "Select an opening; play your side or press Play."
        self.next_replay = 0
        self.rebuild_rows()

    @property
    def entry(self):
        return self.catalog.entries[self.selected] if self.selected is not None else None

    def clear_interaction(self):
        self.g.update(selected_square=None, dragging=False, drag_piece=None,
                      pending_promotion=None, ai_wait_frames=0)

    def enter(self):
        g = self.g
        self.saved = {key: g[key] for key in (
            "human_color", "one_player", "flipped", "current_game_mode", "current_puzzle",
            "puzzle_solution", "puzzle_progress", "puzzle_solved", "message", "undo_count",
            "last_move", "game_over_sound_played", "rules")}
        self.saved["board"] = g["board"].copy()
        self.saved["move_log"] = g["move_log"][:]
        self.saved_clock = g["game_clock"].snapshot()
        self.saved_clock_history = g["game_clock"].history[:]
        g["game_clock"].stop()
        g["puzzle_coach"].cancel()
        g["reset_adjudication"]()
        self.side, self.one_player = g["human_color"], g["one_player"]
        self.live = self.practice = self.focus = self.replaying = False
        g["current_menu"] = "openings"
        if self.entry:
            self.seek(self.ply, activate=False)
        else:
            self.notes([self.catalog.status(g["board"]), self.catalog.relationships(g["board"])])
            self.feedback = "Select an opening; play your side or press Play."

    def leave(self, keep=False):
        keep = keep or self.live
        self.practice = self.replaying = self.focus = False
        pygame.key.stop_text_input()
        if not keep and self.saved:
            self.g.update(self.saved)
            self.g["game_clock"].restore(self.saved_clock, resume=False)
            self.g["game_clock"].history = self.saved_clock_history
        self.saved = None
        self.g["current_menu"] = "main"
        self.clear_interaction()
        self.g["update_message"]()
        self.g["update_advantage"]()

    def choose(self, index):
        self.selected = index
        self.replaying = False
        self.practice = True
        self.seek(0)

    def notes(self, values, append=False):
        rendered = wrapped("\n".join(values), font(12), 292)
        self.note_lines = self.note_lines + rendered if append else rendered
        self.notes_scroll.content = len(self.note_lines) * 16 + 10
        self.notes_scroll.bottom()

    def seek(self, ply, activate=True):
        if not self.entry:
            return
        self.ply = max(0, min(len(self.entry.moves), ply))
        self.live = activate and not self.replaying and self.ply == len(self.entry.moves)
        self.practice = activate and not self.live and not self.replaying
        bd, log = chess.Board(), []
        # Concise family history; the complete opening name remains in the list.
        notes = [self.entry.name, history_for(self.entry).split(". ")[0] + ".", self.entry.pgn]
        for move in self.entry.moves[:self.ply]:
            notes.append(move_explanation(bd, move))
            log.append(bd.san(move))
            bd.push(move)
        notes += [self.catalog.status(bd), self.catalog.relationships(bd, self.entry)]
        self.g.update(board=bd, move_log=log, current_puzzle=None, current_game_mode="Normal Chess",
                      human_color=self.side, one_player=self.one_player, flipped=self.side == chess.BLACK,
                      last_move=bd.peek() if bd.move_stack else None, game_over_sound_played=False)
        self.g["reset_adjudication"]()
        self.g["game_clock"].reset()
        self.clear_interaction()
        self.g["update_message"]()
        self.notes(notes)
        self.feedback = "Line complete; continue playing here." if self.live else "Play your side; replies follow automatically."
        self.g["update_advantage"]()

    def record_live_move(self):
        bd = self.g["board"]
        if bd.move_stack:
            before = bd.copy()
            move = before.pop()
            self.notes([move_explanation(before, move), self.catalog.status(bd), self.catalog.relationships(bd, self.entry)], append=True)
        self.feedback = "White to move." if bd.turn else "Black to move."

    def expected_move(self):
        return self.entry.moves[self.ply] if self.entry and self.ply < len(self.entry.moves) else None

    def attempt(self, move):
        result = self.g["game_result"]()
        if result is not None:
            self.feedback = result.reason
            return False
        if self.replaying or move not in self.g["board"].legal_moves:
            return False
        if self.live:
            return self.g["make_normal_move"](move)
        if not self.entry:
            return False
        if move == self.expected_move():
            self.seek(self.ply + 1)
            self.g["play_sound"]("move")
            return True
        self.feedback = "This line: " + self.g["board"].san(self.expected_move())
        return False

    def auto_reply(self):
        if (self.one_player and self.practice and self.expected_move()
                and self.g["board"].turn != self.side and not self.replaying
                and self.g["game_result"]() is None):
            self.seek(self.ply + 1)

    def tick(self):
        if not self.replaying or not self.entry:
            return
        now = pygame.time.get_ticks()
        if now >= self.next_replay:
            self.seek(0 if self.ply >= len(self.entry.moves) else self.ply + 1, activate=False)
            self.next_replay = now + (1800 if self.ply >= len(self.entry.moves) else 1100)
            self.feedback = "Opening replay; press Pause to play."

    def rebuild_rows(self):
        groups = {}
        for index in self.results:
            letter = search_key(self.catalog.entries[index].name)[0].upper()
            groups.setdefault(letter, []).append(index)
        self.rows = []
        for letter in sorted(groups):
            expanded = bool(self.query) or letter in self.expanded
            self.rows.append(("letter", letter, len(groups[letter]), 26))
            if expanded:
                self.rows.extend(("entry", index, None, 38) for index in groups[letter])
        self.list_scroll.content = sum(row[3] for row in self.rows)
        self.list_scroll.clamp()

    def filter(self):
        self.results = self.catalog.search(self.query)
        self.list_scroll.offset = 0
        self.rebuild_rows()

    def layout(self, panel):
        x, top, w = panel.x + 18, panel.top, panel.width - 36
        half = (w - 6) // 2
        self.controls = {
            "play_white": pygame.Rect(x, top + 50, half, 27),
            "play_black": pygame.Rect(x + half + 6, top + 50, w - half - 6, 27),
            "prev": pygame.Rect(x, top + 400, 76, 27),
            "next": pygame.Rect(x + 82, top + 400, 76, 27),
            "play": pygame.Rect(x + 164, top + 400, 100, 27),
            "restart": pygame.Rect(x + 270, top + 400, w - 270, 27),
            "back": pygame.Rect(x, panel.bottom - 60, w, 27),
        }
        self.search_rect = pygame.Rect(x, top + 86, w, 29)
        self.list_scroll.rect = pygame.Rect(x, top + 140, w, 250)
        self.list_scroll.clamp()
        self.notes_scroll.rect = pygame.Rect(x, top + 482, w, panel.height - 554)
        self.notes_scroll.clamp()

    def draw(self, surf, panel):
        self.layout(panel)
        labels = {"play_white": "White", "play_black": "Black", "back": "Back / Exit Mode",
                  "prev": "< Back", "next": "Next >", "play": "Pause" if self.replaying else "Play", "restart": ""}
        for key, label in labels.items():
            active = {"play_white": self.side == chess.WHITE, "play_black": self.side == chess.BLACK, "play": self.replaying}.get(key, False)
            button(surf, self.controls[key], label, active)
        cx, cy = self.controls["restart"].center
        pygame.draw.arc(surf, GOLD, (cx - 7, cy - 7, 14, 14), .4, math.tau - .5, 2)
        pygame.draw.polygon(surf, GOLD, [(cx + 7, cy - 5), (cx + 1, cy - 7), (cx + 5, cy)])
        pygame.draw.rect(surf, BG, self.search_rect, border_radius=5)
        pygame.draw.rect(surf, GOLD if self.focus else EDGE, self.search_rect, 1, border_radius=5)
        old = surf.get_clip()
        surf.set_clip(self.search_rect.inflate(-10, -4))
        value = self.query or "Search name, ECO or moves..."
        text(surf, value + ("|" if self.focus and pygame.time.get_ticks() % 1000 < 500 else ""), self.search_rect.move(7, 7), 13, TEXT if self.query else MUTED)
        surf.set_clip(old)
        text(surf, f"{len(self.results):,} openings | A–Z groups", pygame.Rect(panel.x + 18, panel.top + 120, 314, 16), 12, MUTED)
        pygame.draw.rect(surf, BG, self.list_scroll.rect, border_radius=5)
        surf.set_clip(self.list_scroll.rect.inflate(-3, -1))
        y = self.list_scroll.rect.top - self.list_scroll.offset
        for kind, value, count, height in self.rows:
            if y + height >= self.list_scroll.rect.top and y < self.list_scroll.rect.bottom:
                rect = pygame.Rect(self.list_scroll.rect.x + 2, y + 1, self.list_scroll.rect.width - 12, height - 2)
                if kind == "letter":
                    button(surf, rect, ("− " if self.query or value in self.expanded else "+ ") + value + f"  ({count})")
                else:
                    entry = self.catalog.entries[value]
                    if value == self.selected:
                        pygame.draw.rect(surf, (44, 84, 52), rect, border_radius=6)
                        pygame.draw.rect(surf, (170, 140, 70), rect, 2, border_radius=6)
                    for line, name in enumerate(wrapped(entry.name, font(12), rect.width - 47)[:2]):
                        text(surf, name, pygame.Rect(rect.x + 6, y + 3 + line * 15, 245, 16), 12)
                    text(surf, entry.eco, pygame.Rect(rect.right - 35, y + 11, 32, 17), 11, GOLD)
            y += height
            if y > self.list_scroll.rect.bottom:
                break
        if not self.results:
            text(surf, "No matching openings", self.list_scroll.rect.move(10, 15), 13, MUTED)
        surf.set_clip(old)
        pygame.draw.rect(surf, EDGE, self.list_scroll.rect, 1, border_radius=5)
        self.list_scroll.draw(surf)
        bd, move = self.g["board"], self.expected_move()
        label = ("White" if bd.turn else "Black") + ": " + bd.san(move) if move and move in bd.legal_moves else "Play freely here." if self.live else "Choose an opening."
        text(surf, label, pygame.Rect(panel.x + 18, panel.top + 435, 314, 17), 13, GOLD)
        text(surf, self.feedback, pygame.Rect(panel.x + 18, panel.top + 458, 314, 17), 11, MUTED)
        pygame.draw.rect(surf, BG, self.notes_scroll.rect, border_radius=5)
        surf.set_clip(self.notes_scroll.rect.inflate(-8, -4))
        for index, value in enumerate(self.note_lines):
            y = self.notes_scroll.rect.top + 5 + index * 16 - self.notes_scroll.offset
            if y + 16 >= self.notes_scroll.rect.top and y < self.notes_scroll.rect.bottom:
                text(surf, value, pygame.Rect(self.notes_scroll.rect.x + 6, y, 300, 16), 12)
        surf.set_clip(old)
        pygame.draw.rect(surf, EDGE, self.notes_scroll.rect, 1, border_radius=5)
        self.notes_scroll.draw(surf)

    def event(self, event, mouse):
        if self.list_scroll.event(event, mouse) or self.notes_scroll.event(event, mouse):
            return True
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.focus = self.search_rect.collidepoint(event.pos)
            if self.focus:
                pygame.key.start_text_input()
                return True
            pygame.key.stop_text_input()
            for key, rect in self.controls.items():
                if not rect.collidepoint(event.pos):
                    continue
                if key == "back":
                    self.leave()
                elif key in ("play_white", "play_black"):
                    self.g["button_action"](key)
                    self.side = self.g["human_color"]
                elif key == "play" and self.entry:
                    self.replaying = not self.replaying
                    self.practice = not self.replaying and not self.live
                    self.next_replay = 0
                    if self.replaying:
                        self.seek(0, activate=False)
                elif key in ("prev", "next", "restart") and self.entry:
                    self.replaying = False
                    self.seek(0 if key == "restart" else self.ply + (1 if key == "next" else -1))
                return True
            if self.list_scroll.rect.collidepoint(event.pos):
                target = event.pos[1] - self.list_scroll.rect.top + self.list_scroll.offset
                for kind, value, _, height in self.rows:
                    if 0 <= target < height:
                        if kind == "entry":
                            self.choose(value)
                        else:
                            self.expanded.symmetric_difference_update({value})
                            self.rebuild_rows()
                        break
                    target -= height
                return True
        if event.type == pygame.TEXTINPUT and self.focus:
            self.query = (self.query + event.text)[:120]
            self.filter()
            return True
        if event.type == pygame.KEYDOWN:
            if self.focus:
                if event.key == pygame.K_BACKSPACE:
                    self.query = self.query[:-1]
                    self.filter()
                elif event.key == pygame.K_ESCAPE:
                    self.focus = False
                    pygame.key.stop_text_input()
                elif event.key == pygame.K_a and event.mod & pygame.KMOD_CTRL:
                    self.query = ""
                    self.filter()
                elif event.key == pygame.K_v and event.mod & pygame.KMOD_CTRL:
                    try:
                        self.query = (self.query + " ".join(pygame.scrap.get_text().split()))[:120]
                    except pygame.error:
                        pass
                    self.filter()
                elif event.key == pygame.K_RETURN and self.results:
                    self.choose(self.results[0])
                    self.focus = False
                    pygame.key.stop_text_input()
                return True
            if event.key in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_HOME) and self.entry:
                self.replaying = False
                self.seek(0 if event.key == pygame.K_HOME else self.ply + (1 if event.key == pygame.K_RIGHT else -1))
                return True
            if event.key == pygame.K_ESCAPE:
                self.leave()
                return True
        return False

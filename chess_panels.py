"""Compact, clipped and scrollable Pygame study/history panels."""
from __future__ import annotations
import io
import math
import pygame
from platform_support import font as platform_font
import chess
import chess.pgn

from opening_catalog import history_for, move_explanation, search_key

TEXT = (235, 227, 204)
MUTED = (174, 186, 190)
GOLD = (226, 190, 101)
EDGE = (112, 99, 65)
BG = (21, 23, 27)


def font(size=13, bold=False):
    return platform_font(pygame, "Consolas", size, bold=bold)


def text(surf, value, rect, size=13, color=TEXT, center=False):
    f = font(size)
    img = f.render(str(value), True, color)
    surf.blit(img, img.get_rect(center=rect.center) if center else rect.topleft)


def wrapped(value, f, width):
    lines = []
    for paragraph in str(value).split("\n"):
        line = ""
        for word in paragraph.split():
            if line and f.size(line + " " + word)[0] > width:
                lines.append(line)
                line = ""
            while f.size(word)[0] > width and len(word) > 1:
                cut = len(word) - 1
                while cut > 1 and f.size(word[:cut])[0] > width:
                    cut -= 1
                lines.append(word[:cut])
                word = word[cut:]
            line = (line + " " + word).strip()
        lines.append(line)
    return lines


def button(surf, rect, label, active=False, hover=False, off=False):
    bg = ((58, 108, 68) if hover else (44, 84, 52)) if active else ((76, 68, 52) if hover else (56, 52, 42))
    if off:
        bg = (118, 72, 56) if hover else (92, 58, 46)
    pygame.draw.rect(surf, bg, rect, border_radius=8)
    pygame.draw.rect(surf, (170, 140, 70), rect, 2, border_radius=8)
    size = 15
    while size > 10 and font(size).size(label)[0] > rect.width - 8:
        size -= 1
    text(surf, label, rect, size, (245, 230, 180), center=True)


class ScrollArea:
    def __init__(self):
        self.rect = pygame.Rect(0, 0, 0, 0)
        self.offset = 0
        self.content = 0
        self.dragging = False

    @property
    def maximum(self):
        return max(0, self.content - self.rect.height)

    def clamp(self):
        self.offset = max(0, min(self.maximum, self.offset))

    def bottom(self):
        self.offset = self.maximum

    def thumb(self):
        h = max(20, int(self.rect.height * self.rect.height / max(1, self.content)))
        h = min(h, self.rect.height)
        travel = self.rect.height - h
        y = self.rect.top + int(travel * self.offset / max(1, self.maximum))
        return pygame.Rect(self.rect.right - 7, y, 6, h)

    def draw(self, surf):
        if self.maximum:
            pygame.draw.rect(surf, (45, 46, 46), (self.rect.right - 7, self.rect.top, 6, self.rect.height), border_radius=3)
            pygame.draw.rect(surf, EDGE, self.thumb(), border_radius=3)

    def event(self, event, mouse):
        if event.type == pygame.MOUSEWHEEL and self.rect.collidepoint(mouse):
            self.offset -= event.y * 36
            self.clamp()
            return True
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            track = pygame.Rect(self.rect.right - 10, self.rect.top, 10, self.rect.height)
            if self.maximum and track.collidepoint(event.pos):
                self.dragging = True
                self._from_y(event.pos[1])
                return True
        if event.type == pygame.MOUSEMOTION and self.dragging:
            self._from_y(event.pos[1])
            return True
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            was_dragging = self.dragging
            self.dragging = False
            return was_dragging
        return False

    def _from_y(self, y):
        thumb_h = self.thumb().height
        self.offset = int((y - self.rect.top - thumb_h / 2) /
                          max(1, self.rect.height - thumb_h) * self.maximum)
        self.clamp()


class MoveHistory:
    def __init__(self):
        self.collapsed = False
        self.scroll = ScrollArea()
        self.signature = None
        self.rows = []
        self.copy_rect = pygame.Rect(0, 0, 0, 0)
        self.toggle_rect = self.copy_rect.copy()
        self.copied_until = 0

    def pgn(self, board, result=None):
        game = chess.pgn.Game.from_board(board)
        if result is not None:
            game.headers["Result"] = result.pgn
        custom_start = board.root().fen() != chess.STARTING_FEN
        return game.accept(chess.pgn.StringExporter(headers=custom_start, variations=False, comments=False))

    def refresh(self, board):
        signature = (board.root().fen(), tuple(board.move_stack))
        if signature == self.signature:
            return
        self.signature = signature
        self.rows = []
        replay = board.root()
        for move in board.move_stack:
            number = replay.fullmove_number
            if not self.rows or self.rows[-1][0] != number:
                self.rows.append([number, "", ""])
            self.rows[-1][1 if replay.turn else 2] = replay.san(move)
            replay.push(move)
        self.scroll.content = max(1, len(self.rows)) * 22 + 4
        self.scroll.bottom()

    def layout(self, panel):
        width = panel.width - 36
        bottom = panel.bottom - 36
        self.scroll.rect = pygame.Rect(panel.left + 18, bottom - 54, width, 54)
        header_y = bottom - (24 if self.collapsed else 78)
        self.toggle_rect = pygame.Rect(panel.left + 18, header_y, width - 32, 22)
        self.copy_rect = pygame.Rect(panel.right - 46, header_y, 28, 22)

    def draw(self, surf, panel, board):
        self.layout(panel)
        self.refresh(board)
        button(surf, self.toggle_rect, ("+" if self.collapsed else "-") + " History")
        button(surf, self.copy_rect, "")
        icon = self.copy_rect.move(8, 5)
        if pygame.time.get_ticks() < self.copied_until:
            text(surf, "OK", self.copy_rect, 12, GOLD, True)
        else:
            pygame.draw.rect(surf, GOLD, (icon.x, icon.y, 9, 11), 1)
            pygame.draw.rect(surf, GOLD, (icon.x + 3, icon.y - 2, 9, 11), 1)
        if self.collapsed:
            return
        pygame.draw.rect(surf, BG, self.scroll.rect, border_radius=4)
        old = surf.get_clip()
        surf.set_clip(self.scroll.rect.inflate(-4, -2))
        for i, row in enumerate(self.rows):
            y = self.scroll.rect.top + 3 + i * 22 - self.scroll.offset
            if y + 22 < self.scroll.rect.top or y > self.scroll.rect.bottom:
                continue
            if i % 2 == 0:
                pygame.draw.rect(surf, (30, 32, 35), (self.scroll.rect.x, y - 1, self.scroll.rect.width, 22))
            for value, x in zip((str(row[0]) + ".", row[1], row[2]), (8, 51, 177)):
                text(surf, value, pygame.Rect(self.scroll.rect.x + x, y, 100, 20), 14)
        surf.set_clip(old)
        pygame.draw.rect(surf, EDGE, self.scroll.rect, 1, border_radius=4)
        self.scroll.draw(surf)

    def event(self, event, mouse, board, result=None):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.toggle_rect.collidepoint(event.pos):
                self.collapsed = not self.collapsed
                return True
            if self.copy_rect.collidepoint(event.pos):
                try:
                    # SDL's clipboard survives app shutdown on Windows.
                    pygame.scrap.put_text(self.pgn(board, result))
                    self.copied_until = pygame.time.get_ticks() + 1400
                except pygame.error:
                    return False
                return True
        if not self.collapsed:
            return self.scroll.event(event, mouse)
        return False

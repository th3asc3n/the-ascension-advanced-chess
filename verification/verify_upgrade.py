"""Check the installed executable's UI loop without any desktop input."""
import io
import json
from pathlib import Path
import sys
import time
from unittest.mock import patch

import frozen_app as frozen
from frozen_app import chess, pygame, passed, REPORT, OUTPUT


class Finished(Exception):
    pass


def verify(game):
    browser, history = game.opening_browser, game.move_history
    pointer = [0, 0]
    clipboard = {"text": ""}
    frames = 0

    def screen_point(point):
        w, h = game.screen.get_size()
        return (round(point[0] * w / game.VW), round(point[1] * h / game.VH))

    def click(rect):
        point = screen_point(rect.center)
        pointer[:] = point
        return [pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=point),
                pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=point)]

    def action(name):
        return click(next(button.rect for button in game.buttons if button.action == name))

    def control(name):
        return click(browser.controls[name])

    def drag(move):
        if isinstance(move, str):
            move = chess.Move.from_uci(move)
        br, _, size = game.get_layout()
        start = screen_point(game.square_to_rect(move.from_square, br, size).center)
        end = screen_point(game.square_to_rect(move.to_square, br, size).center)
        pointer[:] = end
        return [pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=start),
                pygame.event.Event(pygame.MOUSEMOTION, pos=end, rel=(0, 0), buttons=(1, 0, 0)),
                pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=end)]

    def save(name):
        pygame.image.save(game.canvas, str(OUTPUT / (name + ".png")))

    def until(predicate, limit=150):
        for _ in range(limit):
            if predicate():
                return
            yield []
        raise AssertionError("Timed out waiting for a background UI state")

    def finish_lesson():
        for _ in range(300):
            if browser.live:
                return
            expected = browser.expected_move()
            if game.is_human_turn() and expected:
                yield drag(expected)
            else:
                yield []
        raise AssertionError("Lesson did not finish")

    def scenarios():
        game.one_player, game.human_color = True, chess.WHITE
        game.reset_game()
        game.sound_on = False
        yield []
        assert game.APP_TITLE == "The Ascension Advanced Chess v1.1.2"
        assert game.APP_COPYRIGHT == "© 2026 The Ascension"
        passed("New title and copyright replace the old branding")
        yield from until(lambda: game.current_hint() is not None)
        first = game.current_hint()
        assert first.move in game.board.legal_moves
        assert first.winning_chance(chess.WHITE) is None
        save("main-engine-hint")
        passed("Built-in engine provides one legal best-move hint without a false percentage")
        br, _, size = game.get_layout()
        yield click(game.square_to_rect(chess.E2, br, size))
        save("selected-legal-hints")
        assert game.selected_square == chess.E2
        before = pygame.image.tobytes(game.canvas.subsurface(br), "RGB")
        yield action("hints")
        assert not game.show_hints and game.current_hint() is None
        assert pygame.image.tobytes(game.canvas.subsurface(br), "RGB") != before
        yield action("hints")
        passed("Existing Hints toggle controls both recommendation and legal-move markers")

        game.board = chess.Board("r2q2k1/3p2p1/bp2p3/p1pnN1rp/P1PP2P1/1P2PP1P/3BQ3/R4RK1 w - - 1 21")
        game.reset_adjudication()
        game.clear_player_selection()
        game.update_message()
        game.update_advantage()
        yield from until(lambda: game.current_hint() is not None)
        assert game.current_hint().move in game.board.legal_moves
        assert "Analyzing" not in game.hint_text(game.board, game.hint_analysis)
        save("reported-middlegame-recommendation-fixed")
        passed("The exact reported middlegame finishes analysis with a legal recommendation")
        yield click(game.square_to_rect(chess.E5, br, size))
        for flipped in (False, True):
            assert game.selected_square == chess.E5 and game.flipped == flipped
            for move in game.legal_moves_from(chess.E5):
                if not game.board.is_capture(move):
                    rect = game.square_to_rect(move.to_square, br, size)
                    assert tuple(game.canvas.get_at(rect.center))[:3] == (55, 140, 220)
            save("reported-middlegame-legal-moves-" + str(flipped))
            if not flipped:
                yield action("flip")
        passed("Selected-piece legal destinations remain visible with both board orientations")
        yield action("new")
        yield action("play_black")
        assert game.flipped and game.human_color == chess.BLACK
        yield from until(lambda: game.board.turn == chess.BLACK)
        assert len(game.board.move_stack) == 1
        save("black-facing-board")
        passed("Black choice flips the board and computer makes White's first move")

        yield action("two_players")
        yield action("new")
        for move in ("e2e4", "e7e5", "g1f3"):
            assert game.is_human_turn()
            yield drag(move)
        count = len(game.board.move_stack)
        for _ in range(25):
            yield []
        assert len(game.board.move_stack) == count == 3
        passed("Both humans move on their turns and CPU stays idle in two-player mode")
        yield action("cpu_now")
        assert len(game.board.move_stack) == count + 1
        for _ in range(25):
            yield []
        assert len(game.board.move_stack) == count + 1
        passed("Force CPU makes exactly one move in a two-player game")

        game.reset_game()
        for san in "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7 Re1 b5 Bb3 d6 c3 O-O".split():
            assert game.make_normal_move(game.board.parse_san(san))
        history.collapsed = False
        yield []
        assert history.scroll.maximum > 0 and history.scroll.offset > 0
        yield click(history.copy_rect)
        exported = chess.pgn.read_game(io.StringIO(clipboard["text"]))
        assert tuple(exported.mainline_moves()) == tuple(game.board.move_stack)
        (OUTPUT / "copied-history.pgn").write_text(clipboard["text"], encoding="utf-8")
        passed("History copy exports replayable PGN through an isolated clipboard adapter")
        old_offset = history.scroll.offset
        pointer[:] = screen_point(history.scroll.rect.center)
        yield [pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=2)]
        assert history.scroll.offset < old_offset
        save("history-scrolled")
        yield click(history.toggle_rect)
        assert history.collapsed
        yield click(history.toggle_rect)
        assert not history.collapsed
        passed("History scrolls inside its panel and can be minimized and restored")

        yield action("openings_menu")
        yield click(browser.search_rect)
        yield [pygame.event.Event(pygame.TEXTINPUT, text="Italian Game")]
        assert browser.results
        assert all(all(word in browser.catalog.entries[i].name.casefold() for word in ("italian", "game"))
                   for i in browser.results), {
            "query": browser.query, "focus": browser.focus,
            "first_results": [browser.catalog.entries[i].name for i in browser.results[:6]]}
        pointer[:] = screen_point(browser.list_scroll.rect.center)
        yield [pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=-3)]
        assert browser.list_scroll.offset > 0
        yield [pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=99)]
        assert browser.list_scroll.offset == 0
        target = next(i for i in browser.results if browser.catalog.entries[i].name == "Italian Game")
        row_y = 0
        for kind, value, _, height in browser.rows:
            if kind == "entry" and value == target:
                break
            row_y += height
        yield click(pygame.Rect(browser.list_scroll.rect.x + 4,
                               browser.list_scroll.rect.y + row_y, 280, 36))
        assert browser.entry.name == "Italian Game"
        save("opening-search")
        passed("Opening search filters alphabetic results, scrolls, and selects a named lesson")
        yield control("play_black")
        assert browser.practice and browser.side == chess.BLACK and game.flipped
        yield from finish_lesson()
        assert game.current_menu == "openings" and not browser.practice
        count = len(game.board.move_stack)
        yield from until(game.is_human_turn)
        yield drag(next(iter(game.board.legal_moves)))
        assert len(game.board.move_stack) > count
        yield from until(game.is_human_turn)
        save("black-lesson-live-continuation")
        assert browser.notes_scroll.offset == browser.notes_scroll.maximum
        passed("Black lesson automatically becomes a live game on the same board with CPU replies")
        final = game.board.fen()
        yield control("back")
        assert game.board.fen() == final
        passed("Leaving a completed lesson keeps the live game position")

        yield action("openings_menu")
        assert not browser.live
        yield control("back")
        assert game.board.fen() == final
        passed("Reopening and leaving a lesson preview preserves later game progress")

        yield action("openings_menu")
        yield control("play_white")
        yield control("restart")
        yield from finish_lesson()
        assert browser.live and game.current_menu == "openings"
        yield from until(game.is_human_turn)
        yield drag(next(iter(game.board.legal_moves)))
        yield from until(game.is_human_turn)
        save("white-lesson-live-continuation")
        passed("White lesson also continues with normal human and computer turns")

        yield control("back")
        yield action("two_players")
        yield action("openings_menu")
        yield control("restart")
        yield from finish_lesson()
        count = len(game.board.move_stack)
        for _ in range(25):
            yield []
        assert len(game.board.move_stack) == count == len(browser.entry.moves)
        for _ in range(2):
            yield drag(next(iter(game.board.legal_moves)))
        assert len(game.board.move_stack) == count + 2
        save("two-player-opening-live")
        passed("Two-player lessons require both humans and retain two-player play after the line")
        yield control("back")
        yield from until(lambda: game.current_hint() is not None)
        assert not game.one_player
        save("two-player-main-hint")
        passed("Hints advise the current turn in two-player mode")

        for name, fen, sign in (
            ("white-advantage", "4k3/8/8/8/8/8/Q7/4K3 w - - 0 1", 1),
            ("black-advantage", "4k3/q7/8/8/8/8/8/4K3 b - - 0 1", -1),
        ):
            game.board = chess.Board(fen)
            game.reset_adjudication()
            game.update_message()
            game.update_advantage()
            yield from until(lambda: game.advantage_depth > 0)
            for _ in range(20):
                yield []
            assert game.advantage_cp * sign > 700
            assert game.advantage_display * sign > 0
            save(name)
        passed("Strength meter and engine score agree for White and Black advantages")

        game.reset_game()
        for san in "Nf3 Nf6 Ng1 Ng8 Nf3 Nf6 Ng1 Ng8".split():
            game.board.push_san(san)
        game.update_message()
        game.update_advantage()
        yield []
        assert game.game_result().winner is None and "threefold" in game.message.casefold()
        count = len(game.board.move_stack)
        yield action("cpu_now")
        assert len(game.board.move_stack) == count
        assert game.current_hint() is None and game.advantage_cp == 0
        save("automatic-threefold")
        passed("Automatic draws block Force CPU and clear hints and advantage")

        game.reset_game()
        game.one_player = False
        yield []
        switch = game.clock_switch_rect
        yield click(pygame.Rect(switch.x, switch.y, switch.width // 3, switch.height))
        assert game.game_clock.mode == "Manual" and not game.is_human_turn()
        space = lambda: [pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE, mod=0, repeat=False)]
        yield space()
        yield drag("e2e4")
        assert game.game_clock.running == chess.WHITE and game.game_clock.pending_turn == chess.BLACK
        yield space()
        assert game.game_clock.running == chess.BLACK
        yield drag("e7e5")
        yield space()
        assert game.game_clock.running == chess.WHITE
        save("manual-clock-handover")
        yield click(pygame.Rect(switch.x + 2 * switch.width // 3, switch.y, switch.width // 3, switch.height))
        assert game.game_clock.mode == "Auto"
        yield space()
        yield drag("g1f3")
        assert game.game_clock.running == chess.BLACK
        yield space()
        assert game.game_clock.running is None
        yield space()
        assert game.game_clock.running == chess.BLACK
        yield click(pygame.Rect(switch.x + switch.width // 3, switch.y, switch.width // 3, switch.height))
        assert game.game_clock.mode == "Off"
        passed("Three-detent clock switch and Space work through real UI events in Manual and Auto")

        yield action("new")
        yield action("games_menu")
        for name in ("Atomic", "Antichess", "Racing Kings", "Knight & Bishop Mate"):
            yield action("variant:" + name)
            assert game.current_menu == "games" and game.current_game_mode == name
        save("games-filled-panel")
        passed("Games selection retains its panel and starts native variants and endgame training")
        yield action("back_main")

        yield action("puzzles_menu")
        example = next(p for p in game.PUZZLES if p["name"] == "Three Mating Nets")
        with patch.object(game, "choose_puzzle", return_value=example):
            yield action("puzzle_mate1")
        old_now = game.puzzle_coach.now
        stamp = [0.0]
        game.puzzle_coach.now = lambda: stamp[0]
        try:
            yield action("puzzle_solution")
            assert game.puzzle_coach.replay
            mated = False
            for _ in range(40):
                stamp[0] += .3
                yield []
                mated = mated or game.board.is_checkmate()
            assert mated and game.puzzle_coach.replay
            save("puzzle-piece-replay")
            yield action("puzzle_mate1")
            assert not game.puzzle_coach.replay
            puzzle = game.current_puzzle
            move = chess.Move.from_uci(next(iter(game.puzzle_coach.session.proof)))
            yield drag(move)
            assert game.puzzle_solved
            stamp[0] += 2
            yield []
            assert game.current_puzzle is not puzzle and game.current_puzzle["type"] == "Mate in 1"
            passed("Puzzle solutions move on board, loop, resume solving and automatically load the next puzzle")
            example = next(p for p in game.PUZZLES if p["type"] == "Mate in 2")
            with patch.object(game, "choose_puzzle", return_value=example):
                yield action("puzzle_mate2")
            key = chess.Move.from_uci(next(iter(game.puzzle_coach.session.proof)))
            yield drag(key)
            for _ in range(40):
                if len(game.board.move_stack) == 2:
                    break
                stamp[0] += .3
                yield []
            prefix = tuple(game.board.move_stack)
            assert len(prefix) == 2
            yield action("puzzle_hint")
            assert not game.puzzle_coach.replay and game.puzzle_coach.cue
            assert tuple(game.board.move_stack) == prefix
            yield action("puzzle_hint")
            assert game.puzzle_coach.replay and game.puzzle_coach.step == 2
            yield action("puzzle_hint")
            assert game.puzzle_coach.step == 2
            for _ in range(20):
                stamp[0] += .3
                yield []
                if game.board.is_checkmate():
                    break
            assert game.board.is_checkmate() and tuple(game.board.move_stack[:2]) == prefix
            save("mate-two-second-hint-finish")
            yield action("puzzle_mate2")
            assert not game.puzzle_coach.replay and not game.puzzle_coach.hint_armed
            passed("Mate-in-two second hint completes the current line without restarting it")
        finally:
            game.puzzle_coach.now = old_now
        yield action("back_main")

        # A protocol fixture supplies these probabilities; the built-in engine never does.
        game.one_player, game.human_color, game.show_hints = True, chess.WHITE, True
        game.reset_game()
        if game.analysis_future is not None:
            game.analysis_future.result(timeout=5)
        game.analysis_future = game.analysis_pending = None
        from position_analysis import Analysis, Candidate
        item = Candidate(chess.Move.from_uci("e2e4"), 35, white_wdl=(400, 500, 100))
        game.hint_analysis = Analysis(35, 12, 100, item.move, candidates=(item,))
        game.hint_signature = game.analysis_signature()
        game.advantage_source = "UCI protocol fixture"
        yield []
        assert game.current_hint().winning_chance(chess.WHITE) == .4
        save("modeled-piece-fill-fixture")
        passed("Modeled win data fills one recommended piece and keeps draw probability separate",
               data_source="local protocol fixture, not a built-in probability")

    steps = scenarios()

    def events():
        nonlocal frames
        frames += 1
        if frames > 1700:
            raise AssertionError("UI scenario frame limit exceeded")
        try:
            return next(steps)
        except StopIteration:
            raise Finished()

    class BackgroundClock:
        def tick(self, rate):
            time.sleep(.012)

    game.clock = BackgroundClock()
    try:
        with patch("pygame.event.get", side_effect=events), \
             patch("pygame.mouse.get_pos", side_effect=lambda: tuple(pointer)), \
             patch("pygame.scrap.put_text", side_effect=lambda value: clipboard.update(text=value)):
            game.run()
    except Finished:
        passed("Packaged UI event loop completes all background scenarios", frames=frames)
        REPORT["frames_exercised"] = frames


if __name__ == "__main__":
    game = None
    old_hook = sys.excepthook
    try:
        game = frozen.load_installed_code()
        verify(game)
        REPORT["status"] = "passed"
    except Exception:
        import traceback
        REPORT["status"] = "failed"
        REPORT["error"] = traceback.format_exc()
        print(REPORT["error"], flush=True)
    finally:
        sys.excepthook = old_hook
        if game:
            game.analysis_pool.shutdown(wait=True, cancel_futures=True)
        pygame.quit()
        (OUTPUT / "report.json").write_text(json.dumps(REPORT, indent=2), encoding="utf-8")
    print("Result:", REPORT["status"], "Checks:", len(REPORT["checks"]), flush=True)
    sys.exit(0 if REPORT["status"] == "passed" else 1)

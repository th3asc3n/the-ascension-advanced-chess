"""Reported game remains playable; real draws show the requested king cue."""
import io
from pathlib import Path
import unittest
from unittest.mock import patch
import chess
import chess.pgn
import pygame
from test_chess import game, ROOT

REPORTED_PGN = '''1. e4 Nf6 2. e5 Ng4 3. f3 Ne3 4. dxe3 e6 5. f4 Bb4+ 6. Kf2 Nc6 7. a3 Nxe5 8. axb4 Qe7 9. fxe5 Qxb4 10. c4 Qxc4 11. b3 Qh4+ 12. g3 Qf6+ 13. Kg2 Qxe5 14. Bd2 Qe4+ 15. Kh3 b6 16. Ra4 Qxh1 17. Rf4 Qxg1 18. Qc2 Qh1 19. Be2 Qd5 20. e4 Bb7 21. Na3 g5 22. exd5 gxf4 23. gxf4 O-O 24. Nb5 Bxd5 25. Bd3 Kg7 26. f5 Kf6 27. Qxc7 Rad8 28. Qc3+ e5 29. Qb4 Rg8 30. Bh6 *'''


class DrawCueTests(unittest.TestCase):
    def setUp(self):
        game.game_clock.set_mode("Off", chess.WHITE)
        game.reset_game()
        game.one_player = False
        game.current_menu = "main"
        game.show_hints = False
        game.flipped = False

    def tearDown(self):
        game.reset_game()
        game.show_hints = True

    def position(self, fen):
        game.board = chess.Board(fen)
        game.reset_adjudication()
        game.clear_player_selection()
        game.last_move = None
        game.update_message()
        game.update_advantage()

    def assert_draw_cues(self, name):
        result = game.game_result()
        self.assertIsNotNone(result)
        self.assertIsNone(result.winner)
        for flipped in (False, True):
            game.flipped = flipped
            with patch.object(game, "draw_piece", wraps=game.draw_piece) as renderer:
                game.draw_game()
            kings = [call for call in renderer.call_args_list if call.args[1].piece_type == chess.KING]
            self.assertEqual(len(kings), 2)
            self.assertTrue(all(call.kwargs["turned_over"] and call.kwargs["drawn_king"] for call in kings))
            for call in renderer.call_args_list:
                if call.args[1].piece_type != chess.KING:
                    self.assertFalse(call.kwargs["drawn_king"])
            br, _, size = game.get_layout()
            for color in chess.COLORS:
                rect = game.square_to_rect(game.board.king(color), br, size)
                red_pixels = sum(1 for x in range(rect.left + 8, rect.right - 8)
                                 for y in range(rect.top + 8, rect.bottom - 8)
                                 if (c := game.canvas.get_at((x, y)))[:3] == (245, 55, 55))
                self.assertGreater(red_pixels, 30)
            pygame.image.save(game.canvas, str(ROOT / "verification" / (name + "-" + str(flipped) + ".png")))
        self.assertFalse(game.is_human_turn())
        self.assertIsNone(game.current_hint())
        self.assertEqual(game.advantage_cp, 0)

    def test_exact_reported_game_is_not_a_draw(self):
        parsed = chess.pgn.read_game(io.StringIO(REPORTED_PGN))
        self.assertFalse(parsed.errors)
        game.board = parsed.end().board()
        game.reset_adjudication()
        self.assertEqual(len(game.board.move_stack), 59)
        self.assertFalse(game.board.turn)
        self.assertEqual(game.board.legal_moves.count(), 29)
        self.assertFalse(any(game.board.piece_type_at(m.from_square) == chess.KING for m in game.board.legal_moves))
        self.assertIsNone(game.game_result())
        self.assertFalse(game.board.is_stalemate())
        self.assertIn(game.board.parse_san("Rg5"), game.board.legal_moves)
        self.assertIn(game.board.parse_san("Be6"), game.board.legal_moves)
        game.update_message()
        game.update_advantage()
        with patch.object(game, "draw_piece", wraps=game.draw_piece) as renderer:
            game.draw_game()
        pygame.image.save(game.canvas, str(ROOT / "verification" / "reported-30-Bh6-playable.png"))
        self.assertFalse(any(call.kwargs.get("drawn_king") for call in renderer.call_args_list))
        self.assertTrue(game.is_human_turn())
        self.assertTrue(game.make_normal_move(game.board.parse_san("Rg5")))

    def test_stalemate_has_both_red_inverted_kings(self):
        self.position("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")
        self.assertTrue(game.board.is_stalemate())
        self.assert_draw_cues("draw-stalemate")

    def test_threefold_has_both_red_inverted_kings(self):
        for san in ("Nf3 Nf6 Ng1 Ng8 " * 2).split():
            game.board.push_san(san)
        game.reset_adjudication()
        game.update_message()
        game.update_advantage()
        self.assert_draw_cues("draw-threefold")

    def test_material_draw_has_both_red_inverted_kings(self):
        self.position("4k3/8/8/8/8/8/8/4K3 w - - 0 1")
        self.assert_draw_cues("draw-material")

    def test_fifty_move_draw_has_both_red_inverted_kings(self):
        self.position("4k3/8/8/8/8/8/Q7/4K3 w - - 100 51")
        self.assertIn("50-move", game.game_result().reason)
        self.assert_draw_cues("draw-fifty-moves")

    def test_seventyfive_move_draw_has_both_red_inverted_kings(self):
        self.position("4k3/8/8/8/8/8/Q7/4K3 w - - 150 76")
        self.assertIn("75-move", game.game_result().reason)
        self.assert_draw_cues("draw-seventyfive-moves")

    def test_fivefold_draw_has_both_red_inverted_kings(self):
        for san in ("Nf3 Nf6 Ng1 Ng8 " * 4).split():
            game.board.push_san(san)
        game.reset_adjudication()
        game.update_message()
        game.update_advantage()
        self.assertIn("fivefold", game.game_result().reason)
        self.assert_draw_cues("draw-fivefold")

    def test_time_draw_clears_a_drag_so_both_king_cues_remain_visible(self):
        self.position("4k3/8/8/8/8/8/8/R3K3 w - - 0 1")
        game.game_clock.set_mode("Auto", chess.WHITE)
        game.game_clock.remaining[chess.WHITE] = 0
        game.game_clock.space(chess.WHITE)
        game.game_clock.flagged = chess.WHITE
        game.selected_square = chess.E1
        game.drag_piece = game.board.piece_at(chess.E1)
        game.dragging = True
        game.update_message()
        game.update_advantage()
        self.assertIn("Draw on time", game.game_result().reason)
        self.assert_draw_cues("draw-time")
        self.assertFalse(game.dragging)
        self.assertIsNone(game.selected_square)
        game.game_clock.set_mode("Off", chess.WHITE)

    def test_mate_and_normal_check_keep_the_existing_single_king_cue(self):
        for fen, mate in (("7k/6Q1/6K1/8/8/8/8/8 b - - 0 1", True),
                          ("4k3/8/8/8/8/8/4R3/K7 b - - 0 1", False)):
            self.position(fen)
            self.assertEqual(game.board.is_checkmate(), mate)
            with patch.object(game, "draw_piece", wraps=game.draw_piece) as renderer:
                game.draw_game()
            kings = [call for call in renderer.call_args_list if call.args[1].piece_type == chess.KING]
            self.assertEqual(sum(call.kwargs["turned_over"] for call in kings), 1)
            self.assertFalse(any(call.kwargs["drawn_king"] for call in kings))

    def test_elo_label_and_saved_value_are_preserved_for_both_engine_types(self):
        old_value, old_engine, old_requested = game.elo_slider.value, game.stockfish_engine, game.engine_requested
        try:
            game.elo_slider.value = game.elo_to_slider(2400)
            for native in (False, True):
                game.engine_requested = native
                game.stockfish_engine = type("Engine", (), {"options": {"UCI_Elo": object(), "UCI_LimitStrength": object()}})() if native else None
                with patch.object(game, "draw_text_fit") as draw:
                    game.elo_slider.draw(game.canvas, None)
                self.assertEqual(draw.call_args.args[1], "ELO Level: 2400 | International Master")
                self.assertEqual(game.elo_slider.elo(), 2400)
        finally:
            game.elo_slider.value, game.stockfish_engine, game.engine_requested = old_value, old_engine, old_requested

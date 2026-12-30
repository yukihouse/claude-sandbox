import unittest

from tests.helpers import game_with_piece, make_game
from tetris import shapes
from tetris.game import PIECE_IDS, ActivePiece


class TestGame(unittest.TestCase):
    def game_one_drop_from_a_line_clear(self):
        # Vertical I piece (rotation 1) occupies local column 2; col=1 lines it
        # up with the empty cell in board column 3.
        game = game_with_piece("I", width=4, height=4, rotation=1, col=1)
        game.board.grid[3] = [9, 9, 9, 0]  # one cell short of a full bottom row
        game.next_name = "O"
        return game

    def test_game_starts_with_a_current_and_next_piece(self):
        game = make_game()
        self.assertIsNotNone(game.current)
        self.assertIn(game.next_name, shapes.SHAPE_NAMES)
        self.assertFalse(game.game_over)
        self.assertEqual(game.score, 0)
        self.assertEqual(game.lines_cleared, 0)
        self.assertEqual(game.level, 0)

    def test_spawn_piece_centers_the_piece_horizontally(self):
        game = make_game(width=10, height=20)
        game.next_name = "O"
        game.spawn_piece()
        size = shapes.box_size("O")
        self.assertEqual(game.current.col, (10 - size) // 2)

    def test_seven_bag_produces_each_shape_once_before_repeating(self):
        game = make_game(seed=7)
        seen = {game.current.name, game.next_name}
        for _ in range(5):
            game.spawn_piece()
            seen.add(game.next_name)
        self.assertEqual(seen, set(shapes.SHAPE_NAMES))

    def test_move_left_and_right_within_open_board(self):
        game = game_with_piece("O", height=20, row=5, col=5)
        self.assertTrue(game.move_left())
        self.assertEqual(game.current.col, 4)
        self.assertTrue(game.move_right())
        self.assertEqual(game.current.col, 5)

    def test_move_left_blocked_by_wall(self):
        game = game_with_piece("O", height=20)
        self.assertFalse(game.move_left())
        self.assertEqual(game.current.col, 0)

    def test_moves_return_false_after_game_over(self):
        game = make_game()
        game.game_over = True
        self.assertFalse(game.move_left())
        self.assertFalse(game.move_right())
        self.assertFalse(game.rotate())
        self.assertEqual(game.hard_drop(), 0)

    def test_soft_drop_locks_piece_when_it_reaches_the_floor(self):
        game = game_with_piece("O", width=4, height=3)
        game.next_name = "O"
        self.assertTrue(game.soft_drop())  # moves from row 0 to row 1
        self.assertFalse(game.soft_drop())  # can't move further, locks and spawns
        self.assertNotEqual(game.board.grid[1][0], 0)
        self.assertNotEqual(game.board.grid[2][0], 0)
        self.assertIsNotNone(game.current)  # a new piece spawned

    def test_hard_drop_moves_piece_to_the_bottom_and_scores(self):
        game = game_with_piece("O", width=4, height=6)
        game.next_name = "O"
        distance = game.hard_drop()
        self.assertEqual(distance, 4)  # falls from row 0 to row 4 (board height 6, piece height 2)
        self.assertEqual(game.score, 4)
        self.assertNotEqual(game.board.grid[5][0], 0)
        self.assertNotEqual(game.board.grid[5][1], 0)

    def test_line_clear_with_i_piece_completes_and_clears_bottom_row(self):
        game = self.game_one_drop_from_a_line_clear()
        game.hard_drop()
        self.assertEqual(game.lines_cleared, 1)
        self.assertEqual(game.score, 100)  # one line at level 0; the piece fell 0 rows
        # The completed bottom row is gone and a fresh empty row was inserted at
        # the top; the I piece's remaining cells shifted down by one row.
        i_id = PIECE_IDS["I"]
        self.assertEqual(game.board.grid, [[0, 0, 0, 0]] + [[0, 0, 0, i_id]] * 3)

    def test_level_increases_after_ten_lines(self):
        game = self.game_one_drop_from_a_line_clear()
        game.lines_cleared = 9
        game.hard_drop()
        self.assertEqual(game.lines_cleared, 10)
        self.assertEqual(game.level, 1)

    def test_game_over_when_spawn_position_is_blocked(self):
        game = make_game(width=4, height=4)
        for row in range(2):
            game.board.grid[row] = [9, 9, 9, 9]
        game.next_name = "O"
        game.spawn_piece()
        self.assertTrue(game.game_over)

    def test_rotate_succeeds_in_open_space(self):
        game = game_with_piece("O", row=5, col=5)
        self.assertTrue(game.rotate())
        self.assertEqual(game.current.rotation, 1)

    def test_rotate_uses_a_wall_kick_when_the_default_position_collides(self):
        game = game_with_piece("I")
        for r, c in shapes.get_cells("I", 1):  # block the unkicked position
            game.board.grid[r][c] = 9
        self.assertTrue(game.rotate())
        self.assertEqual(game.current.rotation, 1)
        self.assertEqual(game.current.col, -1)  # the first kick tried is one column left

    def test_rotate_returns_false_when_no_kick_position_fits(self):
        game = game_with_piece("T", width=4, height=4)
        # Fill the board except for the cells the piece already occupies.
        occupied = game.current.cells()
        game.board.grid = [[0 if (r, c) in occupied else 9 for c in range(4)] for r in range(4)]
        self.assertFalse(game.rotate())
        self.assertEqual(game.current.rotation, 0)

    def test_tick_advances_gravity_by_one_row(self):
        game = game_with_piece("O")
        game.tick()
        self.assertEqual(game.current.row, 1)

    def test_tick_does_nothing_after_game_over(self):
        game = game_with_piece("O")
        game.game_over = True
        game.tick()
        self.assertEqual(game.current.row, 0)

    def test_active_piece_id_is_stable_per_shape(self):
        a = ActivePiece(name="T", rotation=0, row=0, col=0)
        b = ActivePiece(name="T", rotation=2, row=3, col=1)
        self.assertEqual(a.piece_id, b.piece_id)


if __name__ == "__main__":
    unittest.main()

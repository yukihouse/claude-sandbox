"""Shared builders for the Tetris tests."""

import random

from tetris.game import ActivePiece, Game


def make_game(width=10, height=20, seed=0):
    return Game(width=width, height=height, rng=random.Random(seed))


def game_with_piece(name, *, width=10, height=10, rotation=0, row=0, col=0):
    """A game on an empty board whose falling piece is exactly the one described."""
    game = make_game(width=width, height=height)
    game.current = ActivePiece(name=name, rotation=rotation, row=row, col=col)
    return game

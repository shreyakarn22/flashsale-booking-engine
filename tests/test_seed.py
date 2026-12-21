"""The seed as a whole: the CLI entry point and what it must not do twice.

The layout, counts, prices and view scores are in test_matches_seed.py.
"""

import pytest

from app import seed


def test_the_seed_has_a_cli_entry_point():
    assert callable(seed.main)


def test_the_old_one_show_seed_is_gone():
    # Replaced by seed_matches in Block C0; a leftover would seed a flat show.
    assert not hasattr(seed, "seed_demo_show")


@pytest.mark.parametrize(
    ("percent", "rupees"),
    [(100, 6950), (120, 8340), (90, 6255)],
)
def test_every_city_price_is_a_whole_number_of_rupees(percent: int, rupees: int):
    # 6950 x percent / 100 must divide exactly, or integer division would
    # silently drop a fraction of a rupee.
    assert 6950 * percent % 100 == 0
    assert 6950 * percent // 100 == rupees
    assert all(b.price_rupees * percent % 100 == 0 for b in seed.BLOCKS)

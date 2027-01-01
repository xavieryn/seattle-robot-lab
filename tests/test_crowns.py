from types import SimpleNamespace as Tree

import numpy as np
import pytest

from seattle import crowns, things

INCH = 0.0254


def test_table_reads_inches_and_gives_metres():
    """Recorded for a 10 inch cherry: 3.657 * 10 ** .365 and 1.994 * 10 ** .569."""
    assert crowns.table("Prunus", 10 * INCH) == pytest.approx((8.474, 7.391), abs=.001)


def test_unknown_kinds_use_the_group():
    assert crowns.table("Juniperus", .3) == crowns.table("Taxus", .3) != crowns.table("Unknown", .3)
    assert crowns.kind("Ligustrum") == "small" and crowns.kind("Robinia") == "large"


def test_trunks_outside_the_fit_are_not_extrapolated():
    assert crowns.table("Parrotia", 60 * INCH) == crowns.table("Parrotia", 20 * INCH)


def test_height_scales_the_crown_within_limits():
    tall, wide = crowns.table("Acer", .4)
    assert crowns.seen("Acer", .4, tall) == pytest.approx(wide)
    assert crowns.seen("Acer", .4, tall * .8) == pytest.approx(wide * .8)
    assert crowns.seen("Acer", .4, tall * .1) == pytest.approx(wide * .5)
    assert crowns.seen("Acer", .4, tall * 3) == pytest.approx(wide * 1.2)


def test_never_narrower_than_the_laser_saw():
    assert crowns.seen("Acer", .1, 2, floor=9) == 9


def test_a_tree_without_height_follows_the_same_kind():
    """Small trees at half the table and large ones at the full table: a small one is guessed at half."""
    def real(genus, trunk, share):
        return (genus, trunk, *(v * share for v in crowns.table(genus, trunk)))
    block = [real("Prunus", t, .5) for t in (.1, .2, .3)] + [real("Acer", t, 1) for t in (.1, .2, .3, .4)]
    for genus, share in (("Malus", .5), ("Quercus", 1)):
        assert crowns.unseen(genus, .25, block) == pytest.approx([v * share for v in crowns.table(genus, .25)])


def test_compare_leaves_the_tree_itself_out():
    trees = [Tree(genus="Acer", trunk_m=.1 * k, height=5, crown_m=3.0, crown_from="LiDAR") for k in range(1, 10)]
    trees[4].crown_m = 30.0
    told = []
    crowns.compare(trees, lambda t, c: told.append(30.0 in c) or (lambda x: 3.0))
    assert told.count(False) == 1


@pytest.mark.network
def test_on_the_measured_crowns_of_the_block(real):
    """Why the rule is used when a height is known, and not when it is not."""
    off = crowns.compare(real[1], things._fit)
    print({k: {n: round(x, 2) for n, x in v.items()} for k, v in off.items()})
    assert off["table and height"]["mean_size"] < 0.7 * off["block fit"]["mean_size"]
    assert off["block fit"]["mean_size"] < off["table scaled by the block"]["mean_size"] < off["table alone"]["mean_size"]
    assert abs(off["table and height"]["median"]) < 0.5 and np.isfinite(off["block fit"]["worst"])

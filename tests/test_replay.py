"""What the page gets about the robot."""
import gzip
import json
from types import SimpleNamespace

import numpy as np
import pytest

from seattle import drive, export, ground, replay, robot, sight


def town(n=400):
    """A sidewalk 3 m wide along x beside a road, with a building on its far side and a trunk in it."""
    x = z = (np.arange(n) + 0.5) * ground.CELL
    S = np.full((n, n), ground.ROAD, np.uint8)
    S[100:160] = ground.SIDEWALK
    S[160:200] = ground.BUILDING
    blocked = S == ground.BUILDING
    blocked[130, 200] = True
    return SimpleNamespace(S=S, H=np.zeros((n, n), "f4"), x=x, z=z, ramps=[], walks=[], streets={}, manifest={}), blocked


@pytest.fixture
def block(monkeypatch):
    g, blocked = town()
    monkeypatch.setattr(replay.things, "blocked", lambda *_: blocked)
    return SimpleNamespace(g=g, buildings=[], trees=[])


def a_run(n=50, end="arrived"):
    path = np.zeros((n, 7), np.float32)
    path[:, 0], path[:, 2], path[:, 3] = np.linspace(100, 110, n), 70.123456, 1
    trip = drive.Delivery((100.0, 50.123), (110.0, 50.0), 0.0, ((100.0, 50.0), (110.0, 50.0)), 10.04, 1)
    return replay.fact("a run", "map", trip, drive.Result(end, path, 2, 9.99, 1.0, 0.1), "winter", "low", 0.05, 3.5), path


def test_with_nothing_recorded_the_lists_are_empty(block, tmp_path):
    facts, arrays = replay.export(block, tmp_path)
    assert facts["runs"] == facts["brains"] == facts["trials"] == [] and set(arrays) == {"where", "blocked"}
    text = replay.limits(facts)[0][2]
    assert "no recorded runs yet" in text and "No trained driver" in text


def test_a_run_comes_back_as_it_was_saved(block, tmp_path):
    (fact, path), (other, short) = a_run(), a_run(7, "stuck")
    replay.save(tmp_path / replay.RUNS, [(fact, path), (other, short)])
    facts, arrays = replay.export(block, tmp_path)
    assert facts["runs"] == json.loads(json.dumps([fact, other])) and tuple(facts["runs"][0]) == replay.FACTS
    assert np.abs(arrays["path_0"] - path).max() <= 1e-3 and arrays["path_0"].dtype == np.float32 and arrays["path_1"].shape == (7, 7)
    assert (fact["slides"], fact["depth"], fact["load"], fact["start"], fact["length"]) == (2, 0.05, 3.5, [100.0, 50.12], 10.0)


def test_what_is_no_run_is_refused(tmp_path):
    fact, path = a_run()
    for f, p in [(fact | dict(end="won"), path), (fact, path[:, :6]), ({k: v for k, v in fact.items() if k != "case"}, path)]:
        with pytest.raises(ValueError):
            replay.save(tmp_path / "runs.npz", [(f, p)])


def test_a_brain_is_written_layer_by_layer(block, tmp_path):
    rng, sizes = np.random.default_rng(0), (5, 4, 3, 2)
    layers = {f"{n}{k}": rng.normal(size=(b, a) if n == "w" else b) for k, (a, b) in enumerate(zip(sizes, sizes[1:])) for n in "wb"}
    (tmp_path / "brains").mkdir()
    np.savez(tmp_path / "brains" / "real_snow_7.npz", **layers)
    facts, arrays = replay.export(block, tmp_path)
    assert facts["brains"] == [dict(name="real_snow_7", practice="real_snow", seed=7, layers=[5, 4, 3, 2])]
    flat = arrays["brain_0"]
    assert flat.size == 5 * 4 + 4 + 4 * 3 + 3 + 3 * 2 + 2
    assert np.allclose(flat[:5], layers["w0"][0]) and np.allclose(flat[20:24], layers["b0"]) and np.allclose(flat[-2:], layers["b2"])
    np.savez(tmp_path / "brains" / "real_snow_8.npz", **{**layers, "b1": np.zeros(9)})
    with pytest.raises(ValueError):
        replay.export(block, tmp_path)


def test_the_map_is_the_one_the_deliveries_use(block):
    g, blocked = town()
    got, cost = replay.where(g, blocked), drive.Map(g, blocked).cost
    open_ = (got != replay.WALL) & (got != replay.SHUT)
    assert (open_ == (cost < drive.NEVER)).all() and open_.any()
    assert np.abs(1 + (got[open_] - 1.0) / replay.SHARE - cost[open_]).max() <= 0.5 / replay.SHARE + 1e-9
    assert ((got == replay.WALL) == blocked.reshape(200, 2, 200, 2).any((1, 3))).all()


def test_what_blocks_is_kept_cell_by_cell(block, tmp_path):
    assert (np.unpackbits(replay.export(block, tmp_path)[1]["blocked"], axis=1) == town()[1]).all()


def test_the_page_reads_the_sizes_and_the_table(block, tmp_path):
    facts, _ = replay.export(block, tmp_path)
    assert facts["sight"] == sight.TABLE and facts["size"]["length"] == robot.LENGTH and facts["size"]["wheel"] == robot.WHEEL
    assert "guess" in replay.limits(facts)[1][1] and "61 m" in replay.limits(facts)[1][2]


def test_what_is_written_stays_small():
    """Counts what is in web/data now, if the part is there."""
    file = export.OUT / "robot.gz"
    if not file.exists():
        pytest.skip("web/data/robot.gz is not written yet")
    assert file.stat().st_size < replay.MOST and len(gzip.decompress(file.read_bytes())) > 1000

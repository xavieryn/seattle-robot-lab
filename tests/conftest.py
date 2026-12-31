import fcntl
import os
import pickle

import numpy as np
import pytest

from seattle import fetch, ground, reach, seasons, things


def pytest_configure(config):
    """Fill the data cache once, before the workers start: two processes must not download the same file."""
    if not hasattr(config, "workerinput") and "not network" not in config.option.markexpr:
        fetch.main()


def once(factory, name, make):
    """What make() returns, made by the first worker that asks and read from disk by all."""
    folder = factory.getbasetemp()
    folder = folder.parent if "PYTEST_XDIST_WORKER" in os.environ else folder  # one for the whole run
    file = folder / f"{name}.pickle"
    with open(folder / f"{name}.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not file.exists():
            part = file.with_suffix(".part")
            part.write_bytes(pickle.dumps(make(), protocol=5))
            part.rename(file)
    return pickle.loads(file.read_bytes())


@pytest.fixture(scope="session")
def g(tmp_path_factory):
    """The ground, built once per run. Nobody may change it."""
    made = once(tmp_path_factory, "ground", ground.build)
    for a in (made.H, made.S, made.Q, made.x, made.z):
        a.flags.writeable = False
    return made


@pytest.fixture(scope="session")
def real(g, tmp_path_factory):
    """Buildings and trees of the block, and the raw points."""
    p = fetch.lidar()
    p.flags.writeable = False
    houses, plants = once(tmp_path_factory, "things", lambda: (
        things.buildings(fetch.layer("buildings"), p, g), things.trees(fetch.layer("trees"), p, g, fetch.flown())))
    for b in houses:
        for a in b.levels:
            if isinstance(a, np.ndarray):
                a.flags.writeable = False
    return houses, plants, p


@pytest.fixture(scope="session")
def winter(g, real, tmp_path_factory):
    """The snow plan of the block, and the season in each case."""
    def do():
        plan = seasons.lay(g, *real[:2])
        return plan, {c: seasons.make(g, *real[:2], "winter", c, plan=plan) for c in seasons.CASES}
    return once(tmp_path_factory, "winter", do)


@pytest.fixture(scope="session")
def routes(g, winter, tmp_path_factory):
    """Where the robot can go on the block, before the season decides."""
    return once(tmp_path_factory, "routes", lambda: reach.ways(g, winter[0]))


def pytest_collection_modifyitems(items):
    """Tests on real data stay together by file, so that a worker reads each thing once. The ground is shared."""
    for item in items:
        if item.get_closest_marker("network"):
            item.add_marker(pytest.mark.xdist_group(item.path.stem.replace("things", "ground")))

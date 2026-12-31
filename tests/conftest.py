import pytest

from seattle import fetch, ground, things


def pytest_configure(config):
    """Fill the data cache once, before the workers start: two processes must not download the same file."""
    if not hasattr(config, "workerinput") and "not network" not in config.option.markexpr:
        fetch.main()


@pytest.fixture(scope="session")
def g():
    return ground.build()  # one build serves every test that needs it


@pytest.fixture(scope="session")
def real(g):
    """Buildings and trees of the block, and the raw points."""
    p = fetch.lidar()
    return things.buildings(fetch.layer("buildings"), p, g), things.trees(fetch.layer("trees"), p, g, fetch.flown()), p


def pytest_collection_modifyitems(items):
    """Tests on real data stay together by file, so that each file loads and builds only once.

    test_things and test_export need the same ground as test_ground, so they share a worker.
    """
    for item in items:
        if item.get_closest_marker("network"):
            item.add_marker(pytest.mark.xdist_group(item.path.stem.replace("things", "ground").replace("export", "ground")))

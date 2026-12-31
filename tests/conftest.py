import pytest

from seattle import fetch


def pytest_configure(config):
    """Fill the data cache once, before the workers start: two processes must not download the same file."""
    if not hasattr(config, "workerinput") and "not network" not in config.option.markexpr:
        fetch.main()


def pytest_collection_modifyitems(items):
    """Tests on real data stay together by file, so that each file loads and builds only once."""
    for item in items:
        if item.get_closest_marker("network"):
            item.add_marker(pytest.mark.xdist_group(item.path.stem))

import pytest


def pytest_collection_modifyitems(items):
    """Tests that may download share one worker: two processes must not fill the same cache at once."""
    for item in items:
        if item.get_closest_marker("network"):
            item.add_marker(pytest.mark.xdist_group("network"))

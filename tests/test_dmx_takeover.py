"""sACN set up for an effect: the matrix of the layout."""

from __future__ import annotations

import pytest

from custom_components.lametric_local_extended.dmx_takeover import (
    matrix_config,
    same_matrix,
)
from custom_components.lametric_local_extended.sacn import matrix_from_config


def test_matrix_of_the_sky_layout_uses_48_universes() -> None:
    config = matrix_config({}, {"x": 0, "y": 0, "width": 110, "height": 74})
    groups = config["matrix_mapping"]["data_mapping"]
    assert len(groups) == 48
    assert groups[0] == {"uni": 1, "address": 1, "len": 510}
    assert groups[-1]["uni"] == 48
    matrix = matrix_from_config(config)
    assert (matrix.width, matrix.height, matrix.triangle) == (110, 74, True)


def test_matrix_keeps_the_first_universe_and_address() -> None:
    current = {
        "matrix_mapping": {"data_mapping": [{"uni": 5, "address": 301, "len": 6}]}
    }
    groups = matrix_config(current, {"width": 100, "height": 1})["matrix_mapping"][
        "data_mapping"
    ]
    # 210 channels left in universe 5 (70 pixels), the other 30 pixels in 6
    assert groups == [
        {"uni": 5, "address": 301, "len": 210},
        {"uni": 6, "address": 1, "len": 90},
    ]


def test_same_matrix_needs_on_matrix_and_enough_channels() -> None:
    wanted = matrix_config({}, {"width": 4, "height": 2})
    assert same_matrix(wanted, wanted)
    assert not same_matrix({**wanted, "enabled": False}, wanted)
    smaller = matrix_config({}, {"width": 2, "height": 2})
    assert not same_matrix(smaller, wanted)


def test_matrix_needs_an_area() -> None:
    with pytest.raises(ValueError, match="no area"):
        matrix_config({}, {})

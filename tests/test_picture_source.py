"""Tests for loading pictures of the gif effect."""

from pathlib import Path
from unittest.mock import MagicMock

import pytest
from homeassistant.exceptions import ServiceValidationError

from custom_components.lametric_local_extended.picture_source import _read_file


def _hass(config: Path) -> MagicMock:
    hass = MagicMock()
    hass.config.path = lambda *parts: str(config.joinpath(*parts))
    hass.config.is_allowed_path = lambda _path: False
    return hass


def test_reads_files_in_the_config_folder(tmp_path: Path) -> None:
    (tmp_path / "www").mkdir()
    (tmp_path / "www" / "a.gif").write_bytes(b"GIF89a")
    hass = _hass(tmp_path)
    assert _read_file(hass, "/local/a.gif") == b"GIF89a"
    assert _read_file(hass, "www/a.gif") == b"GIF89a"
    assert _read_file(hass, str(tmp_path / "www" / "a.gif")) == b"GIF89a"
    with pytest.raises(ServiceValidationError):
        _read_file(hass, "/etc/passwd")
    with pytest.raises(ServiceValidationError):
        _read_file(hass, "/local/../../x.gif")
    with pytest.raises(ServiceValidationError):
        _read_file(hass, "missing.gif")

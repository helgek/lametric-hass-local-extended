"""Tests for the picture library of the SKY Effects device."""

import base64
import io
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PIL import Image

from custom_components.lametric_local_extended.picture_library import (
    PER_PAGE,
    SOURCE_FOLDER,
    LibraryPicture,
    PictureSearch,
    async_run_search,
    save_picture,
    scan_pictures,
    thumbnail_uri,
)


def _gif(size: int = 16, frames: int = 2) -> bytes:
    pictures = [Image.new("RGB", (size, size), (i * 80, 0, 0)) for i in range(frames)]
    out = io.BytesIO()
    pictures[0].save(out, "GIF", save_all=True, append_images=pictures[1:])
    return out.getvalue()


def test_scan_finds_all_picture_types(tmp_path: Path) -> None:
    (tmp_path / "cat run.gif").write_bytes(_gif())
    (tmp_path / "dog.webp").write_bytes(b"x")
    (tmp_path / "notes.txt").write_text("no")
    (tmp_path / ".hidden.png").write_bytes(b"x")
    found = scan_pictures(str(tmp_path), "")
    assert [p.label for p in found] == ["cat run.gif", "dog.webp"]
    assert [p.label for p in scan_pictures(str(tmp_path), "CAT")] == ["cat run.gif"]
    assert found[0].source == str(tmp_path / "cat run.gif")
    assert scan_pictures(str(tmp_path / "missing"), "") == []


def test_thumbnails() -> None:
    small = thumbnail_uri(_gif())
    assert small.startswith("data:image/gif;base64,")  # shown as it is (animated)
    big = Image.new("RGB", (400, 200), (0, 255, 0))
    out = io.BytesIO()
    big.save(out, "WEBP")
    uri = thumbnail_uri(out.getvalue())
    assert uri.startswith("data:image/png;base64,")
    still = Image.open(io.BytesIO(base64.b64decode(uri.split(",", 1)[1])))
    assert max(still.size) == 64


def test_save_picture_keeps_both_on_name_clash(tmp_path: Path) -> None:
    first = save_picture(str(tmp_path), "Divoom Cat #1", _gif(frames=2))
    again = save_picture(str(tmp_path), "Divoom Cat #1", _gif(frames=2))
    other = save_picture(str(tmp_path), "Divoom Cat #1", _gif(frames=3))
    assert first == again == "divoom_cat_1.gif"
    assert other == "divoom_cat_1_2.gif"
    with pytest.raises(ValueError):
        save_picture(str(tmp_path), "x", b"not a picture")


def test_pages_and_choice() -> None:
    state = PictureSearch(folder="/x")
    state.matches = [
        LibraryPicture(str(n), f"#{n}", str(n)) for n in range(PER_PAGE + 3)
    ]
    assert state.pages() == 2
    state.page = 2
    assert len(state.shown()) == 3
    state.choice = "25"
    assert state.chosen() is not None and state.chosen().label == "#25"
    assert state.numbered(state.chosen()) == "26. #25"  # numbered from 1


async def test_folder_search(tmp_path: Path) -> None:
    (tmp_path / "a.gif").write_bytes(_gif())
    hass = MagicMock()
    hass.config.is_allowed_path = lambda _p: True

    async def run(func, *args):  # type: ignore[no-untyped-def]
        return func(*args)

    hass.async_add_executor_job = run
    state = PictureSearch(folder=str(tmp_path), source=SOURCE_FOLDER)
    await async_run_search(hass, state, "")
    assert [p.label for p in state.matches] == ["a.gif"]
    assert state.choice == "a.gif" and state.searched


def test_pictures_made_for_the_panels_are_marked_and_first(tmp_path: Path) -> None:
    from custom_components.lametric_local_extended.sky_layout import (
        Grid,
        Panel,
        Point,
    )

    # one triangle panel in a 20 x 10 matrix (left half lit)
    grid = Grid(
        20,
        10,
        (Panel("a", "t64", 0, (Point(0, 0), Point(10, 0), Point(0, 10))),),
    )
    on_panel = Image.new("RGB", (20, 10))
    for x in range(4):
        for y in range(4):
            on_panel.putpixel((x, y), (255, 0, 0))
    on_panel.save(tmp_path / "b_fits.gif")
    Image.new("RGB", (20, 10), (255, 255, 255)).save(tmp_path / "c_everywhere.gif")
    Image.new("RGB", (8, 8), (255, 0, 0)).save(tmp_path / "a_small.gif")
    found = scan_pictures(str(tmp_path), "", grid, {})
    assert [p.label for p in found] == [
        "✓ b_fits.gif",
        "a_small.gif",
        "c_everywhere.gif",
    ]
    assert found[0].fits and not found[1].fits


async def test_folder_refresh_finds_new_files(tmp_path: Path) -> None:
    from custom_components.lametric_local_extended.picture_library import (
        async_refresh_folder,
    )

    (tmp_path / "a.gif").write_bytes(_gif())
    hass = MagicMock()
    hass.config.is_allowed_path = lambda _p: True

    async def run(func, *args):  # type: ignore[no-untyped-def]
        return func(*args)

    hass.async_add_executor_job = run
    state = PictureSearch(folder=str(tmp_path), source=SOURCE_FOLDER)
    await async_run_search(hass, state, "")
    (tmp_path / "b.gif").write_bytes(_gif())
    await async_refresh_folder(hass, state)
    assert [p.label for p in state.matches] == ["a.gif", "b.gif"]
    assert state.choice == "a.gif"  # the choice stays

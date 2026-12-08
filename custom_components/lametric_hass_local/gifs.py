"""Helpers for the GIFs effect (``com.lametric.icon.sky``).

The SKY stores each GIF inline as a data URI. The LaMetric app adds icons
from the LaMetric icon gallery, which are 8x8 pixels; only that size is
accepted here.
"""

from __future__ import annotations

import base64
import struct
import zlib
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# Ids for pictures the integration writes. The SKY's apps look pictures up
# by their id (gallery icons: 87, ...), so a picture without one, or with
# another picture's id, may keep showing the old image until a restart.
# Derived from the content: the same picture keeps its id. Above the
# gallery's ids and within 32 bits.
IMAGE_ID_BASE = 1_000_000_000


def image_id(uri: str) -> int:
    """Stable id of a picture written by the integration."""
    return IMAGE_ID_BASE + zlib.crc32(uri.encode()) % IMAGE_ID_BASE


def with_image_id(entry: dict[str, Any]) -> dict[str, Any]:
    """The entry with an id that belongs to its picture."""
    return {**entry, "id": image_id(str(entry.get("icon") or ""))}


ICON_SIZE = (8, 8)
MAX_IMAGE_BYTES = 256 * 1024

_GIF_MAGIC = (b"GIF87a", b"GIF89a")
_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


class InvalidGifError(ValueError):
    """The image cannot be used as a SKY GIF."""


def image_size(data: bytes) -> tuple[str, int, int]:
    """Return ``(mime subtype, width, height)`` of a GIF or PNG."""
    if data[:6] in _GIF_MAGIC and len(data) >= 10:
        width, height = struct.unpack("<HH", data[6:10])
        return "gif", width, height
    if data[:8] == _PNG_MAGIC and len(data) >= 24 and data[12:16] == b"IHDR":
        width, height = struct.unpack(">II", data[16:24])
        return "png", width, height
    raise InvalidGifError("Only GIF and PNG images are supported")


def image_data_uri(data: bytes) -> str:
    """Validate an image and return it as the data URI the SKY stores."""
    if len(data) > MAX_IMAGE_BYTES:
        raise InvalidGifError(
            f"The image is too large ({len(data)} bytes, max {MAX_IMAGE_BYTES})"
        )
    kind, width, height = image_size(data)
    if (width, height) != ICON_SIZE:
        raise InvalidGifError(
            f"The image is {width}x{height} pixels; SKY GIFs must be 8x8 "
            "(LaMetric icon size)"
        )
    encoded = base64.b64encode(data).decode("ascii")
    return f"data:image/{kind};base64,{encoded}"


# Folder sync -------------------------------------------------------------------

SYNC_MERGE = "Add and update"
SYNC_MIRROR = "Mirror folder"
SYNC_MODES = (SYNC_MERGE, SYNC_MIRROR)
IMAGE_SUFFIXES = (".gif", ".png")


@dataclass(slots=True)
class FolderScan:
    """Images found in a GIF folder."""

    folder: str
    exists: bool
    images: list[tuple[str, str]] = field(default_factory=list)  # (name, data URI)
    invalid: list[str] = field(default_factory=list)  # "file: reason"


def scan_folder(folder: str, *, create: bool = False) -> FolderScan:
    """Read all GIF/PNG files of a folder, sorted by file name (blocking).

    The file name without extension becomes the GIF's name; if a GIF and a
    PNG share a name, the full file names are used to keep names unique.
    """
    path = Path(folder)
    if not path.is_dir():
        if not create:
            return FolderScan(folder, exists=False)
        path.mkdir(parents=True, exist_ok=True)

    files = sorted(
        (f for f in path.iterdir() if f.is_file() and not f.name.startswith(".")),
        key=lambda f: f.name.lower(),
    )
    stems = Counter(f.stem for f in files if f.suffix.lower() in IMAGE_SUFFIXES)
    scan = FolderScan(folder, exists=True)
    for file in files:
        if file.suffix.lower() not in IMAGE_SUFFIXES:
            scan.invalid.append(f"{file.name}: not a GIF or PNG")
            continue
        try:
            if file.stat().st_size > MAX_IMAGE_BYTES:
                raise InvalidGifError(f"larger than {MAX_IMAGE_BYTES} bytes")
            uri = image_data_uri(file.read_bytes())
        except (OSError, InvalidGifError) as error:
            scan.invalid.append(f"{file.name}: {error}")
            continue
        name = file.stem if stems[file.stem] == 1 else file.name
        scan.images.append((name, uri))
    return scan


@dataclass(slots=True)
class SyncPlan:
    """What importing a folder would change on the SKY."""

    icons: list[dict[str, Any]]
    added: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)

    @property
    def changed(self) -> bool:
        """Whether importing would change anything."""
        return bool(self.added or self.updated or self.removed)

    def too_many(self, limit: int) -> bool:
        """Whether the result exceeds the SKY's limit."""
        return len(self.icons) > limit


def plan_sync(
    current: list[dict[str, Any]], scan: FolderScan, *, mirror: bool
) -> SyncPlan:
    """Plan the new GIF list from the SKY's list and the folder.

    GIFs are matched by name. "Add and update" keeps GIFs that are not in the
    folder (e.g. gallery icons added in the LaMetric app) and appends new
    ones; "Mirror folder" makes the SKY show exactly the folder, in file
    name order.
    """
    files = dict(scan.images)
    existing = {g.get("name"): g for g in current if g.get("name")}
    plan = SyncPlan(icons=[])

    def from_file(name: str) -> dict[str, Any]:
        old = existing.get(name)
        if old is None:
            plan.added.append(name)
            return with_image_id({"icon": files[name], "name": name})
        if old.get("icon") == files[name]:
            plan.unchanged.append(name)
            return old
        plan.updated.append(name)
        # replaced content: a new id so the app shows the new image
        return with_image_id({**old, "icon": files[name]})

    if mirror:
        plan.icons = [from_file(name) for name, _ in scan.images]
        plan.removed = [
            g.get("name") or "unnamed" for g in current if g.get("name") not in files
        ]
        return plan

    for gif in current:
        name = gif.get("name")
        plan.icons.append(from_file(name) if name in files else gif)
    plan.icons.extend(
        from_file(name) for name, _ in scan.images if name not in existing
    )
    return plan

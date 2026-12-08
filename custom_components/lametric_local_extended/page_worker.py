"""Read and run settings pages in a separate process.

A settings page is a large script; its syntax tree has around a million
Python objects. Python's garbage collector walks such trees in one go,
which stalls every thread of the process for a moment (seconds on small
machines), including Home Assistant's event loop. So the pages are parsed,
analysed and run in a helper process: Home Assistant only sends the page and
the settings and gets plain data back.

The helper loads only this integration's page modules (no Home Assistant),
stays running while the integration is loaded, keeps the pages it runs for
live settings, and is started again when it ended. Requests are pickled over
its stdin/stdout.
"""

from __future__ import annotations

import os
import pickle
import struct
import subprocess
import sys
import threading
from typing import Any

PACKAGE = "lametric_page_worker_modules"  # private name inside the helper
_HEADER = struct.Struct("!I")
_BOOT = (
    "import sys, types\n"
    "sys.path[:0] = sys.argv[2:]\n"
    f"pkg = types.ModuleType({PACKAGE!r})\n"
    "pkg.__path__ = [sys.argv[1]]\n"
    f"sys.modules[{PACKAGE!r}] = pkg\n"
    f"from {PACKAGE}.page_worker import serve\n"
    "serve()\n"
)


class PageWorkerError(Exception):
    """The helper failed or answered with an error."""

    def __init__(self, kind: str, message: str) -> None:
        super().__init__(message)
        self.kind = kind


def _send(stream: Any, message: Any) -> None:
    data = pickle.dumps(message, protocol=pickle.HIGHEST_PROTOCOL)
    stream.write(_HEADER.pack(len(data)) + data)
    stream.flush()


def _receive(stream: Any) -> Any:
    header = stream.read(_HEADER.size)
    if len(header) < _HEADER.size:
        raise EOFError("helper process ended")
    (size,) = _HEADER.unpack(header)
    data = stream.read(size)
    if len(data) < size:
        raise EOFError("helper process ended")
    return pickle.loads(data)  # noqa: S301 - our own helper process


class PageWorker:
    """The helper process, as seen from Home Assistant (blocking calls).

    Calls are made from Home Assistant's executor; one at a time.
    """

    def __init__(self, timeout: float = 600) -> None:
        self._process: subprocess.Popen[bytes] | None = None
        self._lock = threading.Lock()
        self._timeout = timeout
        self._prepared: dict[str, tuple[Any, ...]] = {}
        self._sent: set[str] = set()  # pages the running helper has

    def _start(self) -> subprocess.Popen[bytes]:
        if self._process is not None and self._process.poll() is None:
            return self._process
        here = os.path.dirname(os.path.abspath(__file__))
        paths = [p for p in sys.path if p]
        self._process = subprocess.Popen(  # noqa: S603 - our own module
            [sys.executable, "-c", _BOOT, here, *paths],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        # pages prepared for the old process are prepared again on use
        self._sent = set()
        return self._process

    def call(self, name: str, *args: Any) -> Any:
        """Run ``name`` in the helper; raises PageWorkerError on errors."""
        with self._lock:
            process = self._start()
            watchdog = threading.Timer(self._timeout, process.kill)
            watchdog.start()
            try:
                assert process.stdin is not None and process.stdout is not None
                _send(process.stdin, (name, args))
                status, result = _receive(process.stdout)
            except (OSError, EOFError, pickle.PickleError) as error:
                process.kill()
                self._process = None
                raise PageWorkerError(
                    "helper", f"helper process failed: {error}"
                ) from error
            finally:
                watchdog.cancel()
        if status == "error":
            kind, message = result
            raise PageWorkerError(kind, message)
        return result

    # live pages -------------------------------------------------------------

    def prepare(self, key: str, *page: Any) -> None:
        """Remember a page for live use (sent to the helper when needed)."""
        self._prepared[key] = page
        self._sent.discard(key)

    def live(self, name: str, key: str, *args: Any) -> Any:
        """Read or change live settings of a prepared page."""
        if key not in self._prepared:
            raise PageWorkerError("helper", f"page {key} was not prepared")
        if key not in self._sent:
            self.call("prepare", key, *self._prepared[key])
            self._sent.add(key)
        try:
            return self.call(name, key, *args)
        except PageWorkerError as error:
            if error.kind != "unprepared":
                raise
            self.call("prepare", key, *self._prepared[key])  # helper restarted
            return self.call(name, key, *args)

    def close(self) -> None:
        """Stop the helper (integration unloaded)."""
        with self._lock:
            process, self._process = self._process, None
            self._sent = set()
        if process is not None and process.poll() is None:
            try:
                assert process.stdin is not None
                process.stdin.close()
                process.wait(timeout=5)
            except OSError, subprocess.TimeoutExpired:
                process.kill()


# Inside the helper process -------------------------------------------------------


def serve() -> None:
    """Answer requests on stdin until it closes."""
    stdin, stdout = sys.stdin.buffer, sys.stdout.buffer
    sys.stdout = sys.stderr  # stray prints must not break the protocol
    pages: dict[str, Any] = {}
    handlers = _handlers(pages)
    while True:
        try:
            name, args = _receive(stdin)
        except EOFError:
            return
        try:
            result: Any = ("ok", handlers[name](*args))
        except Exception as error:  # noqa: BLE001 - reported to the caller
            result = (
                "error",
                (getattr(error, "kind", type(error).__name__), str(error)[:500]),
            )
        _send(stdout, result)


def _handlers(pages: dict[str, Any]) -> dict[str, Any]:
    from .js_runtime import PageCode  # noqa: PLC0415 - only in the helper
    from .live_page import PageArgs, perform, snapshot  # noqa: PLC0415
    from .settings_analysis import DeviceFacts, analyse, to_json  # noqa: PLC0415

    class Unprepared(Exception):  # noqa: N818
        kind = "unprepared"

    def run_analysis(
        js: str,
        settings: dict[str, Any],
        facts: dict[str, Any] | None,
        data: dict[str, Any],
        title: str,
        layout: dict[str, Any] | None,
    ) -> dict[str, Any]:
        device = (
            DeviceFacts(
                features=frozenset(facts["features"]),
                model=facts["model"],
                screen_type=facts["screen_type"],
                screen_width=facts["screen_width"],
            )
            if facts is not None
            else None
        )
        return to_json(analyse(js, settings, device, data, title=title, layout=layout))

    def prepare(
        key: str,
        source: str,
        data: dict[str, Any],
        title: str,
        features: list[str],
        screen_type: str,
        layout: dict[str, Any],
    ) -> None:
        pages[key] = PageArgs(
            PageCode(source), data, title, features, screen_type, layout
        )

    def page(key: str) -> Any:
        if key not in pages:
            raise Unprepared(key)
        return pages[key]

    def run_snapshot(
        key: str, settings: dict[str, Any], locators: list[tuple[str, ...]]
    ) -> dict[tuple[str, ...], tuple[Any, list[tuple[str, Any]], list[str], list[int]]]:
        states = snapshot(page(key), settings, locators)
        return {k: (s.value, s.choices, s.items, s.groups) for k, s in states.items()}

    def run_perform(
        key: str, settings: dict[str, Any], locator: tuple[str, ...], value: Any
    ) -> dict[str, Any]:
        return perform(page(key), settings, locator, value)

    return {
        "analyse": run_analysis,
        "prepare": prepare,
        "snapshot": run_snapshot,
        "perform": run_perform,
        "ping": lambda: "pong",
    }


class InlinePageWorker:
    """The same requests answered in this process (tests)."""

    def __init__(self) -> None:
        self._pages: dict[str, Any] = {}
        self._handlers = _handlers(self._pages)

    def call(self, name: str, *args: Any) -> Any:
        try:
            return self._handlers[name](*args)
        except Exception as error:  # noqa: BLE001 - as the helper reports it
            kind = getattr(error, "kind", type(error).__name__)
            raise PageWorkerError(kind, str(error)) from error

    def prepare(self, key: str, *page: Any) -> None:
        self.call("prepare", key, *page)

    def live(self, name: str, key: str, *args: Any) -> Any:
        return self.call(name, key, *args)

    def close(self) -> None:
        """Nothing to stop."""

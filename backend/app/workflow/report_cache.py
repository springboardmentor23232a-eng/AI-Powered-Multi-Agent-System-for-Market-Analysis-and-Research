"""Keeps the last few built PDF and Excel files in memory, so a second download of the same report is instant.

Building a PDF takes 5 to 20 seconds in a fresh process: matplotlib first builds its font cache, and every chart is rendered.
The key includes the report's id and creation time, so a regenerated report is built again, never served from here.
Entries are bytes only, and the cache is bounded (MAX_ENTRIES), so memory stays small (a full PDF is about 0.4 MB).
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from collections.abc import Callable, Hashable

MAX_ENTRIES = 16

_entries: OrderedDict[Hashable, bytes] = OrderedDict()
_lock = threading.Lock()


def get_or_build(key: Hashable, build: Callable[[], bytes]) -> bytes:
    with _lock:
        if key in _entries:
            _entries.move_to_end(key)
            return _entries[key]
    data = build()  # built outside the lock: two requests for the same report may both build; the result is the same
    with _lock:
        _entries[key] = data
        _entries.move_to_end(key)
        while len(_entries) > MAX_ENTRIES:
            _entries.popitem(last=False)
    return data


def clear() -> None:
    with _lock:
        _entries.clear()

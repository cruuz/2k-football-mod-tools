"""Deliver background-task results to a widget only while that widget exists.

Every panel runs disc reads and writes on a ``QThreadPool`` and connects the
task's signals to small closures that update the panel.  PyQt invokes such a
closure even after the widget it captured has been destroyed: a queued
delivery (worker thread to GUI thread) that lands after the panel is torn down
runs against a dead C++ object.  That is a segmentation fault, not a Python
error -- the macOS CI runner died exactly this way when a window was deleted
while its commentary panel was still listing the speech banks of a disc.

``bound(owner, callback)`` returns a closure to connect in the callback's
place.  It delivers exactly as before while ``owner`` lives and becomes a
no-op once the owner's C++ object is gone (``sip.isdeleted``, for an owner
created in Python, which ``bound`` requires: sip marks the
wrapper in the destructor of its own subclass, before Qt's ``QObject``
destructor runs and before any later event delivery).  hf811 (12/31): it used
to listen to ``QObject.destroyed`` with a Python closure too; PyQt crashed in
that closure (a segmentation fault) when such an owner was destroyed during
event processing, as in test_build_share_readability.py followed by
test_disc_check_help_qt.py in one process.  It is deliberately still a closure, not
a QObject: PyQt ties a connected closure's lifetime to the signal's own
object, so a finished task and everything its callbacks captured are
collected exactly as they were; nothing accumulates per task.
"""
from __future__ import annotations

import threading
from typing import Callable
import weakref

from PyQt5 import sip
from PyQt5.QtCore import QObject

def bound(owner: QObject, callback: Callable[..., object]) -> Callable[..., None]:
    """``callback``, delivered only while ``owner`` exists.

    Connect the result instead of the bare closure::

        task.signals.finished.connect(bound(self, done))

    While the owner lives the callback is invoked with the signal's arguments
    exactly as before; after the owner's C++ object is destroyed the delivery
    is dropped instead of touching a dead widget. ``owner`` must be created in Python (every panel is): only for those does
    sip learn of the destruction, also when a C++ parent deletes it.
    """
    if not sip.ispycreated(owner):
        raise TypeError("bound() needs an owner created in Python; Qt's own objects are not tracked by sip")

    def deliver(*payload: object) -> None:
        if not sip.isdeleted(owner):
            callback(*payload)

    return deliver


# b81: a page task that writes a file must never be cut off by a close, and a close must never
# freeze the window waiting for it. ``writing`` counts a write from the moment it is scheduled
# until its operation returns on the worker thread; the Studio refuses an accepted close while
# ``writes_in_progress`` names one, and only the application-quit path (which cannot refuse) waits.
_WRITES = "_task_delivery_writes"
_WRITE_LOCK = threading.Lock()
_WRITERS: "weakref.WeakSet[QObject]" = weakref.WeakSet()


class _Write:
    """One counted write (compared by identity)."""

    __slots__ = ("label", "pool", "running")

    def __init__(self, label: str, pool: object) -> None:
        self.label, self.pool, self.running = label, pool, False


#: b81: how long an accepted close (and the quit) waits in total for page READS before it lets them go;
#: writes never get here (a close is refused while one runs, and the quit waits for them without a bound).
READ_WAIT_MS = 15_000


def writing(owner: QObject, label: str, operation: Callable[..., object],
            pool: object) -> Callable[..., object]:
    """``operation``, counted as a write of ``owner`` (described by ``label``) until it returns.

    Call it on the GUI thread just before the task is started, so a queued write counts too, and name
    the QThreadPool that will run it. If the task never reaches that pool (``start`` failed, or the code
    between this call and ``start`` raised), the write is dropped the first time it is looked at while the
    pool is idle: a started task keeps its pool's active count above zero until its operation returns, so
    "not running and the pool idle" can only mean "never started". The count therefore cannot leak and
    refuse every later close."""
    if pool is None:
        raise TypeError("writing() needs the QThreadPool that runs the write")
    entry = _Write(label, pool)
    with _WRITE_LOCK:
        owner.__dict__.setdefault(_WRITES, []).append(entry)
        _WRITERS.add(owner)
    entries = owner.__dict__[_WRITES]

    def run(*args: object, **kwargs: object) -> object:
        with _WRITE_LOCK:
            entry.running = True
            if not any(item is entry for item in entries):
                entries.append(entry)         # a close check dropped it before the task began: count it again
        try:
            return operation(*args, **kwargs)
        finally:
            with _WRITE_LOCK:
                for index, item in enumerate(entries):
                    if item is entry:
                        del entries[index]
                        break

    return run


def _live_writes(root: QObject) -> list[_Write]:
    with _WRITE_LOCK:
        owners = list(_WRITERS)
        live: list[_Write] = []
        for owner in owners:
            if sip.isdeleted(owner) or (owner is not root and not _descends(owner, root)):
                continue
            entries = owner.__dict__.get(_WRITES, [])
            for entry in list(entries):
                pool = entry.pool
                if not entry.running and (sip.isdeleted(pool) or pool.activeThreadCount() == 0):
                    entries[:] = [item for item in entries if item is not entry]   # never started: stop counting it
                    continue
                live.append(entry)
    return live


def writes_in_progress(root: QObject) -> tuple[str, ...]:
    """The labels of the writes still running (or queued to run) in ``root`` or in any QObject below it."""
    return tuple(dict.fromkeys(entry.label for entry in _live_writes(root)))


def write_pools(root: QObject) -> list[object]:
    """The pools that run (or are about to run) a counted write in ``root`` or below it."""
    pools: list[object] = []
    for entry in _live_writes(root):
        if not any(pool is entry.pool for pool in pools):
            pools.append(entry.pool)
    return pools


def _descends(child: QObject, root: QObject) -> bool:
    parent = child.parent()
    while parent is not None:
        if parent is root:
            return True
        parent = parent.parent()
    return False


#: worker thread stack for every Studio thread pool (b780 CI: see roomy_pool)
WORKER_STACK_BYTES = 8 << 20


def set_bar(bar, done: int, total: int) -> None:
    """Show ``done`` of ``total`` on a progress bar in thousandths: a disc has more bytes than Qt's 32-bit range holds."""
    if total > 0:
        bar.setRange(0, 1000)
        bar.setValue(max(0, min(1000, done * 1000 // total)))
    else:
        bar.setRange(0, 0)


def roomy_pool(pool):
    """``pool`` with an 8 MiB stack for the threads it starts from now on; returns the pool.

    Qt starts pool threads with the platform's default secondary-thread stack, which is 512 KiB on macOS. b780 CI
    (macos-latest, Python 3.11/3.12): the Studio's prepare task imported nfl2k5_team_sleeves, hence numpy, on a pool
    thread, and numpy's import-time macOS self-check (polyfit through Accelerate) overflowed that stack: "Fatal Python
    error: Bus error", the whole Studio gone. CPython gives its own threads 16 MiB on macOS; the Studio's pools now get
    8 MiB everywhere (Linux's default already; Windows' default is 1 MiB)."""
    if pool.stackSize() < WORKER_STACK_BYTES:      # 0 means the platform default
        pool.setStackSize(WORKER_STACK_BYTES)
    return pool


__all__ = ["bound", "roomy_pool", "set_bar", "writing", "writes_in_progress", "write_pools", "READ_WAIT_MS",
           "WORKER_STACK_BYTES"]

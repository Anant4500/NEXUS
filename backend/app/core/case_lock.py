"""One at a time for each case.

An analysis first looks whether the present data was analysed before, and only
then writes its findings. When two people started it at the same moment, both
found nothing, and every finding was stored twice. Now the second one waits,
and then finds the results of the first.
"""

from __future__ import annotations

import functools
import threading
from contextlib import contextmanager

from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool

from . import database

# A fixed number of locks, shared by the cases: two different cases seldom
# have to wait for each other, and nothing piles up in memory.
_LOCKS = [threading.Lock() for _ in range(64)]
_mine = threading.local()   # the cases this thread is already working on
_KEY = 0x4E58               # tells our locks in PostgreSQL from anybody else's
_waiting_room = None


@contextmanager
def _across_servers(case_id: int):
    """With PostgreSQL several server processes may share the database, so it
    keeps the lock too. SQLite is only ever used by a single one."""
    global _waiting_room
    if database.engine.dialect.name != "postgresql":
        yield
        return
    if _waiting_room is None:
        # connections of its own: the waiting must not use up the others
        _waiting_room = create_engine(database.engine.url, poolclass=NullPool)
    with _waiting_room.connect() as connection:
        connection.execute(text("SELECT pg_advisory_lock(:a, :b)"), {"a": _KEY, "b": case_id})
        yield               # closing the connection gives the lock back


def one_at_a_time(work):
    """For functions ``work(db, case, ...)`` that must not run twice at once
    for the same case. They may call each other."""
    @functools.wraps(work)
    def guarded(db, case, *args, **kwargs):
        if not hasattr(_mine, "cases"):
            _mine.cases = set()
        case_id = case.id
        if case_id in _mine.cases:
            return work(db, case, *args, **kwargs)
        with _LOCKS[case_id % len(_LOCKS)], _across_servers(case_id):
            _mine.cases.add(case_id)
            try:
                db.commit()      # from here on, see what the one before us saved
                db.expire_all()
                return work(db, case, *args, **kwargs)
            finally:
                _mine.cases.discard(case_id)
    return guarded

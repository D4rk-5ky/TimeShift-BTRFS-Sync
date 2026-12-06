"""Local advisory file locking for coordinated operations."""

from __future__ import annotations

from pathlib import Path
import fcntl



class FileLock:
    """flock() based non-blocking exclusive lock on the local machine."""

    def __init__(self, path: Path):
        self.path = path
        self._fh = None

    def __enter__(self):
        if not self.path.parent.is_dir():
            raise FileNotFoundError(
                f"Lock directory does not exist or is not a directory: {self.path.parent}. "
                "Real sync/prune should create it during lock path preflight before FileLock opens the lock file."
            )
        self._fh = self.path.open("w")
        try:
            fcntl.flock(self._fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BaseException:
            # Lock held elsewhere (BlockingIOError) or interrupted: do not leak the handle.
            self._fh.close()
            self._fh = None
            raise
        self._fh.write("locked\n")
        self._fh.flush()
        return self

    def __exit__(self, exc_type, exc, tb):
        if self._fh:
            fcntl.flock(self._fh.fileno(), fcntl.LOCK_UN)
            self._fh.close()
            self._fh = None

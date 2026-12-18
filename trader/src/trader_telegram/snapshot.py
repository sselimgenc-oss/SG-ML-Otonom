"""Resolve the currently published immutable panel data generation."""
from pathlib import Path
from contextlib import contextmanager
import fcntl
import os


def resolve_data_dir(data_dir: Path) -> Path:
    """Pin one validated current generation, falling back only for legacy installs."""
    root = Path(data_dir)
    current = root / "current"
    if not current.is_symlink() and not current.exists():
        return root
    try:
        target = current.resolve(strict=True)
        snapshots = (root / ".snapshots").resolve(strict=True)
    except OSError as exc:
        raise ValueError(f"Invalid snapshot current pointer: {current}") from exc
    if target.parent != snapshots or not target.is_dir():
        raise ValueError(f"Snapshot current target is outside .snapshots: {current}")
    return target


@contextmanager
def pin_data_dir(data_dir: Path):
    """Hold a shared generation-directory lock while a reader consumes it."""
    while True:
        target = resolve_data_dir(data_dir)
        if target == Path(data_dir):
            yield target
            return
        try:
            fd = os.open(target, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        except FileNotFoundError:
            continue
        try:
            fcntl.flock(fd, fcntl.LOCK_SH)
            if target.is_dir():
                yield target
                return
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)

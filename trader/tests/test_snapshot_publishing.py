import importlib.util
import json
from pathlib import Path

import pytest

from trader_telegram.snapshot import resolve_data_dir
from trader_telegram.config import ControlCenterConfig
from trader_telegram import reader


SCRIPT = Path(__file__).parents[1] / "scripts" / "sync_panel_readonly.py"
SPEC = importlib.util.spec_from_file_location("sync_panel_readonly", SCRIPT)
publisher = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(publisher)


def test_resolve_pins_current_generation_and_legacy_fallback(tmp_path):
    root = tmp_path / "data"
    assert resolve_data_dir(root) == root
    snapshots = root / ".snapshots"
    first = snapshots / "generation-one"
    second = snapshots / "generation-two"
    first.mkdir(parents=True)
    second.mkdir()
    (root / "current").symlink_to(Path(".snapshots/generation-one"))
    pinned = resolve_data_dir(root)
    (root / "current").unlink()
    (root / "current").symlink_to(Path(".snapshots/generation-two"))
    assert pinned == first
    assert resolve_data_dir(root) == second


def test_reader_reads_legacy_then_current_generation(tmp_path, monkeypatch):
    root = tmp_path / "data"
    root.mkdir()
    legacy = root / "status.json"
    legacy.write_text('{}')
    cfg = ControlCenterConfig("token", 1, 1, root, tmp_path / "state",
                              tmp_path / "strategies.json", tmp_path / "universe.json")
    seen = []
    original = reader._read_json_safe

    def capture(path):
        if path.name == "status.json":
            seen.append(path)
        return original(path)

    monkeypatch.setattr(reader, "_read_json_safe", capture)
    reader.load_readonly_snapshot(cfg)
    assert seen[-1] == legacy
    generation = root / ".snapshots" / "generation-reader"
    generation.mkdir(parents=True)
    (generation / "status.json").write_text('{}')
    (root / "current").symlink_to(Path(".snapshots/generation-reader"))
    reader.load_readonly_snapshot(cfg)
    assert seen[-1] == generation / "status.json"


def test_failed_publication_preserves_current(tmp_path, monkeypatch):
    src, dst = tmp_path / "source", tmp_path / "published"
    src.mkdir()
    (src / "status.json").write_text('{}')
    publisher.publish_snapshot(src, dst)
    old_target = (dst / "current").resolve()
    original = publisher.sync_readonly_copies

    def incomplete(source, target):
        result = original(source, target)
        (target / "status.json").write_text("[]")
        return result

    monkeypatch.setattr(publisher, "sync_readonly_copies", incomplete)
    (src / "status.json").write_text('{"changed":true}')
    with pytest.raises(RuntimeError):
        publisher.publish_snapshot(src, dst)
    assert (dst / "current").resolve() == old_target

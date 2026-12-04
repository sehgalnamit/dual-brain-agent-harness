from __future__ import annotations

import pytest

from src.context.long_term_memory import LongTermMemoryError, LongTermMemoryStore


def test_write_then_read_round_trip(tmp_path):
    store = LongTermMemoryStore(tmp_path)
    store.write("notes.md", "hello world")
    assert store.read("notes.md") == "hello world"


def test_write_creates_nested_directories(tmp_path):
    store = LongTermMemoryStore(tmp_path)
    store.write("sessions/s1/log.txt", "entry one")
    assert store.read("sessions/s1/log.txt") == "entry one"


def test_append_mode_adds_to_existing_content(tmp_path):
    store = LongTermMemoryStore(tmp_path)
    store.write("log.txt", "first\n")
    store.write("log.txt", "second\n", append=True)
    assert store.read("log.txt") == "first\nsecond\n"


def test_read_missing_file_raises(tmp_path):
    store = LongTermMemoryStore(tmp_path)
    with pytest.raises(LongTermMemoryError):
        store.read("does_not_exist.md")


def test_exists_reflects_written_files(tmp_path):
    store = LongTermMemoryStore(tmp_path)
    assert store.exists("notes.md") is False
    store.write("notes.md", "content")
    assert store.exists("notes.md") is True


def test_list_returns_all_files_under_prefix(tmp_path):
    store = LongTermMemoryStore(tmp_path)
    store.write("a.md", "a")
    store.write("sub/b.md", "b")
    store.write("sub/c.md", "c")
    assert store.list() == ["a.md", "sub/b.md", "sub/c.md"]
    assert store.list("sub") == ["sub/b.md", "sub/c.md"]


def test_delete_removes_file(tmp_path):
    store = LongTermMemoryStore(tmp_path)
    store.write("notes.md", "content")
    store.delete("notes.md")
    assert store.exists("notes.md") is False


def test_delete_missing_file_is_a_noop(tmp_path):
    store = LongTermMemoryStore(tmp_path)
    store.delete("does_not_exist.md")  # should not raise


@pytest.mark.parametrize("traversal_path", ["../escape.md", "../../etc/passwd", "sub/../../escape.md"])
def test_path_traversal_is_rejected(tmp_path, traversal_path):
    store = LongTermMemoryStore(tmp_path)
    with pytest.raises(LongTermMemoryError):
        store.write(traversal_path, "malicious")
    with pytest.raises(LongTermMemoryError):
        store.read(traversal_path)

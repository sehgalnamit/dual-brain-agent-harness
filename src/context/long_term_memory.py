"""Long-term memory tool: a sandboxed, cross-session memory store.

Mirrors Claude's ``memory`` tool (the ``memory_20250818`` tool type -- see
https://platform.claude.com/docs/en/build-with-claude/context-editing): a
filesystem-like directory the agent can read/write *across conversations*,
explicitly separate from the in-session episodic/working memory in
``src/context/memory_manager.py``. Claude's docs pair this with *context
editing*: when old tool results/thinking blocks are about to be cleared from
a conversation, the agent gets a chance to snapshot anything important into
this store first -- see ``MemoryManager.apply_context_editing`` and
``AgentHarness._apply_context_editing`` for the paired implementation.

Every write is RBAC-gated the same way any other tool call is (see
``src/harness/feedforward_guards.py``) -- long-term memory is not a
backdoor around the harness's governance.
"""

from __future__ import annotations

from pathlib import Path

__all__ = ["LongTermMemoryError", "LongTermMemoryStore"]


class LongTermMemoryError(ValueError):
    """Raised for unsafe paths (traversal attempts) or missing files."""


class LongTermMemoryStore:
    """Sandboxed, filesystem-backed key-value-ish store rooted at ``root_dir``.

    All paths are resolved relative to ``root_dir`` and verified to stay
    within it -- ``"../../etc/passwd"``-style traversal raises
    ``LongTermMemoryError`` rather than escaping the sandbox.
    """

    def __init__(self, root_dir: str | Path) -> None:
        self.root_dir = Path(root_dir).resolve()
        self.root_dir.mkdir(parents=True, exist_ok=True)

    def _resolve(self, relative_path: str) -> Path:
        candidate = (self.root_dir / relative_path).resolve()
        if candidate != self.root_dir and self.root_dir not in candidate.parents:
            raise LongTermMemoryError(f"Path escapes the memory sandbox: {relative_path!r}")
        return candidate

    def write(self, relative_path: str, content: str, *, append: bool = False) -> None:
        path = self._resolve(relative_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        mode = "a" if append else "w"
        with path.open(mode, encoding="utf-8") as fh:
            fh.write(content)

    def read(self, relative_path: str) -> str:
        path = self._resolve(relative_path)
        if not path.is_file():
            raise LongTermMemoryError(f"No such memory file: {relative_path!r}")
        return path.read_text(encoding="utf-8")

    def exists(self, relative_path: str) -> bool:
        return self._resolve(relative_path).is_file()

    def list(self, prefix: str = "") -> list[str]:
        base = self._resolve(prefix) if prefix else self.root_dir
        if not base.exists():
            return []
        return sorted(
            str(p.relative_to(self.root_dir)).replace("\\", "/")
            for p in base.rglob("*")
            if p.is_file()
        )

    def delete(self, relative_path: str) -> None:
        path = self._resolve(relative_path)
        if path.is_file():
            path.unlink()

"""Gen 3: RFC 6902 JSON Patch engine and Kleppmann Monotonic CAS Fencing State Bus."""

from __future__ import annotations

import copy
import json
import os
import sqlite3
import threading
from pathlib import Path
from typing import Any

from flowmind.schemas import RFC6902Op


class JsonPatchError(ValueError):
    """Raised when an RFC 6902 patch operation fails or violates test precondition."""


class StaleFencingTokenError(RuntimeError):
    """Raised when a zombie agent attempts a state mutation with a stale fencing token."""


def _decode_pointer(pointer: str) -> list[str]:
    if pointer == "":
        return []
    if not pointer.startswith("/"):
        raise JsonPatchError(f"Invalid JSON Pointer '{pointer}': must start with '/'")
    parts = pointer[1:].split("/")
    return [p.replace("~1", "/").replace("~0", "~") for p in parts]


def _resolve_parent(doc: Any, tokens: list[str]) -> tuple[Any, str]:
    if not tokens:
        raise JsonPatchError("Operation cannot target empty root pointer without parent")
    curr = doc
    for tok in tokens[:-1]:
        if isinstance(curr, list):
            if tok == "-":
                raise JsonPatchError("'-' only valid as final array index")
            idx = int(tok)
            curr = curr[idx]
        elif isinstance(curr, dict):
            if tok not in curr:
                raise JsonPatchError(f"Missing intermediate key '{tok}'")
            curr = curr[tok]
        else:
            raise JsonPatchError(f"Cannot traverse into non-container at '{tok}'")
    return curr, tokens[-1]


def _get_value(doc: Any, pointer: str) -> Any:
    tokens = _decode_pointer(pointer)
    curr = doc
    for tok in tokens:
        if isinstance(curr, list):
            curr = curr[int(tok)]
        elif isinstance(curr, dict):
            if tok not in curr:
                raise JsonPatchError(f"Missing key '{tok}' in pointer '{pointer}'")
            curr = curr[tok]
        else:
            raise JsonPatchError(f"Cannot traverse '{tok}' in pointer '{pointer}'")
    return curr


def _apply_dict_op(parent: dict[str, Any], key: str, op: RFC6902Op) -> None:
    if op.op == "add":
        parent[key] = copy.deepcopy(op.value)
    elif op.op == "replace":
        if key not in parent:
            raise JsonPatchError(f"Replace target '{op.path}' does not exist")
        parent[key] = copy.deepcopy(op.value)
    elif op.op == "remove":
        if key not in parent:
            raise JsonPatchError(f"Remove target '{op.path}' does not exist")
        del parent[key]


def _parse_list_index(key: str, length: int, allow_append: bool = False) -> int:
    if allow_append and key == "-":
        return length
    try:
        idx = int(key)
    except ValueError as exc:
        raise JsonPatchError(f"Invalid array index '{key}'") from exc
    upper = length if allow_append else length - 1
    if idx < 0 or idx > upper:
        raise JsonPatchError(f"Array index out of range: {idx} (len={length})")
    return idx


def _apply_list_op(parent: list[Any], key: str, op: RFC6902Op) -> None:
    if op.op == "add":
        idx = _parse_list_index(key, len(parent), allow_append=True)
        parent.insert(idx, copy.deepcopy(op.value))
    elif op.op == "replace":
        idx = _parse_list_index(key, len(parent))
        parent[idx] = copy.deepcopy(op.value)
    elif op.op == "remove":
        idx = _parse_list_index(key, len(parent))
        parent.pop(idx)


def apply_json_patch(document: dict[str, Any], ops: list[RFC6902Op | dict[str, Any]]) -> dict[str, Any]:
    """Apply RFC 6902 JSON Patch atomically; returns new document or raises JsonPatchError."""
    doc = copy.deepcopy(document)
    parsed_ops = [op if isinstance(op, RFC6902Op) else RFC6902Op.model_validate(op) for op in ops]

    for op in parsed_ops:
        if op.op == "test":
            actual = _get_value(doc, op.path)
            if actual != op.value:
                raise JsonPatchError(f"RFC 6902 test failed at '{op.path}': {actual!r} != {op.value!r}")
            continue
        if op.op in ("move", "copy"):
            if not op.from_path:
                raise JsonPatchError(f"Operation '{op.op}' requires 'from' pointer")
            val = copy.deepcopy(_get_value(doc, op.from_path))
            if op.op == "move":
                doc = apply_json_patch(doc, [RFC6902Op(op="remove", path=op.from_path)])
            doc = apply_json_patch(doc, [RFC6902Op(op="add", path=op.path, value=val)])
            continue

        tokens = _decode_pointer(op.path)
        if not tokens:
            if op.op in ("add", "replace") and isinstance(op.value, dict):
                doc = copy.deepcopy(op.value)
                continue
            raise JsonPatchError(f"Cannot apply '{op.op}' to root document")

        parent, key = _resolve_parent(doc, tokens)
        if isinstance(parent, dict):
            _apply_dict_op(parent, key, op)
        elif isinstance(parent, list):
            _apply_list_op(parent, key, op)
        else:
            raise JsonPatchError(f"Invalid container type at '{op.path}'")

    return doc


class CASStateBus:
    """Kleppmann monotonic CAS fencing state bus with RFC 6902 patch commits.

    Supports in-memory/SQLite CAS by default, and respects FLOWMIND_STATE_BUS_BACKEND
    ('memory', 'sqlite', 'redis', 'nats').
    """

    def __init__(
        self,
        initial_token: int = 4902,
        backend: str | None = None,
        sqlite_path: str | Path | None = None,
    ) -> None:
        self.backend = (backend or os.environ.get("FLOWMIND_STATE_BUS_BACKEND", "memory")).lower()
        self._lock = threading.Lock()
        self._max_accepted_token = initial_token
        self._revision = 1
        self._state: dict[str, Any] = {
            "fencing_token": initial_token,
            "ast": {"state": "NOMINAL", "mutated_files": []},
            "verified_milestones": [],
            "dead_ends_log": [],
            "active_stint": {
                "stint_id": 1,
                "player": "Coder-Alpha",
                "tier": 2,
                "kv_cache_ttl": 3600,
            },
        }
        self._sqlite_conn: sqlite3.Connection | None = None
        if self.backend == "sqlite" or sqlite_path is not None:
            db_path = Path(sqlite_path) if sqlite_path else Path.cwd() / ".flowmind" / "state_bus.db"
            db_path.parent.mkdir(parents=True, exist_ok=True)
            self._sqlite_conn = sqlite3.connect(str(db_path), check_same_thread=False)
            self._init_sqlite()

    def _init_sqlite(self) -> None:
        assert self._sqlite_conn is not None
        self._sqlite_conn.execute(
            "CREATE TABLE IF NOT EXISTS kv_cas (key TEXT PRIMARY KEY, revision INTEGER, token INTEGER, payload TEXT)"
        )
        cur = self._sqlite_conn.execute(
            "SELECT revision, token, payload FROM kv_cas WHERE key = 'flowmind-state'"
        ).fetchone()
        if cur:
            self._revision = int(cur[0])
            self._max_accepted_token = max(self._max_accepted_token, int(cur[1]))
            self._state = json.loads(cur[2])
        else:
            self._sqlite_conn.execute(
                "INSERT INTO kv_cas (key, revision, token, payload) VALUES (?, ?, ?, ?)",
                ("flowmind-state", self._revision, self._max_accepted_token, json.dumps(self._state)),
            )
            self._sqlite_conn.commit()

    @property
    def max_accepted_token(self) -> int:
        return self._max_accepted_token

    @property
    def revision(self) -> int:
        return self._revision

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self._state)

    def acquire_next_fencing_token(self) -> int:
        with self._lock:
            self._max_accepted_token += 1
            self._state["fencing_token"] = self._max_accepted_token
            self._revision += 1
            self._persist_sqlite()
            return self._max_accepted_token

    def commit_patch(
        self,
        fencing_token: int,
        ops: list[RFC6902Op | dict[str, Any]],
        expected_revision: int | None = None,
    ) -> dict[str, Any]:
        """Atomically apply RFC 6902 patch iff fencing_token >= max_accepted_token (and CAS revision matches)."""
        with self._lock:
            if fencing_token < self._max_accepted_token:
                raise StaleFencingTokenError(
                    f"Split-brain write rejected: fencing_token={fencing_token} < max_accepted_token={self._max_accepted_token}"
                )
            if expected_revision is not None and expected_revision != self._revision:
                raise StaleFencingTokenError(
                    f"CAS revision mismatch: expected {expected_revision}, current {self._revision}"
                )

            prev_state = self._state
            prev_token = self._max_accepted_token
            prev_rev = self._revision
            try:
                new_state = apply_json_patch(self._state, ops)
                if fencing_token > self._max_accepted_token:
                    self._max_accepted_token = fencing_token
                new_state["fencing_token"] = self._max_accepted_token
                self._state = new_state
                self._revision += 1
                self._persist_sqlite()
            except Exception:
                self._state = prev_state
                self._max_accepted_token = prev_token
                self._revision = prev_rev
                raise
            return copy.deepcopy(self._state)

    def _persist_sqlite(self) -> None:
        if self._sqlite_conn is None:
            return
        self._sqlite_conn.execute(
            "UPDATE kv_cas SET revision = ?, token = ?, payload = ? WHERE key = 'flowmind-state'",
            (self._revision, self._max_accepted_token, json.dumps(self._state)),
        )
        self._sqlite_conn.commit()

    def close(self) -> None:
        if self._sqlite_conn is not None:
            self._sqlite_conn.close()
            self._sqlite_conn = None

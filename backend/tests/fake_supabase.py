"""In-memory stand-in for the Supabase client, covering the calls the service layer makes.

Rows live in ``tables``; stored files live in ``storage_objects``. The brands table
enforces the case-insensitive unique name per owner the way the real
``uq_brands_owner_name_ci`` index does, and rows get ids and timestamps on insert.
"""

from copy import deepcopy
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

from postgrest.exceptions import APIError
from storage3.exceptions import StorageException


def _now() -> str:
    return datetime.now(UTC).isoformat()


class _Query:
    def __init__(self, client: "FakeSupabaseClient", table: str):
        self._client = client
        self._table = table
        self._filters: list = []
        self._action = "select"
        self._payload = None
        self._single = False
        self._orders: list[tuple[str, bool]] = []
        self._limit: int | None = None
        self._on_conflict: str | None = None
        self._negate_next = False
        self._ignore_duplicates = False

    # -- actions -----------------------------------------------------------
    def select(self, _columns="*"):
        self._action = "select"
        return self

    def insert(self, payload):
        self._action, self._payload = "insert", payload
        return self

    def update(self, payload):
        self._action, self._payload = "update", payload
        return self

    def upsert(self, payload, on_conflict=None, ignore_duplicates=False):
        self._action, self._payload, self._on_conflict = "upsert", payload, on_conflict
        self._ignore_duplicates = ignore_duplicates
        return self

    def delete(self):
        self._action = "delete"
        return self

    # -- filters -----------------------------------------------------------
    def _add(self, predicate):
        if self._negate_next:
            self._negate_next = False
            self._filters.append(lambda row: not predicate(row))
        else:
            self._filters.append(predicate)
        return self

    def eq(self, key, value):
        return self._add(lambda row: row.get(key) == value)

    def in_(self, key, values):
        values = list(values)
        return self._add(lambda row: row.get(key) in values)

    def lt(self, key, value):
        return self._add(lambda row: row.get(key) is not None and _sortable(row[key]) < _sortable(value))

    def is_(self, key, value):
        expected = None if value == "null" else value
        return self._add(lambda row: row.get(key) is expected)

    @property
    def not_(self):
        self._negate_next = True
        return self

    def or_(self, expression):
        """PostgREST ``or`` filter: ``col.op.value`` terms and nested ``and(...)`` groups."""
        return self._add(_parse_or(expression))

    def order(self, key, desc=False):
        self._orders.append((key, desc))
        return self

    def limit(self, count):
        self._limit = count
        return self

    def maybe_single(self):
        self._single = True
        return self

    def single(self):
        self._single = True
        return self

    # -- execution ---------------------------------------------------------
    def _matching(self) -> list[dict]:
        rows = self._client.tables.setdefault(self._table, [])
        return [row for row in rows if all(f(row) for f in self._filters)]

    def execute(self):
        rows = self._client.tables.setdefault(self._table, [])
        if self._action == "select":
            data = [deepcopy(row) for row in self._matching()]
            for key, desc in reversed(self._orders):
                data.sort(key=lambda row: _sortable(row.get(key)), reverse=desc)
            if self._limit is not None:
                data = data[: self._limit]
            if self._single:
                if not data:
                    return None
                return SimpleNamespace(data=data[0])
            return SimpleNamespace(data=data)
        if self._action == "insert":
            payloads = self._payload if isinstance(self._payload, list) else [self._payload]
            inserted = [self._client._insert(self._table, p) for p in payloads]
            return SimpleNamespace(data=[deepcopy(r) for r in inserted])
        if self._action == "update":
            updated = []
            for row in self._matching():
                candidate = {**row, **self._payload}
                self._client._check_constraints(self._table, candidate, exclude=row)
                row.update(self._payload)
                row["updated_at"] = _now()
                updated.append(deepcopy(row))
            return SimpleNamespace(data=updated)
        if self._action == "upsert":
            key = self._on_conflict
            existing = next((r for r in rows if r.get(key) == self._payload.get(key)), None)
            if existing is None:
                return SimpleNamespace(data=[deepcopy(self._client._insert(self._table, self._payload))])
            if self._ignore_duplicates:
                return SimpleNamespace(data=[])
            existing.update(self._payload)
            existing["updated_at"] = _now()
            return SimpleNamespace(data=[deepcopy(existing)])
        if self._action == "delete":
            doomed = self._matching()
            self._client.tables[self._table] = [r for r in rows if r not in doomed]
            return SimpleNamespace(data=[deepcopy(r) for r in doomed])
        raise AssertionError(f"unsupported action {self._action}")


def _sortable(value):
    """Order timestamps by instant, as Postgres does, not by their text."""
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return value
    return value


_COMPARE = {
    "eq": lambda a, b: a == b,
    "lt": lambda a, b: a < b,
    "gt": lambda a, b: a > b,
}


def _split_top_level(expression: str) -> list[str]:
    parts, depth, current = [], 0, ""
    for char in expression:
        if char == "," and depth == 0:
            parts.append(current)
            current = ""
            continue
        depth += {"(": 1, ")": -1}.get(char, 0)
        current += char
    parts.append(current)
    return parts


def _parse_term(term: str):
    if term.startswith("and(") and term.endswith(")"):
        inner = [_parse_term(t) for t in _split_top_level(term[4:-1])]
        return lambda row: all(p(row) for p in inner)
    column, op, value = term.split(".", 2)
    compare = _COMPARE[op]
    return lambda row: compare(_sortable(row.get(column)), _sortable(value))


def _parse_or(expression: str):
    terms = [_parse_term(t) for t in _split_top_level(expression)]
    return lambda row: any(p(row) for p in terms)


class _Bucket:
    def __init__(self, client: "FakeSupabaseClient", bucket: str):
        self._client = client
        self._bucket = bucket

    def upload(self, path, data, _options=None):
        self._client.storage_objects[(self._bucket, path)] = data
        return SimpleNamespace(path=path)

    def download(self, path):
        return self._client.storage_objects[(self._bucket, path)]

    def remove(self, paths):
        if self._client.storage_remove_error is not None:
            raise self._client.storage_remove_error
        for path in paths:
            self._client.storage_objects.pop((self._bucket, path), None)
        return []


class _Storage:
    def __init__(self, client: "FakeSupabaseClient"):
        self._client = client

    def from_(self, bucket):
        return _Bucket(self._client, bucket)


class _Rpc:
    def __init__(self, client: "FakeSupabaseClient", name: str, params: dict):
        self._client = client
        self._name = name
        self._params = params

    def execute(self):
        self._client.rpc_calls.append((self._name, self._params))
        if self._name == "read_vault_secret":
            return SimpleNamespace(data=self._client.vault_secrets.get(self._params["secret_id"]))
        if self._name == "insert_capped_agent_generation":
            return SimpleNamespace(data=self._insert_capped_agent_generation())
        return SimpleNamespace(data=None)

    def _insert_capped_agent_generation(self) -> list[dict]:
        """Mirrors supabase/migrations/00019: count the owner's running Agent rows, then insert.

        The SQL function in 00019 is the source of truth; change this copy with it.

        The fake runs one call at a time, so it needs no stand-in for the advisory lock.
        """
        p = self._params
        brands = self._client.tables.get("brands", [])
        brand = next((b for b in brands if b["id"] == p["p_brand_id"]), None)
        if brand is None:
            raise APIError({"message": f"brand {p['p_brand_id']} not found", "code": "P0002"})
        owned = {b["id"] for b in brands if b["owner_user_id"] == brand["owner_user_id"]}
        stale_before = datetime.fromisoformat(p["p_stale_before"])
        running = [
            g for g in self._client.tables.get("generations", [])
            if g["brand_id"] in owned
            and g.get("source", "web") == "agent"
            and g["status"] in ("pending", "processing")
            and _sortable(g["created_at"]) >= stale_before
        ]
        if len(running) >= p["p_limit"]:
            return []
        columns = (
            "id", "brand_id", "prompt", "provider", "model", "platform_preset",
            "width", "height", "logo_mode",
        )
        row = {c: p[f"p_{c}"] for c in columns}
        return [deepcopy(self._client._insert("generations", {**row, "status": "pending", "source": "agent"}))]


class FakeSupabaseClient:
    def __init__(self):
        self.tables: dict[str, list[dict]] = {}
        self.storage_objects: dict[tuple[str, str], bytes] = {}
        self.rpc_calls: list[tuple[str, dict]] = []
        self.vault_secrets: dict[str, str] = {}
        self.storage_remove_error: Exception | None = None
        self.storage = _Storage(self)

    def table(self, name: str) -> _Query:
        return _Query(self, name)

    def rpc(self, name: str, params: dict) -> _Rpc:
        return _Rpc(self, name, params)

    # -- helpers for tests -------------------------------------------------
    def seed(self, table: str, **row) -> dict:
        return deepcopy(self._insert(table, row))

    def rows(self, table: str) -> list[dict]:
        return deepcopy(self.tables.get(table, []))

    def fail_storage_removal(self, message="Storage unavailable", status=500) -> None:
        error = StorageException(message)
        error.message, error.status, error.code = message, status, "StorageError"
        self.storage_remove_error = error

    # -- internals ---------------------------------------------------------
    def _insert(self, table: str, payload: dict) -> dict:
        now = _now()
        row = {"id": str(uuid4()), "created_at": now, "updated_at": now, **payload}
        if table == "profiles":
            row.setdefault("user_id", str(uuid4()))
        if table == "generations":
            row.setdefault("kind", "image")  # the column default in migration 00020
        self._check_constraints(table, row)
        self.tables.setdefault(table, []).append(row)
        return row

    def _check_constraints(self, table: str, candidate: dict, exclude: dict | None = None) -> None:
        if table != "brands":
            return
        for row in self.tables.get("brands", []):
            if row is exclude:
                continue
            if (
                row["owner_user_id"] == candidate["owner_user_id"]
                and row["name"].lower() == candidate["name"].lower()
            ):
                raise APIError(
                    {
                        "message": 'duplicate key value violates unique constraint "uq_brands_owner_name_ci"',
                        "code": "23505",
                        "hint": None,
                        "details": None,
                    }
                )

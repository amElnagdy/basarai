import time
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from jwt import PyJWKClientConnectionError, PyJWKClientError

import app.core.auth as auth_mod
from app.config import settings
from app.core.auth import get_current_user

ISSUER = settings.CLERK_ISSUER
AZP = settings.CLERK_AUTHORIZED_PARTIES.split(",")[0].strip()
CLERK_SUB = "user_2abcTEST"
PROFILE_ID = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
_MISSING = object()


@pytest.fixture
def private_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def patch_jwks(monkeypatch, private_key):
    class FakeSigningKey:
        key = private_key.public_key()

    monkeypatch.setattr(
        auth_mod._jwks_client,
        "get_signing_key_from_jwt",
        lambda _token: FakeSigningKey(),
    )
    return private_key


def make_token(private_key, algorithm="RS256", **overrides):
    now = int(time.time())
    payload = {
        "sub": CLERK_SUB,
        "email": "user@example.com",
        "iss": ISSUER,
        "azp": AZP,
        "iat": now,
        "nbf": now - 1,
        "exp": now + 3600,
    }
    for key, value in overrides.items():
        if value is _MISSING:
            payload.pop(key, None)
        else:
            payload[key] = value
    return jwt.encode(payload, private_key, algorithm=algorithm)


def _credentials(token: str) -> HTTPAuthorizationCredentials:
    return HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)


def _call(token: str):
    return get_current_user(credentials=_credentials(token))


class FakeQuery:
    def __init__(self, owner, table):
        self._owner = owner
        self._table = table
        self._op = None

    def select(self, *_args, **_kwargs):
        self._op = "select"
        self._owner.selects.append(self._table)
        return self

    def eq(self, column, value):
        self._owner.eq_calls.append((self._table, column, value))
        return self

    def upsert(self, json, **kwargs):
        self._op = "upsert"
        self._owner.upsert_calls.append((self._table, json, kwargs))
        return self

    def execute(self):
        if self._op == "select":
            data = (
                self._owner.first_select
                if len(self._owner.selects) == 1
                else self._owner.later_select
            )
            return SimpleNamespace(data=data)
        if self._op == "upsert":
            return SimpleNamespace(data=self._owner.upsert_result)
        return SimpleNamespace(data=None)


class FakeClient:
    def __init__(self, first_select, later_select=None, upsert_result=None):
        self.first_select = first_select
        self.later_select = later_select if later_select is not None else first_select
        self.upsert_result = upsert_result
        self.selects = []
        self.eq_calls = []
        self.upsert_calls = []

    def table(self, name):
        return FakeQuery(self, name)


def _patch_profile(monkeypatch, client: FakeClient):
    monkeypatch.setattr(auth_mod, "get_service_client", lambda: client)


def _assert_profile_lookup(client: FakeClient):
    assert client.eq_calls
    assert all(
        call == ("profiles", "clerk_user_id", CLERK_SUB) for call in client.eq_calls
    )


def test_valid_token_returns_internal_uuid(monkeypatch, patch_jwks, private_key):
    client = FakeClient(first_select=[{"user_id": PROFILE_ID}])
    _patch_profile(monkeypatch, client)
    user = _call(make_token(private_key))
    assert user.id == PROFILE_ID
    assert user.email == "user@example.com"
    assert not hasattr(user, "access_token") or "access_token" not in user.model_dump()
    _assert_profile_lookup(client)
    assert client.upsert_calls == []


@pytest.mark.parametrize(
    ("claim_overrides", "expected_status"),
    [
        pytest.param(lambda now: {"email": _MISSING}, 401, id="missing-email"),
        pytest.param(
            lambda now: {"iss": "https://other-issuer.example.com"},
            401,
            id="wrong-issuer",
        ),
        pytest.param(lambda now: {"sub": "   "}, 401, id="blank-sub"),
        pytest.param(
            lambda now: {"iat": now - 120, "nbf": now - 120, "exp": now - 10},
            401,
            id="expired-outside-leeway",
        ),
        pytest.param(
            lambda now: {"iat": now - 120, "nbf": now - 120, "exp": now - 1},
            None,
            id="expired-within-leeway",
        ),
        pytest.param(lambda now: {"azp": _MISSING}, 401, id="azp-missing"),
        pytest.param(
            lambda now: {"azp": "https://evil.example"}, 401, id="azp-not-allowed"
        ),
        pytest.param(lambda now: {"azp": 123}, 401, id="azp-non-string"),
    ],
)
def test_claim_validation_enforces_contract(
    monkeypatch, patch_jwks, private_key, claim_overrides, expected_status
):
    _patch_profile(monkeypatch, FakeClient(first_select=[{"user_id": PROFILE_ID}]))
    token = make_token(private_key, **claim_overrides(int(time.time())))
    if expected_status is None:
        assert _call(token).id == PROFILE_ID
        return
    with pytest.raises(HTTPException) as exc:
        _call(token)
    assert exc.value.status_code == expected_status
    assert exc.value.detail["error"]["code"] == "INVALID_TOKEN"


def test_supabase_shaped_es256_token_returns_401(monkeypatch):
    es_key = ec.generate_private_key(ec.SECP256R1())

    class FakeSigningKey:
        key = es_key.public_key()

    monkeypatch.setattr(
        auth_mod._jwks_client,
        "get_signing_key_from_jwt",
        lambda _token: FakeSigningKey(),
    )
    token = make_token(
        es_key,
        algorithm="ES256",
        aud="authenticated",
        iss="https://example.supabase.co/auth/v1",
        role="authenticated",
        azp=_MISSING,
    )
    with pytest.raises(HTTPException) as exc:
        _call(token)
    assert exc.value.status_code == 401
    assert exc.value.detail["error"]["code"] == "INVALID_TOKEN"


def test_jwks_unreachable_returns_503_service_unavailable(monkeypatch, private_key):
    def boom(_token):
        raise PyJWKClientConnectionError("unable to fetch JWKS")

    monkeypatch.setattr(
        auth_mod._jwks_client,
        "get_signing_key_from_jwt",
        boom,
    )
    with pytest.raises(HTTPException) as exc:
        _call(make_token(private_key))
    assert exc.value.status_code == 503
    assert exc.value.detail["error"]["code"] == "SERVICE_UNAVAILABLE"


def test_unknown_profile_upserts_then_returns_uuid(monkeypatch, patch_jwks, private_key):
    client = FakeClient(
        first_select=[],
        later_select=[{"user_id": PROFILE_ID}],
        upsert_result=[{"user_id": PROFILE_ID, "clerk_user_id": CLERK_SUB}],
    )
    _patch_profile(monkeypatch, client)
    user = _call(make_token(private_key))
    assert user.id == PROFILE_ID
    _assert_profile_lookup(client)
    assert client.upsert_calls == [
        (
            "profiles",
            {"clerk_user_id": CLERK_SUB},
            {"on_conflict": "clerk_user_id", "ignore_duplicates": True},
        )
    ]


def test_profile_duplicate_winner_reselects_existing_row(
    monkeypatch, patch_jwks, private_key
):
    client = FakeClient(
        first_select=[],
        later_select=[{"user_id": PROFILE_ID}],
        upsert_result=[],
    )
    _patch_profile(monkeypatch, client)
    user = _call(make_token(private_key))
    assert user.id == PROFILE_ID
    _assert_profile_lookup(client)


def test_malformed_token_returns_401_not_500():
    # No JWKS patch: a malformed bearer must fail before any network/JWKS work.
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials="garbage")
    with pytest.raises(HTTPException) as exc:
        get_current_user(creds)
    assert exc.value.status_code == 401
    assert exc.value.detail["error"]["code"] == "INVALID_TOKEN"


def test_unknown_kid_returns_401_not_503(monkeypatch, private_key):
    def raise_lookup(_token):
        raise PyJWKClientError('Unable to find a signing key that matches: "kid"')

    monkeypatch.setattr(
        auth_mod._jwks_client, "get_signing_key_from_jwt", raise_lookup
    )
    with pytest.raises(HTTPException) as exc:
        _call(make_token(private_key))
    assert exc.value.status_code == 401
    assert exc.value.detail["error"]["code"] == "INVALID_TOKEN"

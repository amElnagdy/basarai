# Test Guard Report: Auth Tests

Reviewed `backend/tests/test_auth.py` and `backend/tests/test_admin_access.py` against the nine test-guard rules (pytest stack, project `AGENTS.md`). Applied all actionable fixes to `backend/tests/test_auth.py`; no production code changed.

## backend/tests/test_auth.py

**Rule 3 violation** in `backend/tests/test_auth.py::test_missing_email_returns_401` (and `test_wrong_issuer_returns_401`, `test_expired_token_returns_401`, `test_azp_missing_returns_401`, `test_azp_not_allowed_returns_401`)
- What: Five tests shared the same `patch_jwks`/`private_key` setup and identical 401/`INVALID_TOKEN` assertions, differing only in `make_token` claim overrides.
- Fix: Merged into one `@pytest.mark.parametrize` (`test_claim_validation_enforces_contract`) with boundary rows: `exp` inside vs outside the 5s leeway and `azp` allowed/disallowed/missing/non-string. Applied.

**Rule 2 violation** in `backend/tests/test_auth.py::FakeQuery` (pre-fix lines 72-80)
- What: `table()` ignored the table name and `.eq()` discarded its column/value arguments, so a wrong table, column, or `clerk_id` in `resolve_profile` would still pass every test; match-anything stubs on a DB boundary where the outgoing query is the behavior.
- Fix: `FakeQuery` now records `(table, column, value)` on `.eq()` and `(table, json, kwargs)` on `.upsert()`, and `_assert_profile_lookup` asserts `("profiles", "clerk_user_id", CLERK_SUB)` on every recorded `.eq()` call. Applied.

**Rule 1 violation** in `backend/tests/test_auth.py::test_profile_hit_returns_uuid`, `test_profile_miss_upserts_then_selects`, `test_profile_duplicate_winner_reselects_existing_row`
- What: `select_count` and `len(upsert_calls)` assertions checked internal query counts; the `FakeClient` first/later select data and `user.id == PROFILE_ID` already prove the reselect occurred, and the duplicate-winner test re-asserted `ignore_duplicates` already covered by the miss test.
- Fix: Dropped query-count assertions; kept the returned `user.id`, the real upsert payload `{"clerk_user_id": CLERK_SUB}` and its `on_conflict`/`ignore_duplicates` kwargs in `test_unknown_profile_upserts_then_returns_uuid` only. Applied.

**Rule 4 violation** in `backend/tests/test_auth.py::test_profile_hit_returns_uuid`
- What: Same `FakeClient(first_select=[{"user_id": PROFILE_ID}])` setup and `user.id` assertion as `test_valid_token_returns_internal_uuid`.
- Fix: Folded its boundary assertion into `test_valid_token_returns_internal_uuid` and deleted the duplicate. Applied.

**Rule 2 violation** in `backend/tests/test_auth.py::test_jwks_unreachable_returns_5xx_not_401`
- What: `>= 500`, `!= 401`, `!= "INVALID_TOKEN"` were loose inequalities that pass on any server error, failing to assert what the caller does with the `PyJWKClientConnectionError` boundary failure; the contract is specifically 503 `SERVICE_UNAVAILABLE`.
- Fix: Renamed to `test_jwks_unreachable_returns_503_service_unavailable` and asserted `status_code == 503` and `detail["error"]["code"] == "SERVICE_UNAVAILABLE"`. Applied.

**Rule 9 (worth noting)** in `backend/tests/test_auth.py::FakeClient`
- What: `resolve_profile`'s DB query/upsert logic is the subject of three tests but runs against a hand-rolled fake, so `on_conflict`/`ignore_duplicates` uniqueness behavior is never proven against real schema.
- Fix: With no local Supabase per `AGENTS.md` this remains a pragmatic constraint; if a migration-backed test DB becomes available, move these cases to it. Not fixed (infrastructure constraint).

## Sacred / kept unchanged

- Rule 6 (sacred): `test_supabase_shaped_es256_token_returns_401`, `test_unknown_kid_returns_401_not_503`, `test_malformed_token_returns_401_not_500` reproduce provider-token confusion and JWKS error-classification regressions (commit `a589eaf`).

## Verification

- `pytest -q`: 140 passed on `upstream/master` (20 across `test_auth.py` and `test_admin_access.py`).
- `ruff check tests/test_auth.py`: All checks passed.

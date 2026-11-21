import time

import pytest
from jose import jwt

from tests.conftest import EVIL_PRIV, bearer

PROTECTED = "/api/sessions"


def test_missing_token_is_401(client):
    r = client.get(PROTECTED)
    assert r.status_code == 401
    assert r.headers.get("www-authenticate") == "Bearer"


def test_valid_token_is_accepted(client):
    assert client.get(PROTECTED, headers=bearer()).status_code == 200


@pytest.mark.parametrize("headers", [
    {"Authorization": "Bearer garbage"},
    {"Authorization": "Basic dXNlcjpwYXNz"},
    bearer(exp_in=-60),                       # expired
    bearer(key=EVIL_PRIV),                    # forged signature
    bearer(kid="unknown-kid"),                # unknown signing key
    bearer(azp="https://evil.example"),       # wrong authorized party
], ids=["garbage", "basic-scheme", "expired", "forged", "unknown-kid", "wrong-azp"])
def test_bad_tokens_are_401(client, headers):
    assert client.get(PROTECTED, headers=headers).status_code == 401


def test_hs256_alg_confusion_rejected(client):
    tok = jwt.encode({"sub": "x", "exp": int(time.time()) + 300}, "secret",
                     algorithm="HS256", headers={"kid": "test-kid"})
    assert client.get(PROTECTED, headers={"Authorization": f"Bearer {tok}"}).status_code == 401


def test_dev_bypass_only_without_clerk(client, settings, monkeypatch):
    monkeypatch.setattr(settings, "debug", True)
    assert client.get(PROTECTED).status_code == 401          # Clerk configured -> strict
    monkeypatch.setattr(settings, "clerk_secret_key", "")
    assert client.get(PROTECTED).status_code == 200          # dev guest


def test_refuses_to_start_without_clerk_in_prod(settings, monkeypatch):
    from fastapi.testclient import TestClient
    import main
    monkeypatch.setattr(settings, "debug", False)
    monkeypatch.setattr(settings, "clerk_secret_key", "")
    with pytest.raises(RuntimeError, match="CLERK_SECRET_KEY"):
        with TestClient(main.app):
            pass

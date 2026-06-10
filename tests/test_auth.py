"""Credential-provider validation -- pure, no network."""
import pytest

from dreamehome import EnvAuth, StaticAuth, make_credentials, AuthError


def test_static_with_refresh_key():
    c = StaticAuth(region="us", secondary_key="tok").get()
    assert c.region == "us"
    assert c.secondary_key == "tok"
    assert not c.password


def test_make_credentials_requires_region():
    with pytest.raises(AuthError):
        make_credentials(region="", password="x")


def test_make_credentials_requires_a_secret():
    # region alone, with neither password nor secondary_key, is invalid
    with pytest.raises(AuthError):
        make_credentials(region="us")


def test_env_missing_region_fails_fast():
    with pytest.raises(AuthError):
        EnvAuth(environ={}).get()


def test_env_refresh_token_reuse():
    c = EnvAuth(environ={"DREAME_REGION": "eu", "DREAME_SECONDARY_KEY": "k"}).get()
    assert c.region == "eu"
    assert c.secondary_key == "k"
    assert not c.password


def test_env_password_login():
    c = EnvAuth(environ={
        "DREAME_REGION": "us", "DREAME_USER": "u", "DREAME_PASS": "p"}).get()
    assert c.username == "u"
    assert c.password == "p"
    assert not c.secondary_key

import pytest

from api.app.db import database_url


@pytest.fixture
def env(monkeypatch):
    for name in ("DATABASE_URL_FILE", "PGPASSWORD", "TWIGGY_MANAGED_DB"):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_compose_host_is_accepted(env):
    env.setenv("DATABASE_URL", "postgresql+psycopg://twiggy:x@db:5432/twiggy")
    assert database_url().host == "db"


def test_other_host_is_refused_without_the_flag(env):
    env.setenv("DATABASE_URL", "postgresql://u:p@dpg-abc.oregon-postgres.render.com/twiggy")
    with pytest.raises(RuntimeError):
        database_url()


def test_managed_database_needs_the_flag(env):
    env.setenv("DATABASE_URL", "postgresql://u:p@dpg-abc-a/twiggy")
    env.setenv("TWIGGY_MANAGED_DB", "1")
    url = database_url()
    assert (url.drivername, url.host) == ("postgresql+psycopg", "dpg-abc-a")


def test_flag_does_not_accept_other_drivers(env):
    env.setenv("DATABASE_URL", "mysql://u:p@dpg-abc-a/twiggy")
    env.setenv("TWIGGY_MANAGED_DB", "1")
    with pytest.raises(RuntimeError):
        database_url()

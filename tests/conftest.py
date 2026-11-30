import pytest
import respx

from fake_solidtime import FakeSolidtime


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("SOLIDTIME_BASE_URL", "http://solidtime.test")
    monkeypatch.setenv("SOLIDTIME_API_TOKEN", "test-token")
    # Empty, not unset: load_dotenv would otherwise fill it from a real .env.
    monkeypatch.setenv("SOLIDTIME_ORGANIZATION_ID", "")


@pytest.fixture
def solidtime():
    """A fresh in-memory Solidtime; every HTTP call of the server goes to it."""
    fake = FakeSolidtime()
    with respx.mock(assert_all_called=False) as router:
        fake.mount(router)
        yield fake

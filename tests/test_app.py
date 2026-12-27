"""Tests for the web interface: the real app on a real local server.

The engine holds the SYNTHETIC data of tests/conftest.py and the price source is a fake.
"""

import json
import socket
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlencode

import pytest
import uvicorn
from conftest import LISTING, FakeSearch

from src.api.app import create_app, marketcheck_config_path

KEY, HOST = "SYNTHETIC-key-123", "ads.example.test"
VALID = {"family": "FIESTA", "budget": 9000, "max_miles": 60000}


@pytest.fixture
def serve(engine):
    """Starts the app with a fake `search` and returns a function that gets (status, body) for a path."""
    running = []

    def start(search):
        server = uvicorn.Server(uvicorn.Config(create_app(engine, search), log_level="critical"))
        listener = socket.create_server(("127.0.0.1", 0))
        thread = threading.Thread(target=server.run, args=([listener],))
        thread.start()
        running.append((server, thread, listener))
        while not server.started:
            assert thread.is_alive(), "the app did not start"
            time.sleep(0.01)

        def get(path: str, params: dict | None = None) -> tuple[int, str]:
            address = f"http://127.0.0.1:{listener.getsockname()[1]}{path}?{urlencode(params or {})}"
            try:
                with urllib.request.urlopen(address, timeout=10) as response:
                    return response.status, response.read().decode()
            except urllib.error.HTTPError as error:
                return error.code, error.read().decode()

        return get

    yield start
    for server, thread, listener in running:
        server.should_exit = True
        thread.join()
        listener.close()


def test_marketcheck_config_path(monkeypatch):
    monkeypatch.delenv("MARKETCHECK_CONFIG", raising=False)
    assert marketcheck_config_path() == Path("config/marketcheck.toml")
    monkeypatch.setenv("MARKETCHECK_CONFIG", "config/other.toml")
    assert marketcheck_config_path() == Path("config/other.toml")


def test_families(serve):
    status, body = serve(FakeSearch([]))("/api/families")
    assert (status, json.loads(body)) == (200, ["FIESTA", "GOLF", "CORSA", "QASHQAI", "YARIS"])


def test_search(serve):
    search = FakeSearch([LISTING])
    status, body = serve(search)("/api/search", {**VALID, "miles_per_year": 7000})
    assert status == 200
    [car] = json.loads(body)["cars"]
    assert car["price"]["asking"] == 8995
    assert car["cost_per_year"]["miles_per_year"] == 7000
    assert (search.calls[0]["price_range"], search.calls[0]["miles_range"]) == ("0-9450", "0-60000")


@pytest.mark.parametrize(
    "params, status",
    [
        ({**VALID, "budget": 0}, 422),
        ({**VALID, "budget": "cheap"}, 422),
        ({**VALID, "budget": "nan"}, 422),
        ({**VALID, "budget": 10_000_001}, 422),
        ({**VALID, "max_miles": 0}, 422),
        ({**VALID, "miles_per_year": -1}, 422),
        ({"family": "FIESTA", "budget": 9000}, 422),
        ({**VALID, "family": "FOCUS"}, 400),
    ],
)
def test_bad_input(serve, params, status):
    search = FakeSearch([LISTING])
    answered, body = serve(search)("/api/search", params)
    assert answered == status
    assert "Traceback" not in body
    assert search.calls == []


def test_page_is_served(serve):
    get = serve(FakeSearch([]))
    assert get("/") == (200, "<p>synthetic page</p>")
    assert get("/api/families")[0] == 200


def test_error_inside_a_search_shows_nothing(serve):
    def broken(params):
        raise RuntimeError(f"https://{HOST}/search?api_key={KEY}")

    status, body = serve(broken)("/api/search", VALID)
    assert status == 500
    for text in (KEY, HOST, "Traceback", "RuntimeError"):
        assert text not in body

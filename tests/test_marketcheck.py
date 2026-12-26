"""Tests for the MarketCheck client.

All data here is SYNTHETIC: a fake server on 127.0.0.1, a made-up key and made-up listings.
"""

import json
import threading
import tomllib
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, quote_plus, urlsplit

import pytest

from src.ingest.marketcheck import MarketCheckError, calls_made, read_api_key, search

CONFIG = tomllib.loads(Path("config/marketcheck.toml").read_text())
KEY = "SYNTHETIC+key/123"  # + and / look different inside an address
PARAMS = {"make": "Ford", "model": "Fiesta", "rows": 0}
STATS_ANSWER = {"num_found": 12, "stats": {"price": {"count": 12, "median": 7995}}}

KEPT = {
    "price": 7995,
    "miles": 41000,
    "vehicle_registration_date": "2019-03-01",
    "build": {"make": "Ford", "model": "Fiesta", "engine_size": 1.0},
}
DROPPED = {
    "id": "synthetic-1",
    "heading": "2019 Ford Fiesta, ring Sam",
    "dealer": {"name": "Synthetic Motors", "phone": "01632 960000", "seller_email": "ads@example.com"},
    "vehicle_registration_mark": "ZZ19ZZZ",
    "car_location": {"seller_name": "Sam Synthetic", "city": "Faketown"},
    "vdp_url": "https://ads.example.com/1",
    "media": {"photo_links": ["https://photos.example.com/1.jpg"]},
    "extra": {"seller_comments": "Call Sam after six"},
}
DROPPED_TEXTS = [
    "ring Sam", "Synthetic Motors", "01632 960000", "ads@example.com", "ZZ19ZZZ", "Sam Synthetic",
    "Faketown", "ads.example.com", "photos.example.com", "Call Sam after six",
]


@pytest.fixture
def server():
    """A fake MarketCheck. `requests` holds (path, query) pairs; `status` and `body` are the reply.
    `missing_bytes` makes the reply promise more bytes than it sends."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            address = urlsplit(self.path)
            self.server.requests.append((address.path, dict(parse_qsl(address.query))))
            self.send_response(self.server.status)
            self.send_header("Content-Length", str(len(self.server.body.encode()) + self.server.missing_bytes))
            self.end_headers()
            self.wfile.write(self.server.body.encode())

        def log_message(self, *args):
            pass

    with HTTPServer(("127.0.0.1", 0), Handler) as fake:
        fake.requests, fake.status, fake.body = [], 200, json.dumps(STATS_ANSWER)
        fake.missing_bytes = 0
        thread = threading.Thread(target=fake.serve_forever, args=(0.01,))  # poll often, stop fast
        thread.start()
        yield fake
        fake.shutdown()
        thread.join()


@pytest.fixture
def config(server, tmp_path):
    return {
        **CONFIG,
        "base_url": f"http://127.0.0.1:{server.server_port}/v2",
        "pause_seconds": 0,
        "calls_file": str(tmp_path / "marketcheck" / "calls.txt"),
    }


def test_one_question_sends_one_request(server, config):
    assert search(PARAMS, config, KEY) == STATS_ANSWER

    expected_query = {"make": "Ford", "model": "Fiesta", "rows": "0", "api_key": KEY}
    assert server.requests == [("/v2/search/car/uk/active", expected_query)]


def test_same_question_twice_sends_two_requests(server, config):
    search(PARAMS, config, KEY)
    server.body = json.dumps({"num_found": 99})

    assert search(PARAMS, config, KEY) == {"num_found": 99}
    assert len(server.requests) == 2
    assert calls_made(config) == 2


def test_only_the_call_count_is_on_disk(server, config, tmp_path):
    server.body = json.dumps({"num_found": 1, "listings": [{**DROPPED, **KEPT}]})
    search(PARAMS, config, KEY)
    search(PARAMS, config, KEY)

    # One file that holds only the number, so no key, no question and no part of an answer.
    files = [path for path in tmp_path.rglob("*") if path.is_file()]
    assert files == [tmp_path / "marketcheck" / "calls.txt"]
    assert files[0].read_text() == "2"


def test_only_the_listed_fields_survive(server, config):
    second = {"price": 6500}
    listings = [{**DROPPED, **KEPT}, {**second, "stock_no": "STOCK-77"}]
    server.body = json.dumps({"num_found": 2, "listings": listings})

    answer = search(PARAMS, config, KEY)

    assert answer == {"num_found": 2, "listings": [KEPT, second]}
    for text in [*DROPPED_TEXTS, "STOCK-77"]:
        assert text in server.body
        assert text not in json.dumps(answer)


def test_config_keeps_no_personal_or_seller_field():
    personal = {
        "dealer", "car_location", "mc_dealership", "vehicle_registration_mark", "vdp_url", "media", "extra",
        "stock_no", "heading",
    }
    assert personal.isdisjoint(CONFIG["keep_listing_fields"])


def test_answer_that_is_not_an_object_is_refused(server, config):
    server.body = json.dumps([{**DROPPED, **KEPT}])

    with pytest.raises(MarketCheckError, match="not a JSON object"):
        search(PARAMS, config, KEY)


def test_null_listings_are_returned_unchanged(server, config):
    server.body = json.dumps({"num_found": 0, "listings": None})
    assert search(PARAMS, config, KEY) == {"num_found": 0, "listings": None}


def test_call_limit_stops_the_next_question(server, config):
    config["max_calls"] = 2
    search({"make": "Ford"}, config, KEY)
    search({"make": "Toyota"}, config, KEY)

    with pytest.raises(MarketCheckError, match="limit reached"):
        search({"make": "Nissan"}, config, KEY)
    assert len(server.requests) == 2
    assert calls_made(config) == 2


def test_counter_continues_from_the_file(config):
    counter = Path(config["calls_file"])
    counter.parent.mkdir()
    counter.write_text("41")
    search({"make": "Ford"}, config, KEY)
    assert counter.read_text() == "42"


def test_failed_request_counts(server, config):
    server.status, server.body = 401, json.dumps({"code": 401, "message": "Invalid API key"})

    with pytest.raises(MarketCheckError) as caught:
        search(PARAMS, config, KEY)

    assert str(caught.value) == "HTTP 401: Invalid API key"
    assert caught.value.__cause__ is None and caught.value.__suppress_context__
    assert calls_made(config) == 1


@pytest.mark.parametrize(
    ("status", "body", "expected"),
    [
        (429, '{"message": "Quota exhausted"}', "HTTP 429: Quota exhausted"),
        (502, "<html>" + "x" * 300, "HTTP 502: <html>" + "x" * 194),  # 6 + 194 = 200 characters
    ],
)
def test_other_error_statuses(server, config, status, body, expected):
    server.status, server.body = status, body
    with pytest.raises(MarketCheckError) as caught:
        search(PARAMS, config, KEY)
    assert str(caught.value) == expected


def test_error_body_that_breaks_off_still_gives_the_status(server, config):
    server.status, server.body, server.missing_bytes = 502, "Bad gate", 100

    with pytest.raises(MarketCheckError) as caught:
        search(PARAMS, config, KEY)
    assert str(caught.value) == "HTTP 502: "
    assert caught.value.__cause__ is None and caught.value.__suppress_context__


def test_error_that_repeats_the_address_is_cleaned(server, config):
    # The padding puts the 200 character cut inside the key, so cleaning must come before the cut.
    address = f"{config['base_url']}/search/car/uk/active?make=Ford&api_key={quote_plus(KEY)}"
    server.status, server.body = 502, KEY + "x" * (205 - len(KEY) - len(address)) + address

    with pytest.raises(MarketCheckError, match="HTTP 502") as caught:
        search({"make": "Ford"}, config, KEY)
    for secret in ("SYNTHETIC", config["base_url"]):
        assert secret not in str(caught.value)


@pytest.mark.parametrize("escaped_key", [r"SYNTHETIC+key\/123", r"SYNTHETIC\u002Bkey/123"])
def test_key_with_json_escapes_in_an_error_is_cleaned(server, config, escaped_key):
    # The key is only recognised after the JSON is decoded, so the error body must be parsed.
    server.status, server.body = 502, f'{{"message": "bad key {escaped_key}"}}'
    assert json.loads(server.body)["message"] == f"bad key {KEY}"

    with pytest.raises(MarketCheckError) as caught:
        search(PARAMS, config, KEY)
    assert str(caught.value) == "HTTP 502: bad key [removed]"


def test_connection_failure_does_not_show_the_key(server, config):
    server.server_close()  # nothing listens on this port any more

    with pytest.raises(MarketCheckError, match="refused") as caught:
        search(PARAMS, config, KEY)
    # `from None`: the original exception, which can hold the address, is not chained.
    assert caught.value.__cause__ is None and caught.value.__suppress_context__
    for secret in (KEY, quote_plus(KEY), config["base_url"]):
        assert secret not in str(caught.value)
    assert calls_made(config) == 1


def test_bad_base_url_does_not_show_the_key(config):
    config["base_url"] = "api.example.test/v2"  # no https://, so urllib puts the address in its error

    with pytest.raises(MarketCheckError, match="unknown url type") as caught:
        search(PARAMS, config, KEY)
    assert "SYNTHETIC" not in str(caught.value)


def test_environment_wins_over_the_file(tmp_path, monkeypatch):
    env_file = tmp_path / "env"
    env_file.write_text("SYNTHETIC_NAME=from-file\n")
    monkeypatch.setenv("SYNTHETIC_NAME", "from-environment")
    assert read_api_key("SYNTHETIC_NAME", env_file) == "from-environment"


@pytest.mark.parametrize("value", ["from-file", '"from-file"', "'from-file'", '  "from-file"  '])
def test_key_is_read_from_the_file(tmp_path, monkeypatch, value):
    monkeypatch.delenv("SYNTHETIC_NAME", raising=False)
    env_file = tmp_path / "env"
    comments = "# SYNTHETIC_NAME=comment\n#SYNTHETIC_NAME=comment\n"
    env_file.write_text(f"{comments}\nOTHER=x\nSYNTHETIC_NAME = {value}\n")
    assert read_api_key("SYNTHETIC_NAME", env_file) == "from-file"


@pytest.mark.parametrize("file_exists", [True, False])
def test_missing_key_names_the_variable(tmp_path, monkeypatch, file_exists):
    monkeypatch.delenv("SYNTHETIC_NAME", raising=False)
    env_file = tmp_path / "env"
    if file_exists:
        env_file.write_text("OTHER=other-value\n")
    with pytest.raises(MarketCheckError, match=r"SYNTHETIC_NAME.*\.env") as caught:
        read_api_key("SYNTHETIC_NAME", env_file)
    assert "other-value" not in str(caught.value)

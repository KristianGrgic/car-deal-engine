"""Ask the MarketCheck UK car search a question, within a fixed call budget.

Only a fixed list of listing fields is kept, so no personal or seller data survives.
Answers are never saved to disk (docs/decisions.md 12). Only the number of calls is.
Facts about the API: docs/data-notes.md section 10. Decisions: docs/decisions.md 12, 13 and 16.
Starting values: config/marketcheck.toml.

Usage: search({"make": "Ford", "rows": 0}, config, read_api_key(config["api_key_name"]))
"""

import json
import os
import time
import urllib.error
import urllib.request
from http.client import HTTPException
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus, urlencode

SEARCH_PATH = "/search/car/uk/active"


class MarketCheckError(RuntimeError):
    """A question that MarketCheck did not answer. The text never holds the API key."""


def read_api_key(name: str, env_file: Path = Path(".env")) -> str:
    """The key from the environment variable `name`, or else from `env_file`."""
    if value := os.environ.get(name):
        return value
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            key, _, value = line.partition("=")
            value = value.strip().strip("'\"")
            if key.strip() == name and value:
                return value
    raise MarketCheckError(f"{name} is not set. Put it in .env as {name}=<key>")


def calls_made(config: dict[str, Any]) -> int:
    """Calls sent so far, over all runs."""
    counter = Path(config["calls_file"])
    return int(counter.read_text()) if counter.exists() else 0


def search(params: dict[str, Any], config: dict[str, Any], api_key: str) -> dict[str, Any]:
    """The answer to one search. Every call counts against `max_calls`."""
    calls = calls_made(config)
    if calls >= config["max_calls"]:
        raise MarketCheckError(f"Call limit reached: {calls} of {config['max_calls']} calls made")
    # Counted before sending: we do not know whether MarketCheck bills failed calls.
    counter = Path(config["calls_file"])
    counter.parent.mkdir(parents=True, exist_ok=True)
    counter.write_text(str(calls + 1))
    time.sleep(config["pause_seconds"])

    answer = _fetch(params, config, api_key)
    _trim_listings(answer, config["keep_listing_fields"])
    return answer


def _fetch(params: dict[str, Any], config: dict[str, Any], api_key: str) -> dict[str, Any]:
    """Send one request. Error texts are cleaned, because the address contains the key."""
    address = f"{config['base_url']}{SEARCH_PATH}?{urlencode({**params, 'api_key': api_key})}"

    def clean(text: str) -> str:
        for secret in (address, quote_plus(api_key), api_key):
            text = text.replace(secret, "[removed]")
        return text

    try:
        with urllib.request.urlopen(address, timeout=config["timeout_seconds"]) as response:
            answer = json.load(response)
    except urllib.error.HTTPError as error:
        try:
            body = error.read().decode(errors="replace")
        except (OSError, HTTPException):  # the body broke off or timed out
            body = ""
        try:
            # Parsed before cleaning: JSON escapes such as \/ would hide the key from clean().
            message = clean(str(json.loads(body)["message"]))
        except (ValueError, KeyError, TypeError):
            message = clean(body)[:200]
        raise MarketCheckError(f"HTTP {error.code}: {message}") from None
    # ValueError: an answer that is not JSON, or a bad base_url, whose error text holds the address.
    except (OSError, HTTPException, ValueError) as error:
        raise MarketCheckError(f"Request failed: {clean(str(error))}") from None
    if not isinstance(answer, dict):  # it could not be trimmed, so it must not be returned
        raise MarketCheckError("The answer is not a JSON object")
    return answer


def _trim_listings(answer: dict[str, Any], keep: list[str]) -> None:
    """Cut every listing down to the fields in `keep`."""
    if answer.get("listings") is not None:
        answer["listings"] = [{name: ad[name] for name in keep if name in ad} for ad in answer["listings"]]

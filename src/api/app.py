"""The web interface in front of the search. Local use only (docs/decisions.md, decision 28).

Run from the repo root: .venv/bin/uvicorn src.api.app:app --port 8000
On the sandbox (sample data): MARKETCHECK_CONFIG=config/marketcheck_sandbox.toml .venv/bin/uvicorn src.api.app:app --port 8000
"""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import date
from functools import partial
from pathlib import Path
from typing import Annotated, Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles

from src.api.engine import Engine, load_engine, search_cars
from src.ingest import marketcheck
from src.layers.layer2_fair_price import Search


def marketcheck_config_path() -> Path:
    return Path(os.environ.get("MARKETCHECK_CONFIG", "config/marketcheck.toml"))


def create_app(engine: Engine | None = None, search: Search | None = None) -> FastAPI:
    """The app. Without `engine` and `search`, the real ones are loaded when the server starts, not here."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        nonlocal engine, search
        if engine is None:
            engine = load_engine(marketcheck_config_path())
        if search is None:
            api_key = marketcheck.read_api_key(engine.marketcheck["api_key_name"])
            search = partial(marketcheck.search, config=engine.marketcheck, api_key=api_key)
        app.mount("/", StaticFiles(directory=engine.config["paths"]["web"], html=True))
        yield

    app = FastAPI(lifespan=lifespan)

    @app.get("/api/families")
    def families() -> list[str]:
        return [entry["family"] for entry in engine.names["families"]]

    @app.get("/api/search")
    def search_route(
        family: str,
        budget: Annotated[float, Query(gt=0, le=10_000_000)],
        max_miles: Annotated[int, Query(gt=0, le=1_000_000)],
        miles_per_year: Annotated[int | None, Query(ge=0, le=200_000)] = None,
    ) -> dict[str, Any]:
        if family not in families():
            raise HTTPException(400, f"Unknown family: {family}")
        return search_cars(engine, search, date.today(), family, budget, max_miles, miles_per_year)

    return app


app = create_app()

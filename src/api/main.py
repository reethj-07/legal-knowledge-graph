"""
FastAPI application for the Legal Knowledge Graph.
"""

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from neo4j import Driver

from src.graph.schema import get_driver
from src.api.routes import router


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.driver = get_driver()
    yield
    app.state.driver.close()


app = FastAPI(
    title="Legal Knowledge Graph API",
    description=(
        "Query the Companies Act 2013, its 2026 Amendments, and "
        "Companies Rules 2014 through a Neo4j knowledge graph."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(router, prefix="/api")


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    """OpenAPI lives at /docs — root redirects so the server URL is not a 404."""
    return RedirectResponse(url="/docs")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}

"""Hisn application package."""

from fastapi import FastAPI

__all__ = ["app", "create_app"]


def create_app() -> FastAPI:
    """Create the FastAPI application shared across the project."""
    return FastAPI(title="Hisn")


app = create_app()


from __future__ import annotations

import uvicorn


def main() -> None:
    """Convenience entrypoint to start the FastAPI server."""

    uvicorn.run("letterboxd_recs.api:app", host="0.0.0.0", port=8000, reload=False)


__all__ = ["main"]

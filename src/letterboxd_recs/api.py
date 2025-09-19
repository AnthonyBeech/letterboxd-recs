from __future__ import annotations

from fastapi import FastAPI, HTTPException, Query

from .models import Review
from .scraper import LetterboxdError, UserNotFoundError, fetch_user_reviews

app = FastAPI(title="Letterboxd Reviews API", version="0.1.0")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/users/{username}/reviews", response_model=list[Review])
async def get_user_reviews(
    username: str,
    max_pages: int | None = Query(
        None,
        ge=1,
        le=100,
        description="Limit the number of pages scraped",
    ),
) -> list[Review]:
    try:
        return await fetch_user_reviews(username=username, max_pages=max_pages)
    except UserNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except LetterboxdError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # pragma: no cover - defensive catch for unexpected errors
        raise HTTPException(status_code=502, detail="Failed to fetch reviews") from exc


__all__ = ["app"]

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

import httpx

from .models import MovieMetadata, Review
from .parquet import save_movies_to_parquet

TMDB_API_BASE_URL = "https://api.themoviedb.org/3"
TMDB_WEB_BASE_URL = "https://www.themoviedb.org/movie/"
DEFAULT_TMDB_LANGUAGE = "en-US"
TMDB_TIMEOUT = httpx.Timeout(60.0, connect=15.0)


class TMDBError(RuntimeError):
    """Raised when TMDB requests fail."""


@dataclass(frozen=True)
class FilmStub:
    slug: str
    letterboxd_url: str
    title: str
    year: int | None


def extract_unique_films(reviews: list[Review]) -> list[FilmStub]:
    """Derive unique film references from the supplied reviews."""

    films: dict[str, FilmStub] = {}
    for review in reviews:
        slug = _extract_slug_from_url(review.film_url)
        if not slug or slug in films:
            continue
        films[slug] = FilmStub(
            slug=slug,
            letterboxd_url=str(review.film_url),
            title=review.film_title,
            year=review.film_year,
        )
    return list(films.values())


async def fetch_movies_metadata_from_reviews(
    reviews: list[Review],
    *,
    tmdb_api_key: str,
    output_path: str | Path,
    language: str = DEFAULT_TMDB_LANGUAGE,
    client: httpx.AsyncClient | None = None,
) -> Path:
    """Fetch TMDB metadata for reviewed films and persist to parquet."""

    if not tmdb_api_key:
        raise ValueError("`tmdb_api_key` must be provided to fetch movie metadata.")

    stubs = extract_unique_films(reviews)

    close_client = False
    if client is None:
        client = httpx.AsyncClient(timeout=TMDB_TIMEOUT)
        close_client = True

    movies: list[MovieMetadata] = []
    try:
        for stub in stubs:
            metadata = await _fetch_movie_metadata_for_stub(
                stub,
                tmdb_api_key=tmdb_api_key,
                language=language,
                client=client,
            )
            movies.append(metadata)
    finally:
        if close_client:
            await client.aclose()

    return save_movies_to_parquet(movies, output_path)


async def _fetch_movie_metadata_for_stub(
    stub: FilmStub,
    *,
    tmdb_api_key: str,
    language: str,
    client: httpx.AsyncClient,
) -> MovieMetadata:
    search_result = await _search_tmdb(
        title=stub.title,
        year=stub.year,
        tmdb_api_key=tmdb_api_key,
        language=language,
        client=client,
    )

    if search_result is None:
        return MovieMetadata(
            film_slug=stub.slug,
            letterboxd_url=stub.letterboxd_url,
            title=stub.title,
            year=stub.year,
        )

    movie_id = search_result["id"]
    details = await _fetch_tmdb_details(
        movie_id=movie_id,
        tmdb_api_key=tmdb_api_key,
        language=language,
        client=client,
    )

    release_date = _parse_date(details.get("release_date")) if details else None
    genres = [genre.get("name") for genre in details.get("genres", [])] if details else None

    return MovieMetadata(
        film_slug=stub.slug,
        letterboxd_url=stub.letterboxd_url,
        title=details.get("title", stub.title) if details else stub.title,
        year=stub.year or _extract_year_from_date(details.get("release_date")),
        tmdb_id=movie_id,
        tmdb_url=f"{TMDB_WEB_BASE_URL}{movie_id}",
        release_date=release_date,
        overview=details.get("overview") if details else None,
        poster_path=details.get("poster_path") if details else None,
        backdrop_path=details.get("backdrop_path") if details else None,
        runtime=details.get("runtime") if details else None,
        genres=genres if genres else None,
        vote_average=details.get("vote_average") if details else None,
        vote_count=details.get("vote_count") if details else None,
    )


async def _search_tmdb(
    *,
    title: str,
    year: int | None,
    tmdb_api_key: str,
    language: str,
    client: httpx.AsyncClient,
) -> dict | None:
    params = {
        "api_key": tmdb_api_key,
        "query": title,
        "include_adult": "false",
        "language": language,
    }
    if year:
        params["year"] = year

    response = await client.get(f"{TMDB_API_BASE_URL}/search/movie", params=params)
    try:
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise TMDBError("TMDB search request failed") from exc

    payload = response.json()
    results = payload.get("results", [])
    if not results:
        return None

    if year:
        for candidate in results:
            release_date = candidate.get("release_date")
            if release_date and release_date.startswith(str(year)):
                return candidate

    return results[0]


async def _fetch_tmdb_details(
    *,
    movie_id: int,
    tmdb_api_key: str,
    language: str,
    client: httpx.AsyncClient,
) -> dict:
    params = {
        "api_key": tmdb_api_key,
        "language": language,
    }
    response = await client.get(f"{TMDB_API_BASE_URL}/movie/{movie_id}", params=params)
    try:
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise TMDBError("TMDB movie details request failed") from exc
    return response.json()


def _extract_slug_from_url(url: str) -> str | None:
    path = urlparse(str(url)).path
    parts = [segment for segment in path.split("/") if segment]
    if len(parts) >= 2 and parts[0] == "film":
        return parts[1]
    if parts:
        return parts[-1]
    return None


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        year, month, day = map(int, value.split("-"))
        return date(year, month, day)
    except ValueError:
        return None


def _extract_year_from_date(value: str | None) -> int | None:
    if not value:
        return None
    try:
        return int(value.split("-", 1)[0])
    except (ValueError, IndexError):
        return None


__all__ = [
    "TMDBError",
    "FilmStub",
    "extract_unique_films",
    "fetch_movies_metadata_from_reviews",
]

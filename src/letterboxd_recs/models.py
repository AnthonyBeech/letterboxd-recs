from __future__ import annotations

from datetime import date

from pydantic import BaseModel, HttpUrl


class Member(BaseModel):
    """Summary information about a Letterboxd member."""

    username: str
    display_name: str
    profile_url: HttpUrl
    reviews_url: HttpUrl
    avatar_url: HttpUrl | None = None
    review_count: int | None = None
    watched_count: int | None = None
    lists_count: int | None = None
    likes_count: int | None = None



class Review(BaseModel):
    """Normalized representation of a Letterboxd review entry."""

    review_id: str
    username: str
    film_title: str
    film_year: int | None = None
    film_url: HttpUrl
    review_url: HttpUrl
    rating: float | None = None
    liked: bool = False
    rewatch: bool = False
    watched_date: date | None = None
    language: str | None = None
    content: str | None = None
    like_count: int | None = None


class MovieMetadata(BaseModel):
    """Metadata for a film sourced from TMDB."""

    film_slug: str
    letterboxd_url: HttpUrl
    title: str
    year: int | None = None
    tmdb_id: int | None = None
    tmdb_url: HttpUrl | None = None
    release_date: date | None = None
    overview: str | None = None
    poster_path: str | None = None
    backdrop_path: str | None = None
    runtime: int | None = None
    genres: list[str] | None = None
    vote_average: float | None = None
    vote_count: int | None = None


__all__ = ["Member", "Review", "MovieMetadata"]

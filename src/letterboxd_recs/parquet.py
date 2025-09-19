from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from .models import Member, MovieMetadata, Review

MEMBER_TABLE_SCHEMA = pa.schema(
    [
        ("username", pa.string()),
        ("display_name", pa.string()),
        ("profile_url", pa.string()),
        ("reviews_url", pa.string()),
        ("avatar_url", pa.string()),
        ("review_count", pa.int64()),
        ("watched_count", pa.int64()),
        ("lists_count", pa.int64()),
        ("likes_count", pa.int64()),
    ]
)

REVIEW_TABLE_SCHEMA = pa.schema(
    [
        ("review_id", pa.string()),
        ("username", pa.string()),
        ("film_title", pa.string()),
        ("film_year", pa.int64()),
        ("film_url", pa.string()),
        ("review_url", pa.string()),
        ("rating", pa.float64()),
        ("liked", pa.bool_()),
        ("rewatch", pa.bool_()),
        ("watched_date", pa.string()),
        ("language", pa.string()),
        ("content", pa.string()),
        ("like_count", pa.int64()),
    ]
)

MOVIE_TABLE_SCHEMA = pa.schema(
    [
        ("film_slug", pa.string()),
        ("letterboxd_url", pa.string()),
        ("title", pa.string()),
        ("year", pa.int64()),
        ("tmdb_id", pa.int64()),
        ("tmdb_url", pa.string()),
        ("release_date", pa.string()),
        ("overview", pa.string()),
        ("poster_path", pa.string()),
        ("backdrop_path", pa.string()),
        ("runtime", pa.int64()),
        ("genres", pa.list_(pa.string())),
        ("vote_average", pa.float64()),
        ("vote_count", pa.int64()),
    ]
)


def _write_models_to_parquet(
    records: list[dict[str, object]], schema: pa.schema, destination: Path
) -> Path:
    table = pa.Table.from_pylist(records, schema=schema)
    destination.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(table, destination)
    return destination


def save_members_to_parquet(members: Iterable[Member], path: str | Path) -> Path:
    destination = Path(path)
    records = [member.model_dump(mode="json") for member in members]
    return _write_models_to_parquet(records, MEMBER_TABLE_SCHEMA, destination)


def load_members_from_parquet(path: str | Path) -> list[Member]:
    source = Path(path)
    table = pq.read_table(source, schema=MEMBER_TABLE_SCHEMA)
    return [Member(**row) for row in table.to_pylist()]


def save_reviews_to_parquet(reviews: Iterable[Review], path: str | Path) -> Path:
    destination = Path(path)
    records = [review.model_dump(mode="json") for review in reviews]
    return _write_models_to_parquet(records, REVIEW_TABLE_SCHEMA, destination)


def load_reviews_from_parquet(path: str | Path) -> list[Review]:
    source = Path(path)
    table = pq.read_table(source, schema=REVIEW_TABLE_SCHEMA)
    return [Review(**row) for row in table.to_pylist()]


def save_movies_to_parquet(movies: Iterable[MovieMetadata], path: str | Path) -> Path:
    destination = Path(path)
    records = [movie.model_dump(mode="json") for movie in movies]
    return _write_models_to_parquet(records, MOVIE_TABLE_SCHEMA, destination)


def load_movies_from_parquet(path: str | Path) -> list[MovieMetadata]:
    source = Path(path)
    table = pq.read_table(source, schema=MOVIE_TABLE_SCHEMA)
    return [MovieMetadata(**row) for row in table.to_pylist()]


__all__ = [
    "MEMBER_TABLE_SCHEMA",
    "REVIEW_TABLE_SCHEMA",
    "MOVIE_TABLE_SCHEMA",
    "save_members_to_parquet",
    "load_members_from_parquet",
    "save_reviews_to_parquet",
    "load_reviews_from_parquet",
    "save_movies_to_parquet",
    "load_movies_from_parquet",
]

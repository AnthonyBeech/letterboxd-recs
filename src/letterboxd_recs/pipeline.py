from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path

import httpx
from tqdm.auto import tqdm

from .movies import DEFAULT_TMDB_LANGUAGE, fetch_movies_metadata_from_reviews
from .parquet import load_members_from_parquet, save_reviews_to_parquet
from .scraper import DEFAULT_HEADERS, fetch_user_reviews
from .users import DEFAULT_TIMEOUT, fetch_members, save_members_to_parquet, select_top_members


async def build_top_user_review_datasets(
    *,
    category: str = "popular",
    member_pages: int | None = None,
    top_n: int = 10,
    review_pages: int | None = None,
    output_dir: str | Path = "data",
    tmdb_api_key: str | None = None,
    tmdb_language: str = DEFAULT_TMDB_LANGUAGE,
    progress: Callable[[str], None] | None = None,
    force_refresh_members: bool = False,
    use_tqdm: bool | None = None,
) -> dict[str, Path]:
    """Collect users, reviews, and optional TMDB metadata into Parquet datasets."""

    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    def log(message: str) -> None:
        if progress is not None:
            progress(message)

    client = httpx.AsyncClient(
        headers=DEFAULT_HEADERS,
        follow_redirects=True,
        timeout=DEFAULT_TIMEOUT,
    )

    users_parquet = output_path / f"users_{category}.parquet"

    try:
        if not force_refresh_members and users_parquet.exists():
            members = load_members_from_parquet(users_parquet)
            log(
                f"Loaded {len(members)} members from cached parquet at {users_parquet}"
            )
        else:
            log("Fetching member directory...")
            members = await fetch_members(
                category=category, max_pages=member_pages, client=client
            )
            log(f"Fetched {len(members)} members; writing users parquet...")
            save_members_to_parquet(members, users_parquet)
            log(f"Members parquet written to {users_parquet}")

        top_members = select_top_members(members, top_n)
        log(f"Selected top {len(top_members)} members; scraping reviews...")
        all_reviews = []
        total_members = len(top_members)
        if use_tqdm is None:
            use_tqdm = progress is None
        iterator = enumerate(top_members, start=1)
        bar: tqdm | None = None
        if use_tqdm and total_members:
            bar = tqdm(total=total_members, desc="Scraping reviews", unit="user")

        for index, member in iterator:
            reviews = await fetch_user_reviews(
                username=member.username,
                max_pages=review_pages,
                client=client,
            )
            all_reviews.extend(reviews)
            if bar is not None:
                bar.update(1)
                bar.set_postfix(user=member.username, reviews=len(reviews))
            else:
                log(
                    f"[{index}/{total_members}] {member.username}: collected {len(reviews)} reviews"
                )

        if bar is not None:
            bar.close()

        log(f"Writing {len(all_reviews)} reviews to parquet...")
        reviews_parquet = output_path / f"reviews_{category}_top{top_n}.parquet"
        save_reviews_to_parquet(all_reviews, reviews_parquet)
        log(f"Reviews parquet written to {reviews_parquet}")

        results: dict[str, Path] = {
            "users": users_parquet,
            "reviews": reviews_parquet,
        }

        if tmdb_api_key:
            log("Fetching TMDB metadata for unique films...")
            movies_parquet = output_path / f"movies_{category}_top{top_n}.parquet"
            await fetch_movies_metadata_from_reviews(
                all_reviews,
                tmdb_api_key=tmdb_api_key,
                output_path=movies_parquet,
                language=tmdb_language,
            )
            results["movies"] = movies_parquet
            log("Movie metadata written to parquet.")

        log("Pipeline complete.")
        return results
    finally:
        await client.aclose()


def run_top_user_review_datasets(**kwargs) -> dict[str, Path]:
    """Synchronous wrapper for ``build_top_user_review_datasets``."""

    return asyncio.run(build_top_user_review_datasets(**kwargs))


__all__ = [
    "build_top_user_review_datasets",
    "run_top_user_review_datasets",
]

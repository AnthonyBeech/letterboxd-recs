# Letterboxd Recs

Lightweight FastAPI service that scrapes public reviews from Letterboxd profiles. The project uses the `uv` toolchain for dependency management and ships with Ruff linting plus handy `make` commands.

## Getting started
- `make install` — create the managed `.venv` and install dependencies
- `make lint` — run Ruff checks
- `make format` — apply Ruff formatting
- `make run` — start the development server on port 8000

Alternatively, `uv run uvicorn letterboxd_recs.api:app --reload` launches the API with auto-reload.

## API overview
- `GET /health` — basic readiness probe
- `GET /users/{username}/reviews?max_pages=N` — scrape up to `N` pages of review entries (or all pages when omitted) and return normalized review data including rating, like count, watched date, and full text when available.

Please be mindful of Letterboxd's terms of use when scraping and consider adding caching/rate limiting before production use.

## Building a member cache
Use the `letterboxd_recs.users` helpers to snapshot the member directory and persist it as Parquet so you can throttle subsequent review scrapes.

```bash
uv run python - <<'PY'
from pathlib import Path
import asyncio

from letterboxd_recs.users import fetch_members, save_members_to_parquet, select_top_members


async def main() -> None:
    members = await fetch_members(category="popular", max_pages=None)
    destination = save_members_to_parquet(members, Path("data/members_popular.parquet"))
    top_preview = select_top_members(members, 5)
    print(f"Saved {len(members)} members to {destination}")
    print("Top reviewers:")
    for member in top_preview:
        print(f"  {member.username} ({member.review_count} reviews)")


asyncio.run(main())
PY
```

Later, pull the top `N` members straight from the Parquet snapshot and reuse the existing review scraper:

```python
import asyncio

from letterboxd_recs.users import fetch_top_member_reviews_from_parquet


async def main() -> None:
    reviews_by_user = await fetch_top_member_reviews_from_parquet(
        "data/members_popular.parquet",
        top_n=10,
        max_pages_per_user=3,
    )
    for username, reviews in reviews_by_user.items():
        print(username, len(reviews))


asyncio.run(main())
```

## End-to-end dataset pipeline
The `letterboxd_recs.pipeline.build_top_user_review_datasets` helper orchestrates the full flow of
1. pulling a member directory segment,
2. selecting the top reviewers,
3. scraping their reviews, and
4. writing everything to Parquet (optionally enriched with TMDB metadata when `tmdb_api_key` is supplied).

```python
import asyncio
import os

from letterboxd_recs.pipeline import build_top_user_review_datasets


async def main() -> None:
    paths = await build_top_user_review_datasets(
        category="popular",
        member_pages=5,
        top_n=10,
        review_pages=3,
        output_dir="data",
        tmdb_api_key=os.getenv("TMDB_API_KEY"),
    )
    print(paths)


asyncio.run(main())
```

When an API key is provided the pipeline also emits `movies_{category}_top{n}.parquet` using TMDB search + detail endpoints.

### Make target with progress output
To run the pipeline with progress logs and defaults for the top 10 users, rely on the provided Make target (loads variables from `.env` when present):

```
make top-users TOP_N=10 CATEGORY=popular OUTPUT_DIR=data
```

Under the hood this invokes the Click CLI:

```
uv run letterboxd-recs-cli collect-top-users --category popular --top-n 10 --output-dir data
```

Pass extra flags through `TOP_USERS_EXTRA`, e.g. `TOP_USERS_EXTRA="--member-pages 5 --review-pages 2"`.

The CLI caches member directories in `users_{category}.parquet`; reruns reuse the snapshot unless you pass `--refresh-members`. Enable or disable tqdm progress bars with `--tqdm` / `--no-tqdm`.

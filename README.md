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

from __future__ import annotations

import re
from collections.abc import Iterable
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup
from bs4.element import Tag

from .models import Member, Review
from .parquet import load_members_from_parquet, save_members_to_parquet
from .scraper import BASE_URL, DEFAULT_HEADERS, LetterboxdError, fetch_user_reviews

MEMBER_CATEGORY_PATTERN = re.compile(r"^[a-z0-9\-]+$", re.IGNORECASE)
STAT_NUMBER_PATTERN = re.compile(r"[\d,]+")


class MemberScrapeError(LetterboxdError):
    """Raised when member scraping or persistence operations fail."""


async def fetch_members(
    category: str = "popular",
    *,
    max_pages: int | None = None,
    client: httpx.AsyncClient | None = None,
) -> list[Member]:
    """Fetch directory listings for Letterboxd members.

    Parameters
    ----------
    category:
        Directory segment, e.g. ``"popular"`` or ``"crew"``.
    max_pages:
        Optional page limit for the scrape; ``None`` means follow pagination until
        exhaustion.
    client:
        Optional shared ``httpx.AsyncClient`` instance.
    """

    if max_pages is not None and max_pages < 1:
        raise ValueError("`max_pages` must be positive when provided.")

    if not MEMBER_CATEGORY_PATTERN.match(category):
        raise ValueError("`category` should be an alphanumeric Letterboxd directory segment.")

    close_client = False
    if client is None:
        client = httpx.AsyncClient(
            headers=DEFAULT_HEADERS,
            follow_redirects=True,
            timeout=httpx.Timeout(20.0, connect=10.0),
        )
        close_client = True

    members: dict[str, Member] = {}
    next_path = f"/members/{category}/"
    visited_paths: set[str] = set()
    page_number = 1

    try:
        while next_path and (max_pages is None or page_number <= max_pages):
            if next_path in visited_paths:
                break
            visited_paths.add(next_path)

            response = await client.get(urljoin(BASE_URL, next_path))
            response.raise_for_status()

            soup = BeautifulSoup(response.text, "html.parser")
            page_members = _parse_members_from_page(soup)
            for member in page_members:
                members.setdefault(member.username, member)

            next_link = soup.select_one(".pagination a.next")
            next_path = next_link["href"] if next_link and next_link.has_attr("href") else None
            page_number += 1

        return list(members.values())
    except httpx.HTTPError as exc:  # pragma: no cover - network failure
        raise MemberScrapeError("Failed to fetch member directory") from exc
    finally:
        if close_client:
            await client.aclose()


def _parse_members_from_page(soup: BeautifulSoup) -> list[Member]:
    rows = soup.select("table.member-table tbody tr")
    members: list[Member] = []
    for row in rows:
        member = _parse_member_row(row)
        if member is not None:
            members.append(member)
    return members


def _parse_member_row(row: Tag) -> Member | None:
    name_cell = row.select_one("td.col-member .person-summary")
    if name_cell is None:
        return None

    profile_link = name_cell.select_one("a.avatar") or name_cell.select_one("a.name")
    if profile_link is None or not profile_link.has_attr("href"):
        return None
    profile_path = profile_link["href"]
    username = profile_path.strip("/")

    name_anchor = name_cell.select_one("a.name")
    display_name = name_anchor.get_text(strip=True) if name_anchor else username

    reviews_link = name_cell.select_one("small.metadata a")
    review_count = _parse_number_from_text(reviews_link.get_text()) if reviews_link else None
    reviews_url = urljoin(BASE_URL, reviews_link["href"]) if reviews_link else urljoin(
        BASE_URL, f"/{username}/films/reviews/"
    )

    avatar_img = name_cell.select_one("a.avatar img")
    if avatar_img is not None and avatar_img.has_attr("src"):
        avatar_url = urljoin(BASE_URL, avatar_img["src"])
    else:
        avatar_url = None

    watched_count = _parse_stat_cell(row, "td.col-watched")
    lists_count = _parse_stat_cell(row, "td.col-lists")
    likes_count = _parse_stat_cell(row, "td.col-likes")

    return Member(
        username=username,
        display_name=display_name,
        profile_url=urljoin(BASE_URL, profile_path),
        reviews_url=reviews_url,
        avatar_url=avatar_url,
        review_count=review_count,
        watched_count=watched_count,
        lists_count=lists_count,
        likes_count=likes_count,
    )


def _parse_stat_cell(row: Tag, selector: str) -> int | None:
    cell = row.select_one(selector)
    if cell is None:
        return None
    anchor = cell.select_one("a")
    text = anchor.get_text() if anchor else cell.get_text()
    return _parse_number_from_text(text)


def _parse_number_from_text(text: str | None) -> int | None:
    if not text:
        return None
    match = STAT_NUMBER_PATTERN.search(text)
    if not match:
        return None
    number = match.group(0).replace(",", "")
    try:
        return int(number)
    except ValueError:
        return None


def save_members_to_parquet(members: Iterable[Member], path: str | Path) -> Path:
    """Persist member summaries to a Parquet file."""

    destination = Path(path)
    records = [member.model_dump(mode="json") for member in members]
    table = pa.Table.from_pylist(records, schema=MEMBER_TABLE_SCHEMA)
    destination.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(table, destination)
    return destination


def load_members_from_parquet(path: str | Path) -> list[Member]:
    """Load members from a Parquet file."""

    source = Path(path)
    table = pq.read_table(source)
    return [Member(**row) for row in table.to_pylist()]


def select_top_members(
    members: Iterable[Member],
    limit: int,
    *,
    key: str = "review_count",
) -> list[Member]:
    """Return members sorted descending by the requested metric."""

    if limit < 1:
        raise ValueError("`limit` must be positive.")

    valid_members = [member for member in members if getattr(member, key, None) is not None]
    sorted_members = sorted(valid_members, key=lambda m: getattr(m, key, 0), reverse=True)
    return sorted_members[:limit]


async def fetch_top_member_reviews_from_parquet(
    parquet_path: str | Path,
    top_n: int,
    *,
    max_pages_per_user: int | None = None,
    client: httpx.AsyncClient | None = None,
) -> dict[str, list[Review]]:
    """Load members from parquet and fetch reviews for the top N accounts."""

    members = load_members_from_parquet(parquet_path)
    top_members = select_top_members(members, top_n)

    close_client = False
    if client is None:
        client = httpx.AsyncClient(
            headers=DEFAULT_HEADERS,
            follow_redirects=True,
            timeout=httpx.Timeout(20.0, connect=10.0),
        )
        close_client = True

    results: dict[str, list[Review]] = {}
    try:
        for member in top_members:
            results[member.username] = await fetch_user_reviews(
                username=member.username,
                max_pages=max_pages_per_user,
                client=client,
            )
        return results
    finally:
        if close_client:
            await client.aclose()


__all__ = [
    "MemberScrapeError",
    "fetch_members",
    "save_members_to_parquet",
    "load_members_from_parquet",
    "select_top_members",
    "fetch_top_member_reviews_from_parquet",
]

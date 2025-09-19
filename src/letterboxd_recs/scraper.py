from __future__ import annotations

import asyncio
import re
from datetime import date
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup
from bs4.element import Tag

from .models import Review

BASE_URL = "https://letterboxd.com"
DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) "
        "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}
RATING_CLASS_PATTERN = re.compile(r"rated-(\d+)")


class LetterboxdError(RuntimeError):
    """Base error for scraper operations."""


class UserNotFoundError(LetterboxdError):
    """Raised when the requested user does not exist or has no public reviews."""


async def fetch_user_reviews(
    username: str,
    *,
    max_pages: int | None = None,
    client: httpx.AsyncClient | None = None,
) -> list[Review]:
    """Scrape all available review entries for a Letterboxd user."""

    if max_pages is not None and max_pages < 1:
        raise ValueError("`max_pages` must be positive when provided.")

    close_client = False
    if client is None:
        client = httpx.AsyncClient(
            headers=DEFAULT_HEADERS,
            follow_redirects=True,
            timeout=httpx.Timeout(20.0, connect=10.0),
        )
        close_client = True

    reviews: list[Review] = []
    next_path = f"/{username}/films/reviews/"
    visited_paths: set[str] = set()
    page_number = 1

    try:
        while next_path and (max_pages is None or page_number <= max_pages):
            if next_path in visited_paths:
                break
            visited_paths.add(next_path)

            response = await client.get(urljoin(BASE_URL, next_path))
            if response.status_code == 404:
                raise UserNotFoundError(
                    f"User '{username}' not found or has no public reviews."
                )
            response.raise_for_status()

            soup = BeautifulSoup(response.text, "html.parser")
            page_reviews = await _parse_reviews_from_page(soup, username=username, client=client)
            reviews.extend(page_reviews)

            next_link = soup.select_one(".pagination a.next")
            next_path = next_link["href"] if next_link and next_link.has_attr("href") else None
            page_number += 1

        return reviews
    finally:
        if close_client:
            await client.aclose()


async def _parse_reviews_from_page(
    soup: BeautifulSoup, *, username: str, client: httpx.AsyncClient
) -> list[Review]:
    articles = soup.select("article.production-viewing[data-object-name='review']")
    if not articles:
        return []

    tasks = [
        _parse_single_review(article, username=username, client=client) for article in articles
    ]
    results = await asyncio.gather(*tasks, return_exceptions=False)
    return [review for review in results if review is not None]


async def _parse_single_review(
    article: Tag, *, username: str, client: httpx.AsyncClient
) -> Review | None:
    review_id = article.get("data-object-id")
    header_link = article.select_one("header.inline-production-masthead h2 a")
    if not review_id or header_link is None:
        return None

    film_title = header_link.get_text(strip=True)
    review_url = urljoin(BASE_URL, header_link.get("href") or "")

    poster_component = article.select_one(".react-component.figure")
    film_path = poster_component.get("data-item-link") if poster_component else None
    film_url = urljoin(BASE_URL, film_path or header_link.get("href") or "")

    film_year = _extract_film_year(article)
    rating = _extract_rating(article)
    liked = article.select_one(".icon-liked") is not None
    rewatch = _extract_rewatch_flag(article)
    watched_date = _extract_watched_date(article)
    like_count = _extract_like_count(article)

    language = None
    content = None
    review_body = article.select_one(".js-review-body")
    if review_body is not None:
        language = review_body.get("lang")
        full_text_url = review_body.get("data-full-text-url")
        if full_text_url:
            content = await _fetch_full_text(client, full_text_url)
        else:
            content = _normalize_text(review_body.get_text("\n"))

    return Review(
        review_id=review_id,
        username=username,
        film_title=film_title,
        film_year=film_year,
        film_url=film_url,
        review_url=review_url,
        rating=rating,
        liked=liked,
        rewatch=rewatch,
        watched_date=watched_date,
        language=language,
        content=content,
        like_count=like_count,
    )


def _extract_rating(article: Tag) -> float | None:
    rating_tag = article.select_one("span.rating")
    if rating_tag is None:
        return None

    for class_name in rating_tag.get("class", []):
        match = RATING_CLASS_PATTERN.search(class_name)
        if match:
            value = int(match.group(1))
            return value / 2

    text = rating_tag.get_text(strip=True)
    if text.count("★"):
        return text.count("★") + 0.5 * text.count("½")
    return None


def _extract_like_count(article: Tag) -> int | None:
    like_element = article.select_one(".review-actions [data-count]")
    if like_element is None:
        return None

    raw_value = like_element.get("data-count")
    if raw_value is None:
        return None
    try:
        return int(raw_value)
    except ValueError:
        return None


def _extract_rewatch_flag(article: Tag) -> bool:
    context_link = article.select_one(".content-reactions-strip .context")
    if context_link is None:
        return False
    text = context_link.get_text(strip=True).lower()
    return "rewatch" in text


def _extract_film_year(article: Tag) -> int | None:
    release_tag = article.select_one("span.releasedate")
    if release_tag is None:
        return None
    text = release_tag.get_text(strip=True)
    if text.isdigit():
        return int(text)
    return None


def _extract_watched_date(article: Tag) -> date | None:
    time_tag = article.select_one("time.timestamp")
    if time_tag is None or not time_tag.has_attr("datetime"):
        return None
    try:
        return date.fromisoformat(time_tag["datetime"])
    except ValueError:
        return None


async def _fetch_full_text(client: httpx.AsyncClient, path: str) -> str | None:
    response = await client.get(urljoin(BASE_URL, path))
    response.raise_for_status()
    snippet = BeautifulSoup(response.text, "html.parser")
    return _normalize_text(snippet.get_text("\n"))


def _normalize_text(text: str | None) -> str | None:
    if text is None:
        return None
    normalized = "\n".join(line.strip() for line in text.splitlines())
    normalized = normalized.strip()
    return normalized or None


__all__ = ["fetch_user_reviews", "LetterboxdError", "UserNotFoundError"]

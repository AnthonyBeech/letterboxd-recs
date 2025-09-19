from __future__ import annotations

import asyncio
from pathlib import Path

import click

from .movies import DEFAULT_TMDB_LANGUAGE
from .pipeline import build_top_user_review_datasets


@click.group()
def cli() -> None:
    """Command-line tools for the Letterboxd recommendations project."""


@cli.command("collect-top-users")
@click.option("--category", default="popular", show_default=True, help="Member directory segment")
@click.option(
    "--member-pages",
    type=int,
    default=None,
    help="Limit number of member pages to fetch (default: all)",
)
@click.option(
    "--top-n",
    type=int,
    default=10,
    show_default=True,
    help="Number of members to scrape",
)
@click.option(
    "--review-pages",
    type=int,
    default=None,
    help="Limit review pages per member (default: all)",
)
@click.option(
    "--output-dir",
    type=click.Path(path_type=Path),
    default=Path("data"),
    show_default=True,
    help="Directory for generated Parquet files",
)
@click.option(
    "--tmdb-language",
    default=DEFAULT_TMDB_LANGUAGE,
    show_default=True,
    help="Preferred TMDB language",
)
@click.option(
    "--tmdb-api-key",
    default=None,
    envvar="TMDB_API_KEY",
    help="TMDB API key (falls back to TMDB_API_KEY env var)",
)
@click.option(
    "--refresh-members/--no-refresh-members",
    default=False,
    help="Force re-fetch of member directory even if cached parquet exists",
)
@click.option(
    "--tqdm/--no-tqdm",
    "use_tqdm",
    default=None,
    help="Force enable or disable tqdm progress bar (default: auto)",
)
def collect_top_users(
    *,
    category: str,
    member_pages: int | None,
    top_n: int,
    review_pages: int | None,
    output_dir: Path,
    tmdb_language: str,
    tmdb_api_key: str | None,
    refresh_members: bool,
    use_tqdm: bool | None,
) -> None:
    """Scrape top Letterboxd users, reviews, and optional TMDB metadata."""

    click.echo("Starting top-user collection pipeline…", err=False)

    def progress(message: str) -> None:
        click.echo(message, err=False)

    paths = asyncio.run(
        build_top_user_review_datasets(
            category=category,
            member_pages=member_pages,
            top_n=top_n,
            review_pages=review_pages,
            output_dir=output_dir,
        tmdb_api_key=tmdb_api_key,
        tmdb_language=tmdb_language,
        progress=progress,
        force_refresh_members=refresh_members,
        use_tqdm=use_tqdm,
    )
    )

    click.echo("Artifacts written:")
    for label, path in paths.items():
        click.echo(f"  {label}: {path}")


def main() -> None:  # pragma: no cover - Click handles invocation
    cli()


__all__ = ["main", "cli"]

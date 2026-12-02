"""Spotify library and playlist backup command."""

from __future__ import annotations

import json
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

import click
from spotipy.exceptions import SpotifyException, SpotifyOauthError

from spotify_tools import config, spotify
from spotify_tools.backup import BackupError, collect_backup

if TYPE_CHECKING:
    from collections.abc import Iterator

    from spotify_tools.backup import Update


@contextmanager
def _terminal_progress(
    label: str, total: int | None, *, show_count: bool
) -> Iterator[Update]:
    stream = click.get_text_stream("stderr")
    if not stream.isatty():
        yield lambda _, _detail: None
        return

    empty: list[str] = []
    with click.progressbar(
        iter(empty),
        length=total,
        label=label,
        file=stream,
        show_pos=show_count,
        show_percent=False,
        show_eta=False,
        width=16,
        item_show_func=lambda item: item,
    ) as bar:

        def update(steps: int, detail: str | None) -> None:
            bar.update(steps, current_item=detail)
            if not steps:
                # Page updates change the status without completing a library section.
                bar.render_progress()

        yield update


@click.command()
@click.option(
    "--output",
    required=True,
    type=click.Path(dir_okay=False, path_type=Path),
    help="Write the JSON backup to this file.",
)
@click.option("--playlist", help="Back up just this Spotify playlist URL, URI, or ID.")
def backup(output: Path, playlist: str | None) -> None:
    """Back up playlists, saved albums, and liked tracks to JSON."""
    try:
        with spotify.create_spotify_client(
            config.user_cache_dir(),
            extra_scopes=("playlist-read-private", "playlist-read-collaborative"),
        ) as sp:
            snapshot, unreadable = collect_backup(
                sp, playlist, progress=_terminal_progress
            )
    except FileNotFoundError as exc:
        raise click.ClickException(
            "Run `spt configure` before backing up Spotify."
        ) from exc
    except (BackupError, SpotifyException, SpotifyOauthError) as exc:
        raise click.ClickException(f"Could not read Spotify data: {exc}") from exc

    if unreadable and output.exists():
        raise click.ClickException(
            f"Spotify did not return items for {len(unreadable)} playlist(s). "
            f"Existing backup at {output} was not replaced; "
            "choose a new output path to save the partial backup."
        )

    try:
        with click.open_file(output, "w", encoding="utf-8", atomic=True) as target:
            json.dump(snapshot, target, ensure_ascii=False, indent=2)
            target.write("\n")
    except OSError as exc:
        raise click.ClickException(
            f"Could not write backup to {output}: {exc}"
        ) from exc

    if unreadable:
        raise click.ClickException(
            f"Partial backup written to {output}: Spotify did not return items for "
            f"{len(unreadable)} playlist(s). See items_error in the JSON."
        )
    click.echo(f"Backup written to {output}")

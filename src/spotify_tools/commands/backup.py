"""Spotify library and playlist backup command."""

from __future__ import annotations

import json
from pathlib import Path

import click
from spotipy.exceptions import SpotifyException, SpotifyOauthError

from spotify_tools import config, spotify
from spotify_tools.backup import BackupError, collect_backup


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
            snapshot, unreadable = collect_backup(sp, playlist)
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

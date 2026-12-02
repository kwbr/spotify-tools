"""Collect a JSON-ready snapshot of a user's Spotify library."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from spotipy.exceptions import SpotifyException

if TYPE_CHECKING:
    from spotipy import Spotify


class BackupError(Exception):
    """Spotify did not return the data needed for the backup."""


def _require_object(response: Any) -> dict[str, Any]:
    if not isinstance(response, dict):
        raise BackupError("Spotify returned an unexpected response.")
    return response


def _all_items(sp: Spotify, response: Any) -> list[Any]:
    items: list[Any] = []
    while True:
        page = _require_object(response)
        items.extend(page["items"])
        if not page["next"]:
            return items
        response = sp.next(page)


def collect_backup(
    sp: Spotify, playlist: str | None = None
) -> tuple[dict[str, Any], list[str]]:
    """Collect a library or single-playlist backup and identify unreadable playlists."""
    backup: dict[str, Any] = {
        "version": 1,
        "exported_at": datetime.now(UTC).isoformat(),
    }
    playlists = (
        [_require_object(sp.playlist(playlist))]
        if playlist is not None
        else _all_items(sp, sp.current_user_playlists())
    )
    entries = []
    unreadable = []
    for metadata in playlists:
        playlist_id = metadata["id"]
        # The dedicated items endpoint supplies the complete ordered list.
        entry: dict[str, Any] = {
            "playlist": {
                key: value
                for key, value in metadata.items()
                if key not in {"items", "tracks"}
            }
        }
        try:
            entry["items"] = _all_items(sp, sp.playlist_items(playlist_id, limit=50))
        except SpotifyException as exc:
            if playlist is not None or exc.http_status not in {403, 404}:
                raise
            entry["items"] = None
            entry["items_error"] = {"http_status": exc.http_status}
            unreadable.append(playlist_id)
        entries.append(entry)

    backup["playlists"] = entries
    if playlist is None:
        backup["saved_albums"] = _all_items(sp, sp.current_user_saved_albums(limit=50))
        backup["saved_tracks"] = _all_items(sp, sp.current_user_saved_tracks(limit=50))
    return backup, unreadable

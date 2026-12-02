"""Collect a JSON-ready snapshot of a user's Spotify library."""

from __future__ import annotations

from contextlib import nullcontext
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from spotipy.exceptions import SpotifyException

if TYPE_CHECKING:
    from collections.abc import Callable
    from contextlib import AbstractContextManager
    from typing import Protocol

    from spotipy import Spotify

    type Update = Callable[[int, str | None], None]

    class Progress(Protocol):
        def __call__(
            self, label: str, total: int | None, *, show_count: bool
        ) -> AbstractContextManager[Update]: ...


class BackupError(Exception):
    """Spotify did not return the data needed for the backup."""


def _require_object(response: Any) -> dict[str, Any]:
    if not isinstance(response, dict):
        raise BackupError("Spotify returned an unexpected response.")
    return response


def _ignore_progress(_: int) -> None:
    pass


def _no_progress(
    label: str, total: int | None, *, show_count: bool
) -> AbstractContextManager[Update]:
    return nullcontext(lambda _, _detail: None)


def _section_progress(update: Update, label: str) -> Callable[[int], None]:
    update(0, f"{label} · fetching")
    count = 0

    def page_fetched(size: int) -> None:
        nonlocal count
        count += size
        update(0, f"{label} · {count} items")

    return page_fetched


def _all_items(
    sp: Spotify, response: Any, advance: Callable[[int], None] = _ignore_progress
) -> list[Any]:
    items: list[Any] = []
    while True:
        page = _require_object(response)
        batch = page["items"]
        items.extend(batch)
        advance(len(batch))
        if not page["next"]:
            return items
        response = sp.next(page)


def _playlist_entry(metadata: dict[str, Any]) -> dict[str, Any]:
    # The dedicated items endpoint supplies the complete ordered list.
    return {
        "playlist": {
            key: value
            for key, value in metadata.items()
            if key not in {"items", "tracks"}
        }
    }


def collect_backup(
    sp: Spotify, playlist: str | None = None, *, progress: Progress = _no_progress
) -> tuple[dict[str, Any], list[str]]:
    """Collect a library or single-playlist backup and identify unreadable playlists."""
    backup: dict[str, Any] = {
        "version": 1,
        "exported_at": datetime.now(UTC).isoformat(),
    }
    if playlist is not None:
        metadata = _require_object(sp.playlist(playlist))
        first_page = _require_object(sp.playlist_items(metadata["id"], limit=50))
        entry = _playlist_entry(metadata)
        with progress("Playlist", first_page.get("total"), show_count=True) as update:
            entry["items"] = _all_items(sp, first_page, lambda size: update(size, None))
        backup["playlists"] = [entry]
        return backup, []

    playlists = _all_items(sp, sp.current_user_playlists())
    entries = []
    unreadable = []
    with progress("Backup", len(playlists) + 2, show_count=False) as update:
        for index, metadata in enumerate(playlists, 1):
            playlist_id = metadata["id"]
            entry = _playlist_entry(metadata)
            on_page = _section_progress(update, f"Playlist {index}/{len(playlists)}")
            try:
                entry["items"] = _all_items(
                    sp, sp.playlist_items(playlist_id, limit=50), on_page
                )
            except SpotifyException as exc:
                if exc.http_status not in {403, 404}:
                    raise
                entry["items"] = None
                entry["items_error"] = {"http_status": exc.http_status}
                unreadable.append(playlist_id)
            entries.append(entry)
            update(1, None)

        backup["playlists"] = entries
        on_page = _section_progress(update, "Saved albums")
        backup["saved_albums"] = _all_items(
            sp, sp.current_user_saved_albums(limit=50), on_page
        )
        update(1, None)
        on_page = _section_progress(update, "Liked tracks")
        backup["saved_tracks"] = _all_items(
            sp, sp.current_user_saved_tracks(limit=50), on_page
        )
        update(1, "Library fetched")
    return backup, unreadable

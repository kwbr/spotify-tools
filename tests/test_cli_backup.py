from __future__ import annotations

import json
from datetime import datetime
from io import StringIO

import click
import pytest
from spotipy.exceptions import SpotifyException

from spotify_tools.cli import cli


@pytest.fixture
def backup_client(mocker, mock_spotify_client):
    client = mock_spotify_client
    client.current_user_playlists.return_value = page([])
    client.current_user_saved_albums.return_value = page([])
    client.current_user_saved_tracks.return_value = page([])
    factory = mocker.patch("spotify_tools.spotify.create_spotify_client")
    factory.return_value.__enter__.return_value = client
    return client, factory


def page(items, next_url=None):
    return {"items": items, "next": next_url}


def test_backup_collects_all_pages(runner, backup_client, tmp_path):
    sp, factory = backup_client
    output = tmp_path / "library.json"
    playlist_a = {"id": "playlist-a", "name": "Café", "items": {"total": 3}}
    playlist_b = {"id": "playlist-b"}
    track = {"added_at": "2026-01-01T00:00:00Z", "item": {"type": "track"}}
    episode = {"item": {"type": "episode"}}
    unavailable = {"item": None}
    album_a = {"album": {"uri": "spotify:album:one"}}
    album_b = {"album": {"uri": "spotify:album:two"}}
    saved_a = {"track": {"uri": "spotify:track:one"}}
    saved_b = {"track": {"uri": "spotify:track:two"}}
    sp.current_user_playlists.return_value = page([playlist_a], "playlists-next")
    sp.playlist_items.side_effect = [page([track], "items-next"), page([])]
    sp.current_user_saved_albums.return_value = page([album_a], "albums-next")
    sp.current_user_saved_tracks.return_value = page([saved_a], "tracks-next")
    next_pages = {
        "playlists-next": page([playlist_b]),
        "items-next": page([episode, unavailable]),
        "albums-next": page([album_b]),
        "tracks-next": page([saved_b]),
    }
    sp.next.side_effect = lambda current: next_pages[current["next"]]

    result = runner.invoke(cli, ["backup", "--output", str(output)])

    assert result.exit_code == 0, result.output
    assert result.stderr == ""
    snapshot = json.loads(output.read_text(encoding="utf-8"))
    assert snapshot.pop("version") == 1
    assert (
        datetime.fromisoformat(snapshot.pop("exported_at")).utcoffset().total_seconds()
        == 0
    )
    assert snapshot == {
        "playlists": [
            {
                "playlist": {"id": "playlist-a", "name": "Café"},
                "items": [track, episode, unavailable],
            },
            {"playlist": playlist_b, "items": []},
        ],
        "saved_albums": [album_a, album_b],
        "saved_tracks": [saved_a, saved_b],
    }
    assert sp.next.call_count == 4
    assert factory.call_args.kwargs["extra_scopes"] == (
        "playlist-read-private",
        "playlist-read-collaborative",
    )


@pytest.fixture
def terminal_stderr(mocker):
    class Terminal(StringIO):
        def isatty(self):
            return True

    stream = Terminal()
    get_text_stream = click.get_text_stream
    mocker.patch.object(
        click,
        "get_text_stream",
        side_effect=lambda name: stream if name == "stderr" else get_text_stream(name),
    )
    return stream


def test_library_backup_shows_progress_for_each_section(
    runner, backup_client, terminal_stderr, tmp_path
):
    sp, _ = backup_client
    sp.current_user_playlists.return_value = page([{"id": "playlist-a"}])
    sp.playlist_items.return_value = page([])

    result = runner.invoke(cli, ["backup", "--output", str(tmp_path / "library.json")])

    assert result.exit_code == 0, result.output
    display = terminal_stderr.getvalue()
    positions = [
        display.index(label)
        for label in ("Playlist 1/1", "Saved albums", "Liked tracks", "Library fetched")
    ]
    assert positions == sorted(positions)
    assert "/3" not in display
    assert "Backup  [" not in result.stdout


def test_library_backup_reports_progress_inside_playlist_after_first_fifty(
    runner, backup_client, terminal_stderr, tmp_path
):
    sp, _ = backup_client
    first_fifty = [{"id": str(n)} for n in range(1, 51)]
    sp.current_user_playlists.return_value = page(first_fifty, "playlists-next")
    batch = [{"item": None}] * 50

    def playlist_items(playlist_id, *, limit):
        assert limit == 50
        if playlist_id == "51":
            assert "Playlist 51/51 · fetching" in terminal_stderr.getvalue()
            return page(batch, "items-next")
        return page([])

    def next_page(current):
        if current["next"] == "playlists-next":
            return page([{"id": "51"}])
        assert "Playlist 51/51 · 50 items" in terminal_stderr.getvalue()
        assert "Playlist 51/51 · 51 items" not in terminal_stderr.getvalue()
        return page([{"item": None}])

    sp.playlist_items.side_effect = playlist_items
    sp.next.side_effect = next_page
    output = tmp_path / "library.json"
    result = runner.invoke(cli, ["backup", "--output", str(output)])

    assert result.exit_code == 0, result.output
    display = terminal_stderr.getvalue()
    assert "Playlist 51/51 · 51 items" in display
    assert "Saved albums · fetching" in display
    assert "Liked tracks · fetching" in display
    assert "/53" not in display
    snapshot = json.loads(output.read_text(encoding="utf-8"))
    assert len(snapshot["playlists"]) == 51
    assert len(snapshot["playlists"][-1]["items"]) == 51


def test_single_playlist_advances_progress_between_pages(
    runner, backup_client, terminal_stderr, tmp_path
):
    sp, _ = backup_client
    sp.playlist.return_value = {"id": "playlist-a"}
    sp.playlist_items.return_value = {
        **page([{"item": None}], "items-next"),
        "total": 3,
    }

    def next_page(_):
        assert "1/3" in terminal_stderr.getvalue()
        assert "3/3" not in terminal_stderr.getvalue()
        return page([{"item": None}, {"item": None}])

    sp.next.side_effect = next_page
    result = runner.invoke(
        cli,
        ["backup", "--playlist", "playlist-a", "--output", str(tmp_path / "list.json")],
    )

    assert result.exit_code == 0, result.output
    assert "Playlist  [" in terminal_stderr.getvalue()
    assert "3/3" in terminal_stderr.getvalue()


def test_backup_single_playlist_does_not_read_library(runner, backup_client, tmp_path):
    sp, _ = backup_client
    output = tmp_path / "playlist.json"
    url = "https://open.spotify.com/playlist/example?si=abc"
    sp.playlist.return_value = {"id": "example", "tracks": {"items": []}}
    sp.playlist_items.return_value = page([{"item": {"name": "Example"}}])

    result = runner.invoke(cli, ["backup", "--playlist", url, "--output", str(output)])

    assert result.exit_code == 0, result.output
    snapshot = json.loads(output.read_text(encoding="utf-8"))
    assert snapshot["playlists"] == [
        {"playlist": {"id": "example"}, "items": [{"item": {"name": "Example"}}]}
    ]
    assert "saved_albums" not in snapshot
    assert "saved_tracks" not in snapshot
    sp.playlist.assert_called_once_with(url)
    sp.playlist_items.assert_called_once_with("example", limit=50)
    sp.current_user_playlists.assert_not_called()
    sp.current_user_saved_albums.assert_not_called()
    sp.current_user_saved_tracks.assert_not_called()


def test_backup_records_unreadable_playlist_and_continues(
    runner, backup_client, tmp_path
):
    sp, _ = backup_client
    output = tmp_path / "partial.json"
    sp.current_user_playlists.return_value = page([{"id": "hidden"}, {"id": "visible"}])
    sp.playlist_items.side_effect = [SpotifyException(403, -1, "Forbidden"), page([])]

    result = runner.invoke(cli, ["backup", "--output", str(output)])

    assert result.exit_code == 1
    assert "Partial backup written" in result.output
    snapshot = json.loads(output.read_text(encoding="utf-8"))
    assert snapshot["playlists"] == [
        {
            "playlist": {"id": "hidden"},
            "items": None,
            "items_error": {"http_status": 403},
        },
        {"playlist": {"id": "visible"}, "items": []},
    ]
    assert snapshot["saved_albums"] == snapshot["saved_tracks"] == []


@pytest.mark.parametrize(
    ("status", "target", "message"),
    [
        (403, None, "was not replaced"),
        (429, None, "Could not read Spotify data"),
        (404, "hidden", "Could not read Spotify data"),
    ],
)
def test_failed_backup_leaves_existing_file_intact(
    runner, backup_client, tmp_path, status, target, message
):
    sp, _ = backup_client
    output = tmp_path / "existing.json"
    output.write_text("previous backup", encoding="utf-8")
    sp.current_user_playlists.return_value = page([{"id": "hidden"}])
    sp.playlist.return_value = {"id": "hidden"}
    sp.playlist_items.side_effect = SpotifyException(status, -1, "Request failed")
    args = ["backup", "--output", str(output)]
    if target:
        args.extend(["--playlist", target])

    result = runner.invoke(cli, args)

    assert result.exit_code == 1
    assert message in result.output
    assert output.read_text(encoding="utf-8") == "previous backup"

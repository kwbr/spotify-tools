# spotify-tools

[![License](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](https://github.com/simonw/s3-credentials/blob/master/LICENSE)

A CLI tool for discovering music, creating playlists, and backing up your Spotify library.

## Installation

Install this tool using `pip`:

```
pip install git+https://github.com/kwbr/spotify-tools
```

Or with `uv`:

```
uv install git+https://github.com/kwbr/spotify-tools
```

## Setup

Before using the tool, configure your Spotify API credentials:

```console
spt configure
```

This will prompt you to enter your Spotify app credentials (client ID, client secret, redirect URI). You can create a Spotify app at https://developer.spotify.com/dashboard.

## Usage

The tool installs a `spt` cli command.

```console
$ spt --help
Usage: spt [OPTIONS] COMMAND [ARGS]...

  A tool for working with Spotify

Options:
  --version  Show the version and exit.
  --help     Show this message and exit.

Commands:
  backup         Back up playlists, saved albums, and liked tracks to JSON
  configure      Set up Spotify API credentials
  create-playlist Create a playlist from tracks and albums
  list-albums    List albums from user's library
  random-album   Get random album from user's Library
  refresh-cache  Refresh the albums cache
```

### Random Album Discovery

Get a random album from your saved library:

```console
# Basic usage
spt random-album

# Filter by year or year range
spt random-album --year 2020
spt random-album --year 1990-2000

# Get multiple random albums
spt random-album --count 3

# Verbose output with album details
spt random-album -v
```

### Playlist Creation

Create playlists from tracks, albums, or a mix of both:

```console
# Create from individual items
spt create-playlist "Bohemian Rhapsody" "album:Dark Side of the Moon"

# Use prefixes for specific search types
spt create-playlist "track:Yesterday" "album:Abbey Road" "single:Hey Jude"

# Create from a file of track names/URIs
spt create-playlist --file my-tracks.txt --name "My Playlist"

# Use Spotify URIs directly
spt create-playlist spotify:track:123abc spotify:album:456def

# Dry run to see what would be added
spt create-playlist --dry-run "album:Dark Side of the Moon"

# Export resolved track URIs to a file
spt create-playlist --output backup.txt --name "My Mix" "Bohemian Rhapsody"
```

### Spotify Backup

Export your playlists, saved albums, and liked tracks to a local JSON file:

```bash
spt backup --output spotify-backup.json
```

To export just one playlist, pass its Spotify URL, URI, or ID:

```bash
spt backup --playlist 'https://open.spotify.com/playlist/PLAYLIST_ID' --output playlist.json
```

The first backup may ask you to grant playlist read access. The command does
not change your Spotify library. It exports metadata and playlist items in
order, not audio files; it does not restore a backup to Spotify. In an
interactive terminal, a progress bar shows the backup as it runs.

Spotify may let the tool see a playlist without letting it read the contents.
A library backup records those playlists with `items: null` and `items_error`
and exits nonzero. Use a new output path to save a partial backup; it won't
replace an existing file. A successful backup replaces the output file if it
already exists.

### Cache Management

The tool caches your album library for faster performance:

```console
# Refresh cache when your library changes
spt refresh-cache

# List cached albums by year
spt list-albums --year 2020
```

## Development

The development workflow uses [uv](https://docs.astral.sh/uv/) and the checked-in
lockfile:

```bash
git clone https://github.com/kwbr/spotify-tools.git
cd spotify-tools
uv sync --locked
```

Run the same quality gate used in CI:

```bash
make check
```

Other development commands are available through the Makefile:

```bash
make help          # List available targets
make format        # Apply Ruff lint fixes and formatting
make typecheck     # Run Pyright
make test          # Run pytest
make clean         # Remove generated caches and coverage output
```

Run the CLI in development with `uv run spt --help`.

#!/usr/bin/env python3
"""Turn a Spotify data export into a ranked album shopping list.

Reads whatever is present in the unzipped export folder(s):
  YourLibrary.json                 liked songs, saved albums, followed artists
  Playlist*.json                   your playlists
  Streaming_History_Audio_*.json   extended streaming history (plays >= 30s)
Writes a CSV ranked by how much each album matters to you, with a Bandcamp
search link per row. Standard library only. Nothing is sent anywhere.

  spotify-shopping-list.py <export-dir> [<export-dir> ...] -o shopping-list.csv
"""
import argparse
import csv
import json
import sys
import urllib.parse
from collections import defaultdict
from pathlib import Path

MIN_PLAY_MS = 30_000  # same "it counts as a listen" rule scrobblers use


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def norm(s):
    return " ".join((s or "").split())


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("dirs", nargs="+", type=Path, help="unzipped Spotify export folder(s)")
    ap.add_argument("-o", "--out", type=Path, default=Path("shopping-list.csv"))
    args = ap.parse_args()

    # key: (artist, album) -> counters
    albums = defaultdict(lambda: {"liked": 0, "saved": 0, "playlist": 0, "plays": 0, "minutes": 0.0})
    followed = set()
    seen = defaultdict(int)

    def files(pattern):
        for d in args.dirs:
            yield from sorted(d.rglob(pattern))

    for p in files("YourLibrary.json"):
        lib = load(p)
        seen["YourLibrary.json"] += 1
        for t in lib.get("tracks", []):
            albums[(norm(t.get("artist")), norm(t.get("album")))]["liked"] += 1
        for a in lib.get("albums", []):
            albums[(norm(a.get("artist")), norm(a.get("album")))]["saved"] += 1
        for a in lib.get("artists", []):
            followed.add(norm(a.get("name")))

    for p in files("Playlist*.json"):
        seen["Playlist*.json"] += 1
        for pl in load(p).get("playlists", []):
            for item in pl.get("items", []):
                t = item.get("track") or {}
                if t.get("artistName"):
                    albums[(norm(t["artistName"]), norm(t.get("albumName")))]["playlist"] += 1

    for p in files("Streaming_History_Audio_*.json"):
        seen["Streaming_History_Audio_*.json"] += 1
        for r in load(p):
            artist = r.get("master_metadata_album_artist_name")
            ms = r.get("ms_played") or 0
            if artist and ms >= MIN_PLAY_MS:
                a = albums[(norm(artist), norm(r.get("master_metadata_album_album_name")))]
                a["plays"] += 1
                a["minutes"] += ms / 60000

    if not seen:
        sys.exit("No Spotify export files found. Point this at the unzipped export folder.")
    for name, n in seen.items():
        print(f"read {n} x {name}", file=sys.stderr)

    def score(c):
        # A saved album or a liked track is a deliberate choice; plays add weight.
        return c["saved"] * 10 + c["liked"] * 3 + c["playlist"] + c["plays"] * 0.2

    rows = sorted(((score(c), k, c) for k, c in albums.items() if k[0]), key=lambda r: -r[0])
    with open(args.out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["rank", "artist", "album", "score", "saved_album", "liked_tracks",
                    "playlist_tracks", "plays", "minutes", "followed_artist", "bandcamp_search"])
        for i, (s, (artist, album), c) in enumerate(rows, 1):
            q = urllib.parse.quote_plus(f"{artist} {album}".strip())
            w.writerow([i, artist, album, round(s, 1), c["saved"], c["liked"], c["playlist"],
                        c["plays"], round(c["minutes"]), "yes" if artist in followed else "",
                        f"https://bandcamp.com/search?q={q}&item_type=a"])
    print(f"wrote {len(rows)} albums to {args.out}", file=sys.stderr)


if __name__ == "__main__":
    main()

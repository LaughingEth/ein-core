#!/usr/bin/env python3
"""Hash-addressed bricks: no database container, just our hashes.

A brick is a compressed, append-only run of tiles addressed by the sha256 of its
own payload. The name IS the proof: rename the file and verification fails.

  pack   TILES.jsonl OUTDIR        -> <sha256>.brick + <sha256>.idx
  verify FILE.brick                -> recompute sha256, count, tip

Format:
  line 1  header JSON {"format":"einbrick/1","count":N,"tip":<addr of last tile>,
                       "first":<addr of first tile>,"sha256":<name>}
  line 2+ tiles, verbatim, one JSON object per line, in original order
  idx     JSON {"offset":[...],"count":N} byte offset of each tile in the
          *uncompressed* stream, for random access after decompression.
"""
import hashlib, json, sys, os
from pathlib import Path

import gzip
try:
    import zstandard as zstd
    HAVE_ZSTD = True
except Exception:
    HAVE_ZSTD = False


def addr_of(tile: dict) -> str:
    for k in ("addr", "id", "hash"):
        if isinstance(tile.get(k), str):
            return tile[k]
    body = tile.get("body", tile)
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def pack(tiles_path: str, outdir: str):
    tiles = [json.loads(l) for l in open(tiles_path) if l.strip()]
    if not tiles:
        sys.exit("no tiles")
    payload, offsets, pos = [], [], 0
    for t in tiles:
        line = json.dumps(t, separators=(",", ":"), sort_keys=True).encode()
        offsets.append(pos)
        payload.append(line)
        pos += len(line) + 1
    body = b"\n".join(payload) + b"\n"
    digest = hashlib.sha256(body).hexdigest()
    header = json.dumps({"format": "einbrick/1", "count": len(tiles),
                         "first": addr_of(tiles[0]), "tip": addr_of(tiles[-1]),
                         "sha256": digest, "comp": "zstd" if HAVE_ZSTD else "gzip"}).encode() + b"\n"
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True)
    brick = out / f"{digest}.brick"
    data = header + body
    if HAVE_ZSTD:
        data = zstd.ZstdCompressor(level=19).compress(data)
    else:
        data = gzip.compress(data, compresslevel=9)
    brick.write_bytes(data)
    (out / f"{digest}.idx").write_text(json.dumps({"count": len(tiles), "offsets": offsets}))
    print(f"brick {brick.name}")
    print(f"tiles {len(tiles)} · raw {len(body)/1e6:.3f} MB · on disk {len(data)/1e6:.3f} MB"
          f" · compression {'zstd-19' if HAVE_ZSTD else 'gzip-9'}")
    print(f"tip {addr_of(tiles[-1])[:32]}…")


def verify(path: str):
    p = Path(path)
    raw = p.read_bytes()
    if raw[:4] == b"\x28\xb5\x2f\xfd":
        data = zstd.ZstdDecompressor().decompress(raw, max_output_size=1 << 30)
    elif raw[:2] == b"\x1f\x8b":
        data = gzip.decompress(raw)
    else:
        data = raw
    nl = data.index(b"\n")
    header = json.loads(data[:nl]); body = data[nl + 1:]
    digest = hashlib.sha256(body).hexdigest()
    ok_name = digest == p.stem
    ok_head = digest == header["sha256"]
    lines = body.count(b"\n")
    print(f"name-matches-payload {ok_name} · header-matches-payload {ok_head} · tiles {lines}/{header['count']}")
    print("VERIFIED" if ok_name and ok_head and lines == header["count"] else "FAILED")
    return ok_name and ok_head


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    if sys.argv[1] == "pack":
        pack(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "bricks")
    elif sys.argv[1] == "verify":
        verify(sys.argv[2])
    else:
        sys.exit(__doc__)

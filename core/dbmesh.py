#!/usr/bin/env python3
"""Mesh sync for SQLite databases.

The rule: never copy a live .db file. Take a consistent snapshot with SQLite's
own backup API (safe under concurrent writers), name it by its sha256, and let
the mesh carry the snapshot as a brick. Peers verify the hash before use.

Commands
  snap   <db> [outdir]        consistent snapshot, named by hash
  verify <brick>              recompute sha256, report ok/mismatch
  restore <brick> <db>        write a snapshot back to a path (refuses if open)
"""
import hashlib, json, os, sqlite3, sys, time


def sha256_file(path, buf=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(buf)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def snap(db, outdir=None):
    """Consistent copy via the backup API; the source keeps serving writers."""
    outdir = outdir or os.path.join(os.path.dirname(os.path.abspath(db)), "snapshots")
    os.makedirs(outdir, exist_ok=True)
    tmp = os.path.join(outdir, ".tmp-%d.db" % os.getpid())
    src = sqlite3.connect("file:%s?mode=ro" % db, uri=True, timeout=30)
    dst = sqlite3.connect(tmp)
    try:
        src.backup(dst)          # atomic with respect to writers; retries internally
    finally:
        dst.close()
        src.close()
    ok = sqlite3.connect(tmp).execute("PRAGMA integrity_check").fetchone()[0]
    if ok != "ok":
        os.unlink(tmp)
        raise RuntimeError("snapshot failed integrity_check: %s" % ok)
    digest = sha256_file(tmp)
    final = os.path.join(outdir, digest + ".db")
    os.replace(tmp, final)
    meta = {"db": os.path.abspath(db), "sha256": digest,
            "bytes": os.path.getsize(final),
            "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "schema": "ein-dbsnap/1"}
    with open(final + ".json", "w") as f:
        json.dump(meta, f, indent=1, sort_keys=True)
    return meta


def verify(brick):
    digest = sha256_file(brick)
    stem = os.path.basename(brick).split(".")[0]
    return {"brick": brick, "sha256": digest, "name_matches": digest == stem}


def restore(brick, db):
    for suffix in ("-wal", "-shm", "-journal"):
        if os.path.exists(db + suffix):
            raise RuntimeError("target looks live (%s exists); stop the service first" % (db + suffix))
    with open(brick, "rb") as src, open(db, "wb") as dst:
        dst.write(src.read())
    os.chmod(db, 0o600)
    return {"restored": db, "sha256": sha256_file(db)}


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "snap":
        print(json.dumps(snap(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None), indent=1))
    elif cmd == "verify":
        print(json.dumps(verify(sys.argv[2]), indent=1))
    elif cmd == "restore":
        print(json.dumps(restore(sys.argv[2], sys.argv[3]), indent=1))
    else:
        sys.exit("usage: dbmesh.py snap|verify|restore ...")

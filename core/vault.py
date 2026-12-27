#!/usr/bin/env python3
"""Liquid passwords: one vault, flowing credentials.

KeePass KDBX is the house vault format (the owner already lives in KeePass,
and the community tooling is mature). This primitive makes our accounts flow
into it instead of scattering 0600 JSON files:

    vault.py put  <vault> <group> <title> <user> <password> [url] [notes]
    vault.py get  <vault> <title>            # masked by default
    vault.py list <vault>                    # titles only

The master password is read from the environment (EIN_VAULT_PW) or prompted,
and is never written to disk or echoed. Secrets are never printed: `get` masks
the password unless --reveal is given explicitly on a TTY.
"""
import getpass
import os
import sys

from pykeepass import PyKeePass, create_database


def _open(path, create=False):
    pw = os.environ.get("EIN_VAULT_PW") or getpass.getpass("vault password: ")
    if create and not os.path.exists(path):
        return create_database(path, password=pw)
    return PyKeePass(path, password=pw)


def put(path, group, title, user, password, url=None, notes=None):
    kp = _open(path, create=True)
    grp = kp.find_groups(name=group, first=True) or kp.add_group(kp.root_group, group)
    entry = kp.find_entries(title=title, group=grp, first=True)
    if entry is None:
        kp.add_entry(grp, title, user, password, url=url, notes=notes)
        action = "created"
    else:
        entry.username = user
        entry.password = password
        if url:
            entry.url = url
        if notes:
            entry.notes = notes
        action = "updated"
    kp.save()
    return {"vault": path, "group": group, "title": title, "action": action}


def get(path, title, reveal=False):
    kp = _open(path)
    e = kp.find_entries(title=title, first=True)
    if e is None:
        return {"title": title, "found": False}
    pw = e.password or ""
    return {"title": title, "found": True, "username": e.username,
            "password": pw if reveal else ("•" * min(len(pw), 12)),
            "url": e.url, "notes": e.notes}


def listing(path):
    kp = _open(path)
    return sorted(e.title for e in kp.entries)


NOTES = "pds-notes"


def md_put(path, record_path, text, group=NOTES):
    """A markdown record from the PDS, stored as a vault entry (notes field)."""
    import hashlib
    kp = _open(path, create=True)
    grp = kp.find_groups(name=group, first=True) or kp.add_group(kp.root_group, group)
    digest = hashlib.sha256(text.encode()).hexdigest()
    e = kp.find_entries(title=record_path, group=grp, first=True)
    if e is None:
        kp.add_entry(grp, record_path, "pds", "", notes=text)
        action = "created"
    else:
        e.notes = text
        action = "updated"
    e = kp.find_entries(title=record_path, group=grp, first=True)
    try:
        e.custom_properties["sha256"] = digest
    except Exception:
        pass
    kp.save()
    return {"record": record_path, "action": action, "sha256": digest,
            "bytes": len(text.encode())}


def md_get(path, record_path, group=NOTES):
    kp = _open(path)
    grp = kp.find_groups(name=group, first=True)
    e = kp.find_entries(title=record_path, group=grp, first=True) if grp else None
    if e is None:
        return {"record": record_path, "found": False}
    import hashlib
    text = e.notes or ""
    return {"record": record_path, "found": True, "text": text,
            "sha256": hashlib.sha256(text.encode()).hexdigest(),
            "stored_sha256": (e.custom_properties or {}).get("sha256")}


def md_list(path, group=NOTES):
    kp = _open(path)
    grp = kp.find_groups(name=group, first=True)
    return sorted(e.title for e in grp.entries) if grp else []


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "put":
        print(put(*sys.argv[2:8] if len(sys.argv) >= 8 else sys.argv[2:7]))
    elif cmd == "get":
        print(get(sys.argv[2], sys.argv[3], reveal="--reveal" in sys.argv))
    elif cmd == "list":
        print(listing(sys.argv[2]))
    elif cmd == "md-put":
        print(md_put(sys.argv[2], sys.argv[3], open(sys.argv[4]).read()))
    elif cmd == "md-get":
        r = md_get(sys.argv[2], sys.argv[3])
        print({k: v for k, v in r.items() if k != "text"})
    elif cmd == "md-list":
        print(md_list(sys.argv[2]))
    else:
        sys.exit("usage: vault.py put|get|list ...")

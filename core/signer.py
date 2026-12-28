#!/usr/bin/env python3
"""EIN-SHA air-gapped signer — the house's own, no borrowed branding or SDKs.

Three files and one rule. A wallet writes a request file; a machine that holds
the key reviews it, matches a fingerprint, and writes a reply file; the wallet
verifies the reply. No network in the signer path at all.

  signer.py request --to 0x.. --value 1.5 --chain 8453 [--data 0x..] [--out req.json]
  signer.py review  req.json
  signer.py sign    req.json --key key.hex [--confirm <8 hex of fingerprint>]
  signer.py verify  req.json reply.json

The fingerprint is sha256 over the canonical request body; the signature is
EIP-191 over that same canonical body, so what you confirm is exactly what was
signed. Confirmation requires typing the first 8 hex characters of the
fingerprint — the CLI version of hold-to-sign, so a script cannot quietly push
a transaction through a human's hands.
"""
import argparse, hashlib, json, os, sys, time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
try:
    from core import evm  # noqa: E402
except ImportError:
    import evm  # noqa: E402  (invoked as a script from inside core/)

SCHEMA_REQ = "ein-sign-request/1"
SCHEMA_REP = "ein-sign-reply/1"


def canonical(body):
    return json.dumps(body, sort_keys=True, separators=(",", ":")).encode()


def fingerprint(body):
    return hashlib.sha256(canonical(body)).hexdigest()


def make_request(to, value, chain_id, data=None, nonce=None, memo=None):
    body = {"to": to, "value": str(value), "chainId": int(chain_id)}
    if data:
        body["data"] = data
    if nonce is not None:
        body["nonce"] = int(nonce)
    if memo:
        body["memo"] = memo
    body["createdAt"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    return {"schema": SCHEMA_REQ, "body": body, "fingerprint": fingerprint(body)}


def human(req):
    b = req["body"]
    return "\n".join([
        "chain       %s" % b["chainId"],
        "to          %s" % b["to"],
        "value       %s" % b["value"],
        "data        %s" % (b.get("data") or "—"),
        "nonce       %s" % (b.get("nonce", "—")),
        "memo        %s" % (b.get("memo") or "—"),
        "",
        "fingerprint %s" % req["fingerprint"],
    ])


def sign(req, key_hex, confirm):
    if fingerprint(req["body"]) != req["fingerprint"]:
        raise SystemExit("request was modified after it was written — refusing")
    if confirm is None:
        raise SystemExit("refusing to sign without --confirm <first 8 hex of fingerprint>")
    if confirm.lower() != req["fingerprint"][:8]:
        raise SystemExit("confirmation does not match the fingerprint — refusing")
    address = evm.address_from_key(key_hex)
    sig, v = evm.sign(canonical(req["body"]).decode(), key_hex)
    return {"schema": SCHEMA_REP, "fingerprint": req["fingerprint"], "address": address,
            "signature": sig, "v": v, "signedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}


def verify(req, rep):
    problems = []
    if fingerprint(req["body"]) != req["fingerprint"]:
        problems.append("request fingerprint mismatch")
    if rep.get("fingerprint") != req["fingerprint"]:
        problems.append("reply does not answer this request")
    try:
        rec = evm.recover(canonical(req["body"]).decode(), rep["signature"], rep["v"])
    except Exception as e:  # malformed signature
        return {"ok": False, "problems": problems + ["recover failed: %s" % e]}
    if rec.lower() != rep["address"].lower():
        problems.append("recovered %s != declared %s" % (rec, rep["address"]))
    return {"ok": not problems, "problems": problems, "signer": rec}


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("request"); r.add_argument("--to", required=True); r.add_argument("--value", required=True)
    r.add_argument("--chain", default="8453"); r.add_argument("--data"); r.add_argument("--nonce", type=int)
    r.add_argument("--memo"); r.add_argument("--out", default="request.json")
    v = sub.add_parser("review"); v.add_argument("file")
    s = sub.add_parser("sign"); s.add_argument("file"); s.add_argument("--key", required=True); s.add_argument("--confirm")
    s.add_argument("--out", default="reply.json")
    w = sub.add_parser("verify"); w.add_argument("request"); w.add_argument("reply")
    a = ap.parse_args()

    if a.cmd == "request":
        req = make_request(a.to, a.value, a.chain, a.data, a.nonce, a.memo)
        open(a.out, "w").write(json.dumps(req, indent=1))
        print(human(req)); print("\nwrote", a.out)
    elif a.cmd == "review":
        print(human(json.load(open(a.file))))
    elif a.cmd == "sign":
        req = json.load(open(a.file))
        print(human(req)); print()
        rep = sign(req, open(a.key).read().strip(), a.confirm)
        open(a.out, "w").write(json.dumps(rep, indent=1))
        print("signed by", rep["address"], "\nwrote", a.out)
    elif a.cmd == "verify":
        print(json.dumps(verify(json.load(open(a.request)), json.load(open(a.reply))), indent=1))


if __name__ == "__main__":
    main()

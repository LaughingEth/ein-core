#!/usr/bin/env python3
"""Rails — fiat <-> stablecoin adapters for the house PDS.

Two live things exist on the internet today and both are wired here:

  Peer Pay (pay.peer.xyz)   merchant checkout: Venmo/CashApp/Zelle/PayPal/Wise/
                            Revolut/Monzo/Chime or crypto → USDC on Base.
                            POST checkout needs an API key (sandbox key is free);
                            reading an order by id needs no auth.
  Peer (peer.xyz, ZKP2P)    p2p on/offramp; public quotes need no API key.

Rules this module keeps:
  * no custody — money never rests here, an order is a pointer
  * no secrets in code — keys come from env (PEER_PAY_KEY)
  * dry-run by default — a call without a key returns the exact payload it would
    have sent, so a human can see the intent before anything moves
  * every order gets a hash, so a PDS record can commit to it

CLI:
  rails.py order <orderId>            read a real order (no auth)
  rails.py checkout --usdc 5 --rails venmo,cashapp [--dry-run]
  rails.py probe                      liveness of both APIs
"""
import hashlib, json, os, sys, time, urllib.request, urllib.error

PEER_PAY_API = "https://api.pay.peer.xyz"
PEER_API = "https://api.zkp2p.xyz"
FIAT_RAILS = ["venmo", "cashapp", "zelle", "paypal", "wise", "revolut", "monzo", "chime", "xmoney"]
CRYPTO_RAILS = ["relay_8453", "relay_1", "relay_137", "relay_42161", "relay_10", "relay_8253038",
                "relay_792703809", "relay_728126428", "near_intents_133701", "peer_wallet"]
USDC_BASE = {"chainId": 8453, "token": "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913"}


def _req(url, method="GET", body=None, headers=None, timeout=15):
    data = json.dumps(body).encode() if body is not None else None
    h = {"Content-Type": "application/json"}
    h.update(headers or {})
    r = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode() or "{}")
        except Exception:
            return e.code, {"raw": "unparseable error body"}


def checkout_payload(usdc, rails, notes=None, fiat=None):
    """The exact body Peer Pay's createCheckout sends. Kept in one place so a
    dry run and a live call can never drift apart."""
    if not rails or any(r not in FIAT_RAILS + CRYPTO_RAILS for r in rails):
        raise ValueError("unknown rail in %r" % (rails,))
    p = {"requestedUsdcAmount": "%.2f" % float(usdc), "enabledRails": list(rails)}
    if notes:
        p["notes"] = notes
    if fiat:
        p["requestedFiatAmount"], p["requestedFiatCurrency"] = fiat
    return p


def create_checkout(usdc, rails, notes=None, fiat=None, key=None):
    key = key or os.environ.get("PEER_PAY_KEY")
    body = checkout_payload(usdc, rails, notes, fiat)
    digest = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
    if not key:
        return {"mode": "dry-run", "reason": "PEER_PAY_KEY not set",
                "would_post": {"url": PEER_PAY_API + "/api/v1/checkouts", "body": body},
                "intentHash": digest}
    status, resp = _req(PEER_PAY_API + "/api/v1/checkouts", "POST", body, {"X-API-Key": key})
    return {"mode": "live", "status": status, "response": resp, "intentHash": digest}


def get_order(order_id):
    """Public read — no key. Proves the API path and returns the Customer view."""
    return _req("%s/api/v1/orders/%s" % (PEER_PAY_API, order_id))


def probe():
    out = {}
    st, resp = _req(PEER_PAY_API + "/api/v1/orders/probe-does-not-exist")
    out["peer_pay"] = {"status": st, "envelope": resp.get("message"), "live": st == 404}
    st2, resp2 = _req(PEER_API + "/")
    out["peer_zkp2p"] = {"status": st2, "live": st2 in (404, 200)}
    out["usdcBase"] = USDC_BASE
    out["at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    return out


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "probe"
    if cmd == "probe":
        print(json.dumps(probe(), indent=1))
    elif cmd == "order":
        print(json.dumps(get_order(sys.argv[2]), indent=1))
    elif cmd == "checkout":
        args = dict(zip(sys.argv[2::2], sys.argv[3::2]))
        rails = [r for r in args.get("--rails", "venmo").split(",") if r]
        print(json.dumps(create_checkout(args.get("--usdc", "5"), rails, args.get("--notes")), indent=1))
    else:
        sys.exit("usage: rails.py probe|order <id>|checkout --usdc 5 --rails venmo,cashapp")

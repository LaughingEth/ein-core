# ein-core — minimal mesh bootstrap (stripped)

The smallest set that lets a new machine join the mesh core. No corpus, no
family material, no credentials. Four pieces, one substrate.

| piece | file | what it does |
|---|---|---|
| identity | `core/wallet_bridge.py` | DID ↔ EVM binding, EIP-191, re-verified on read |
| canon | `core/brickpack.py` | hash-addressed bricks: filename = sha256(payload) |
| state | `core/superpose.py` | fan-out write, collapse-on-read, divergence stays open |
| delivery | `core/pipe.py` | messages as records in the recipient's repo |

## Bootstrap

```sh
make test     # offline, no network, no keys
```

Then point `PDS` at your host and supply account credentials out-of-band
(`EIN_CREDS=<path>`, 0600). Nothing is read from this repo.

## Doctrine

- The DID is the credential; the wallet is evidence; the p$t is tenancy.
- Our hash is the container: no database, no index server.
- Two copies is a claim; three copies is a check. Divergence is reported, never resolved silently.
- We never lock gates; the user does.

## Dependencies (vendored)

23 wheels in `vendor/`, pinned with `vendor/MANIFEST.sha256`; install offline:

```sh
make venv      # pip --no-index --find-links vendor
make verify-vendor
```

Nothing is fetched at build time. The only non-stdlib need is secp256k1 ECDSA
recovery + Keccak for address derivation; everything else in that tree is
eth-account's own baggage. Replacing it with ~150 lines of pure Python is the
path to a zero-dependency core.

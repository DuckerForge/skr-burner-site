#!/usr/bin/env python3
"""Daily update of the Burn Ledger (skrburner.xyz/burns). Runs on GitHub Actions, free: no keys, no paid RPC.

1. Starts from the data already published (burns/data/*.json).
2. Reads the app's public burn log (burnLog) and keeps the burns that are not on the page yet.
3. Checks EVERY new burn on-chain (public Solana RPC): the transaction succeeded, it was signed by the wallet the
   log says, and it burned SKR. The amount shown is the one read on-chain. Anything not verifiable today is skipped
   and tried again tomorrow. So a row written by hand in the log can never reach the page.
4. Rewrites the month files and summary.json. Wallets are shown masked (abcd…wxyz), as before.

python3 burns/update.py            (from the repo root)
"""
import collections, glob, json, os, time, urllib.request

DB = 'https://skr-burner-default-rtdb.europe-west1.firebasedatabase.app'
RPC = os.environ.get('BURNS_RPC', 'https://api.mainnet-beta.solana.com')
SKR = 'SKRbvo6Gf7GondiT3BbTfuRDPqLWei4j2Qy2NPGZhW3'
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')
MAX_NEW = int(os.environ.get('BURNS_MAX_NEW', '3000'))  # per run, to stay polite with the public RPC
mask = lambda w: f'{w[:4]}…{w[-4:]}'


def get_json(url, body=None, timeout=120):
    req = urllib.request.Request(url, body, {'content-type': 'application/json', 'user-agent': 'skrburner-burns-ledger'})
    return json.load(urllib.request.urlopen(req, timeout=timeout))


def rpc_tx(sig):
    body = json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'getTransaction',
                       'params': [sig, {'encoding': 'jsonParsed', 'maxSupportedTransactionVersion': 1, 'commitment': 'finalized'}]}).encode()
    for attempt in range(6):
        try:
            r = get_json(RPC, body, 60)
            if 'error' in r:
                raise RuntimeError(r['error'])
            return r.get('result')
        except Exception:
            time.sleep(3 + attempt * 5)
    return 'FAILED'


def onchain(sig):
    """(blockTime, signer, skr burned, nft) or None when it is not a good SKR burn (yet)."""
    tx = rpc_tx(sig)
    if not tx or tx == 'FAILED':
        return None
    meta = tx.get('meta') or {}
    if meta.get('err') is not None:
        return None
    msg = tx['transaction']['message']
    signer = next((k['pubkey'] for k in msg['accountKeys'] if k.get('signer')), None)
    ixs = list(msg.get('instructions', []))
    for inner in meta.get('innerInstructions') or []:
        ixs += inner.get('instructions', [])
    skr, nft = 0.0, False
    for ix in ixs:
        p = ix.get('parsed')
        if not isinstance(p, dict):
            continue
        info = p.get('info', {})
        if p.get('type') in ('burn', 'burnChecked') and info.get('mint') == SKR:
            amt = info.get('tokenAmount', {}).get('uiAmount')
            skr += float(amt) if amt is not None else int(info.get('amount', 0)) / 1e6
    if any(k['pubkey'] == 'metaqbxxUerdq28cj1RbAWkYQm3ybzjb6a8bt518x1s' for k in msg['accountKeys']):
        nft = True
    if skr <= 0 or not tx.get('blockTime'):
        return None
    return int(tx['blockTime']), signer, round(skr, 6), 1 if nft else 0


# 1. what is already published
rows = {}  # sig -> [sig, t, masked wallet, skr, nft]
for f in glob.glob(os.path.join(OUT, '2*.json')):
    for r in json.load(open(f)):
        rows[r[0]] = r
before = len(rows)

# 2. new burns in the public log
log = get_json(f'{DB}/burnLog.json', timeout=300) or {}
cand = []
for w, v in log.items():
    for sig, r in (v or {}).items():
        if isinstance(r, dict) and r.get('state') == 'ok' and sig not in rows:
            cand.append((int(r.get('at') or 0), sig, w))
cand.sort()
cand = cand[:MAX_NEW]

# 3. verify each one on-chain
added, skipped = 0, 0
for _, sig, w in cand:
    c = onchain(sig)
    time.sleep(0.25)
    if not c or c[1] != w:
        skipped += 1
        continue
    t, _, skr, nft = c
    rows[sig] = [sig, t, mask(w), skr, nft]
    added += 1

if not added:
    print(f'nothing new ({len(cand)} in the log, {skipped} not verifiable yet)')
    raise SystemExit(0)

# 4. rewrite the files
L = sorted(rows.values(), key=lambda x: (x[1], x[0]))  # (time, sig): same order every day, no churn
by_month = collections.defaultdict(list)
day = collections.defaultdict(lambda: [0, 0.0])
wal = collections.defaultdict(lambda: [0, 0.0])
for s, t, mw, k, nft in L:
    d = time.strftime('%Y-%m-%d', time.gmtime(t))
    by_month[d[:7]].append([s, t, mw, k, nft])
    day[d][0] += 1; day[d][1] += k
    wal[mw][0] += 1; wal[mw][1] += k
for m, lst in by_month.items():
    lst.reverse()  # newest first
    json.dump(lst, open(os.path.join(OUT, f'{m}.json'), 'w'), separators=(',', ':'))
summary = {
    'updated': int(time.time()),
    'total': round(sum(x[3] for x in L), 2),
    'count': len(L),
    'wallets': len(wal),
    'first': time.strftime('%Y-%m-%d', time.gmtime(L[0][1])) if L else None,
    'days': [[d, v[0], round(v[1])] for d, v in sorted(day.items())],
    'months': [[m, len(lst), round(sum(x[3] for x in lst))] for m, lst in sorted(by_month.items())],
    'top': [[w, v[0], round(v[1])] for w, v in sorted(wal.items(), key=lambda x: -x[1][1])[:10]],
}
json.dump(summary, open(os.path.join(OUT, 'summary.json'), 'w'), separators=(',', ':'))
print(f'{before} -> {len(L)} burns (+{added}, {skipped} not verifiable yet), {summary["total"]:,.0f} SKR, {summary["wallets"]} wallets')

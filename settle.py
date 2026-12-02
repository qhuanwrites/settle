"""Settle — prediction markets that resolve themselves from Solana prices.

Every market is a plain JSON spec. Every resolution is a captured price with the
Solana slot it was read at, hashed and published, so anyone can re-check it.
"""

import datetime as dt
import hashlib
import json
import math
import os
import sys
import time
import urllib.request

JUP = "https://api.jup.ag/price/v3?ids="
CG = "https://api.coingecko.com/api/v3"
RPC = "https://api.mainnet-beta.solana.com"
UA = {"User-Agent": "settle-resolver/1.0"}


def rpc(method, params):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    req = urllib.request.Request(RPC, data=body, headers={
        "Content-Type": "application/json", "User-Agent": "settle-resolver/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


def slot_time(slot):
    """Ask the chain when that slot was produced, so the timestamp is not ours to invent."""
    if not slot:
        return None
    try:
        res = rpc("getBlockTime", [int(slot)])
        ts = res.get("result")
        if ts:
            return dt.datetime.fromtimestamp(ts, dt.timezone.utc).isoformat(timespec="seconds")
    except Exception:
        pass
    return None


def get_json(url, timeout=30, tries=3):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode())
        except Exception as e:
            last = e
            time.sleep(1.5 * (i + 1))
    raise last


def now_utc():
    return dt.datetime.now(dt.timezone.utc)


def parse_ts(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def head_slot():
    """The chain's own clock at capture time, independent of any price API."""
    try:
        return rpc("getSlot", [{"commitment": "confirmed"}]).get("result")
    except Exception:
        return None


def jup_prices(mints):
    """One call for every mint: live price plus the Solana slot it was computed at."""
    d = get_json(JUP + ",".join(mints))
    hs = head_slot()
    out = {}
    for mint in mints:
        row = d.get(mint) or {}
        if row.get("usdPrice"):
            out[mint] = {
                "source": "jupiter",
                "price": float(row["usdPrice"]),
                "slot": row.get("blockId"),
                "head_slot": hs,
                "captured_at": now_utc().isoformat(timespec="seconds"),
            }
    return out


def cg_prices(cg_ids):
    d = get_json(f"{CG}/simple/price?ids={','.join(cg_ids)}&vs_currencies=usd")
    return {k: {"source": "coingecko", "price": float(v["usd"])}
            for k, v in d.items() if v.get("usd")}


def realized_vol(cg_id, days=30):
    """Annualised realised volatility from daily closes; 0.9 if the API is unhappy."""
    try:
        d = get_json(f"{CG}/coins/{cg_id}/market_chart?vs_currency=usd&days={days}&interval=daily")
        px = [p[1] for p in d["prices"] if p[1]]
        if len(px) < 10:
            return 0.9
        rets = [math.log(px[i] / px[i - 1]) for i in range(1, len(px)) if px[i - 1] > 0]
        mean = sum(rets) / len(rets)
        var = sum((r - mean) ** 2 for r in rets) / max(1, len(rets) - 1)
        return max(0.15, min(3.0, math.sqrt(var) * math.sqrt(365)))
    except Exception:
        return 0.9


def norm_cdf(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def implied_prob(spot, strike, sigma, seconds_left, comparator=">="):
    """Probability the market closes in the money, from a lognormal model.

    This is the same shape a pm-AMM prices towards: the further spot is from the
    strike, and the less time is left, the closer the odds get to 0 or 1.
    """
    if seconds_left <= 0:
        return 1.0 if (spot >= strike if comparator == ">=" else spot <= strike) else 0.0
    t = seconds_left / (365 * 24 * 3600)
    if spot <= 0 or strike <= 0:
        return 0.5
    d = math.log(spot / strike) / (sigma * math.sqrt(t))
    p = norm_cdf(d)
    return p if comparator == ">=" else 1.0 - p


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


def sha(obj):
    return hashlib.sha256(canonical(obj)).hexdigest()


def resolve(market, cap, extra, strike):
    """Turn a captured price into an outcome plus the proof we publish."""
    price = cap["price"]
    thr = float(strike)
    op = market.get("comparator", ">=")
    yes = price >= thr if op == ">=" else price <= thr
    rule = (f"{market['asset']} {op} {thr:g} at {market['deadline']}")
    if market.get("reference") == "auto":
        rule = (f"{market['asset']} {op} its opening price {thr:g} at {market['deadline']}")
    proof = {
        "market": market["id"],
        "question": market["question"],
        "rule": rule,
        "outcome": "YES" if yes else "NO",
        "price": price,
        "threshold": thr,
        "sources": [cap] + extra,
        "resolved_at": now_utc().isoformat(timespec="seconds"),
        "chain_time": slot_time(cap.get("head_slot")),
        "quote_slot_time": slot_time(cap.get("slot")),
    }
    proof["digest"] = sha(proof)
    return proof


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "markets.json"), encoding="utf-8") as f:
        spec = json.load(f)
    state_path = os.path.join(here, "data", "state.json")
    state = {"markets": {}, "updated": None}
    if os.path.exists(state_path):
        with open(state_path, encoding="utf-8") as f:
            state = json.load(f)

    now = now_utc()
    vols = {}
    mints = sorted({m["jup_mint"] for m in spec["markets"]})
    cgids = sorted({m["cg_id"] for m in spec["markets"]})
    try:
        live = jup_prices(mints)
    except Exception as e:
        print("jupiter batch failed", type(e).__name__, str(e)[:100])
        live = {}
    try:
        cross = cg_prices(cgids)
    except Exception as e:
        print("coingecko batch failed", type(e).__name__, str(e)[:100])
        cross = {}

    for m in spec["markets"]:
        mid = m["id"]
        st = state["markets"].setdefault(mid, {"status": "open", "history": []})
        cap = live.get(m["jup_mint"])
        if not cap:
            print("no price", mid)
            continue
        extra = [cross[m["cg_id"]]] if m["cg_id"] in cross else []
        if m["cg_id"] not in vols:
            vols[m["cg_id"]] = realized_vol(m["cg_id"])
            time.sleep(1.2)
        deadline = parse_ts(m["deadline"])
        left = (deadline - now).total_seconds()
        if m.get("reference") == "auto":
            if st.get("ref_price") is None:
                st["ref_price"] = cap["price"]
                st["ref_slot"] = cap.get("slot")
                st["ref_at"] = now.isoformat(timespec="seconds")
            strike = float(st["ref_price"])
        else:
            strike = float(m["threshold"])
        st["strike"] = strike
        st["spot"] = cap["price"]
        st["slot"] = cap.get("slot")
        st["sigma"] = round(vols[m["cg_id"]], 3)
        st["prob"] = round(implied_prob(cap["price"], strike, st["sigma"], left,
                                        m.get("comparator", ">=")), 4)
        st["seconds_left"] = int(left)
        st["history"] = (st.get("history") or [])[-287:] + [
            {"t": now.isoformat(timespec="seconds"), "p": cap["price"], "q": st["prob"]}]
        if st["status"] == "open" and left <= 0:
            st["status"] = "resolved"
            st["proof"] = resolve(m, cap, extra, strike)
            print("RESOLVED", mid, st["proof"]["outcome"], cap["price"])
        print(f"{mid:28s} spot={cap['price']:<12.4f} p={st['prob']:.3f} left={int(left)}s")

    state["updated"] = now.isoformat(timespec="seconds")
    os.makedirs(os.path.dirname(state_path), exist_ok=True)
    with open(state_path, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=1)

    import render
    render.build(here, spec, state)
    print("ok", len(spec["markets"]), "markets")


if __name__ == "__main__":
    sys.exit(main())

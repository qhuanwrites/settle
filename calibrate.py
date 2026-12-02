"""Compare what the board implies with what the asset actually did.

For every open market we know three things: the spot price now, the strike, and how long is left.
From the model we get a probability. From history we can ask the same question the other way round:
out of every h-day window in the last six months, how often did this asset move at least this much?

The two numbers should be close. When they are not, one of them is wrong, and that is worth showing.
"""
import json
import os
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "longtail-agent"))

PRO = "https://pro-api.coingecko.com/api/v3"
CACHE = os.path.join(HERE, "data", "history.json")
CACHE_HOURS = 12


def key():
    try:
        import creds
        return creds.get("Coingecko/Hackathon/APIKey").strip()
    except Exception:
        return ""


def fetch_series(cg_id, k):
    url = f"{PRO}/coins/{cg_id}/market_chart?vs_currency=usd&days=180&interval=daily"
    r = urllib.request.Request(url, headers={
        "x-cg-pro-api-key": k, "accept": "application/json", "user-agent": "settle/1.0"})
    with urllib.request.urlopen(r, timeout=45) as resp:
        d = json.loads(resp.read().decode())
    return [p[1] for p in d.get("prices", []) if p[1]]


def load_history(ids, k):
    cache = {}
    if os.path.exists(CACHE):
        try:
            with open(CACHE, encoding="utf-8") as f:
                cache = json.load(f)
        except Exception:
            cache = {}
    fresh = time.time() - CACHE_HOURS * 3600
    out = {}
    for cid in ids:
        row = cache.get(cid)
        if row and row.get("at", 0) > fresh and len(row.get("px", [])) > 60:
            out[cid] = row["px"]
            continue
        try:
            px = fetch_series(cid, k)
            if len(px) > 60:
                out[cid] = px
                cache[cid] = {"at": time.time(), "px": px}
        except Exception as e:
            print("  history fail", cid, e, file=sys.stderr)
            if row:
                out[cid] = row["px"]
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    with open(CACHE, "w", encoding="utf-8") as f:
        json.dump(cache, f)
    return out


def empirical(px, horizon, need_ret):
    """Share of historical h-day windows that moved at least need_ret (signed)."""
    h = max(1, int(round(horizon)))
    if len(px) <= h + 5:
        return None, 0
    hits = tot = 0
    for i in range(len(px) - h):
        a, b = px[i], px[i + h]
        if not a:
            continue
        r = b / a - 1.0
        tot += 1
        if r >= need_ret:
            hits += 1
    return (hits / tot if tot else None), tot


def main():
    with open(os.path.join(HERE, "markets.json"), encoding="utf-8") as f:
        spec = json.load(f)
    with open(os.path.join(HERE, "data", "state.json"), encoding="utf-8") as f:
        state = json.load(f)
    st = state["markets"]
    k = key()

    open_markets = [m for m in spec["markets"] if st.get(m["id"], {}).get("status") != "resolved"]
    ids = sorted({m["cg_id"] for m in open_markets})
    hist = load_history(ids, k) if k else {}

    rows = []
    for m in open_markets:
        s = st.get(m["id"], {})
        spot, strike, prob = s.get("spot"), s.get("strike"), s.get("prob")
        if not spot or strike is None or prob is None:
            continue
        left_s = s.get("seconds_left", 0) or 0
        horizon = left_s / 86400.0
        if horizon < 0.05:
            continue
        need = (strike / spot) - 1.0
        if m.get("comparator", ">=") == "<=":
            need = -need
        emp, n = empirical(hist.get(m["cg_id"], []), horizon, need)
        rows.append({
            "id": m["id"], "asset": m["asset"], "question": m["question"],
            "horizon_days": round(horizon, 1),
            "need_pct": round(need * 100, 2),
            "model": round(prob * 100),
            "history": None if emp is None else round(emp * 100),
            "samples": n,
        })

    gaps = [abs(r["model"] - r["history"]) for r in rows if r["history"] is not None]
    out = {
        "generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "window_days": 180,
        "rows": rows,
        "mean_gap": round(sum(gaps) / len(gaps), 1) if gaps else None,
        "n": len(gaps),
    }
    with open(os.path.join(HERE, "data", "calibration.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(f"calibration: {len(rows)} markets, mean gap {out['mean_gap']} pts over {out['n']}")


if __name__ == "__main__":
    main()

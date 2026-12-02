"""Static site for Settle: market board, market pages, and the proof pages."""

import html
import json
import os

CSS = """
:root{--bg:#080c14;--card:#0f1626;--line:#1d2942;--ink:#e9f0fa;--dim:#8ea3c0;--yes:#3ddc97;--no:#ff6b81;--acc:#6aa8ff}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial,sans-serif}
.wrap{max-width:980px;margin:0 auto;padding:28px 20px 70px}
a{color:var(--acc);text-decoration:none}a:hover{text-decoration:underline}
header{display:flex;align-items:baseline;gap:14px;margin-bottom:6px}
h1{font-size:26px;margin:0;letter-spacing:-.02em}
.tag{color:var(--dim);font-size:14px}
.lead{color:var(--dim);margin:0 0 22px;max-width:640px}
.stats{display:flex;gap:26px;margin:0 0 22px;font-size:13px;color:var(--dim);flex-wrap:wrap}
.stats b{display:block;color:var(--ink);font-size:20px;font-weight:600}
.m{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 18px;margin-bottom:12px}
.m:hover{border-color:#2c3d5e}
.m .q{font-weight:600;margin:0 0 10px;font-size:16px}
.row{display:flex;gap:18px;align-items:center;flex-wrap:wrap;font-size:13px;color:var(--dim)}
.bar{flex:1;min-width:180px;height:8px;background:#16203a;border-radius:99px;overflow:hidden}
.bar i{display:block;height:100%;background:linear-gradient(90deg,#2f7cff,#3ddc97)}
.quote{display:flex;gap:8px;margin:0 0 14px}
.qy,.qn{border-radius:10px;padding:8px 14px;font-weight:700;font-size:15px;font-variant-numeric:tabular-nums}
.qy{background:#0f2e22;color:#5ce0a5;border:1px solid #1d5a3f}
.qn{background:#2e1219;color:#ff8f9c;border:1px solid #5a1d2a}
.steps{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px;margin:0 0 24px}
.step{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px}
.step b{display:block;font-size:13px;color:var(--acc);margin-bottom:4px}
.step span{color:var(--dim);font-size:13px}
.pct{font-variant-numeric:tabular-nums;font-weight:700;color:var(--ink);font-size:15px}
.pill{font-size:11px;font-weight:700;padding:2px 9px;border-radius:99px;letter-spacing:.04em}
.open{background:#12294a;color:#8fc0ff}.res{background:#123a2b;color:#5ce0a5}
.yes{color:var(--yes)}.no{color:var(--no)}
.big{font-size:44px;font-weight:700;letter-spacing:-.03em;margin:6px 0}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin:18px 0}
.kv{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 14px}
.kv span{display:block;color:var(--dim);font-size:12px;margin-bottom:4px}
.kv b{font-size:16px;font-variant-numeric:tabular-nums}
.proof{background:#0b1a14;border:1px solid #1d4a35;border-radius:14px;padding:16px 18px;margin-top:18px}
.proof h3{margin:0 0 10px;font-size:15px;color:#7ef0b6}
code,.mono{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:12.5px;word-break:break-all}
pre{background:#060a12;border:1px solid var(--line);border-radius:10px;padding:12px;overflow:auto;margin:10px 0 0}
.foot{margin-top:34px;color:#5d6f8c;font-size:12.5px;border-top:1px solid var(--line);padding-top:16px}
"""


def money(v):
    if v is None:
        return "—"
    if v >= 1000:
        return f"${v:,.2f}"
    if v >= 1:
        return f"${v:.4f}".rstrip("0").rstrip(".")
    return f"${v:.8f}".rstrip("0").rstrip(".")


def left(sec):
    if sec <= 0:
        return "closed"
    d, r = divmod(int(sec), 86400)
    h, r = divmod(r, 3600)
    m = r // 60
    if d:
        return f"{d}d {h}h"
    if h:
        return f"{h}h {m}m"
    return f"{m}m"


def spark(hist, w=560, h=90):
    pts = [x["p"] for x in hist if x.get("p")]
    if len(pts) < 2:
        return ""
    lo, hi = min(pts), max(pts)
    rng = (hi - lo) or (hi * 0.01 or 1)
    step = w / (len(pts) - 1)
    d = " ".join(f"{i*step:.1f},{h - (p-lo)/rng*(h-8) - 4:.1f}" for i, p in enumerate(pts))
    return (f'<svg viewBox="0 0 {w} {h}" width="100%" height="{h}" preserveAspectRatio="none">'
            f'<polyline fill="none" stroke="#6aa8ff" stroke-width="2" points="{d}"/></svg>')


LIVE_JS = """
<script>
(function(){
  var cards=[].slice.call(document.querySelectorAll('[data-mint]'));
  if(!cards.length) return;
  var mints=[]; cards.forEach(function(c){ if(mints.indexOf(c.dataset.mint)<0) mints.push(c.dataset.mint); });
  function erf(x){
    var s=x<0?-1:1; x=Math.abs(x);
    var t=1/(1+0.3275911*x);
    var y=1-(((((1.061405429*t-1.453152027)*t)+1.421413741)*t-0.284496736)*t+0.254829592)*t*Math.exp(-x*x);
    return s*y;
  }
  function ncdf(x){ return 0.5*(1+erf(x/Math.SQRT2)); }
  function prob(S,K,sig,sec,op){
    if(sec<=0){ return (op==='>=' ? S>=K : S<=K) ? 1 : 0; }
    var t=sec/(365*24*3600);
    if(S<=0||K<=0) return 0.5;
    var p=ncdf(Math.log(S/K)/(sig*Math.sqrt(t)));
    return op==='>=' ? p : 1-p;
  }
  function left(sec){
    if(sec<=0) return 'closed';
    var d=Math.floor(sec/86400), h=Math.floor(sec%86400/3600), m=Math.floor(sec%3600/60);
    if(d) return d+'d '+h+'h'; if(h) return h+'h '+m+'m'; return m+'m';
  }
  function money(v){
    if(v>=1000) return '$'+v.toLocaleString(undefined,{maximumFractionDigits:2,minimumFractionDigits:2});
    if(v>=1) return '$'+v.toFixed(4).replace(/0+$/,'').replace(/\\.$/,'');
    return '$'+v.toFixed(8).replace(/0+$/,'');
  }
  fetch('https://api.jup.ag/price/v3?ids='+mints.join(','))
    .then(function(r){ return r.json(); })
    .then(function(d){
      var now=Date.now();
      cards.forEach(function(c){
        var row=d[c.dataset.mint]; if(!row||!row.usdPrice) return;
        var S=row.usdPrice, K=parseFloat(c.dataset.strike);
        var sig=parseFloat(c.dataset.sigma||'0.9');
        var sec=(new Date(c.dataset.deadline).getTime()-now)/1000;
        var pct=Math.round(prob(S,K,sig,sec,c.dataset.op||'>=')*100);
        function set(role,val){ var e=c.querySelector('[data-role="'+role+'"]'); if(e) e.textContent=val; }
        set('pct',pct+'%'); set('yes','YES '+pct+'¢'); set('no','NO '+(100-pct)+'¢');
        set('spot','spot '+money(S)); set('left',left(sec));
        var b=c.querySelector('[data-role="bar"]'); if(b) b.style.width=pct+'%';
      });
      [].forEach.call(document.querySelectorAll('[data-live]'),function(e){
        e.textContent='live · '+new Date().toISOString().slice(11,16)+' UTC';
      });
    })
    .catch(function(){});
})();
</script>
"""


def page(title, body):
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)}</title>
<meta name="description" content="Prediction markets on Solana prices that resolve themselves, with a proof anyone can check.">
<style>{CSS}</style></head><body><div class="wrap">{body}
<p class="foot">Settle · prices from Jupiter's on-chain aggregator, cross-checked against Coingecko.
Odds are a lognormal model estimate, not a tradable quote. Every resolution is hashed and published.</p>
</div>{LIVE_JS}</body></html>"""


def calib_body(cal):
    rows = sorted(cal.get("rows", []), key=lambda r: -abs((r["model"] or 0) - (r["history"] or 0)))
    trs = []
    for r in rows:
        h = r.get("history")
        gap = None if h is None else r["model"] - h
        cls = "yes" if (gap is not None and gap > 0) else "no"
        gtxt = "—" if gap is None else f'<b class="{cls}">{gap:+d}</b>'
        trs.append(f"""<tr><td><a href="./m/{r['id']}.html">{html.escape(r['question'])}</a></td>
<td class="num">{r['horizon_days']:g}d</td><td class="num">{r['need_pct']:+.2f}%</td>
<td class="num"><b>{r['model']}%</b></td><td class="num">{'—' if h is None else str(h) + '%'}</td>
<td class="num">{gtxt}</td><td class="num tag">{r['samples']}</td></tr>""")
    gap = cal.get("mean_gap")
    return f"""<p><a href="./">← all markets</a></p>
<h1 style="font-size:22px;margin:10px 0 6px">Model vs history</h1>
<p class="lead">Every market on the board carries a model probability. History can answer the same question
the other way round: over the last {cal.get('window_days', 180)} days, how often did this asset actually move
at least this much in this many days? If the two numbers disagree, one of them is wrong — and that is worth
publishing rather than hiding.</p>
<div class="stats"><div><b>{cal.get('n', 0)}</b>markets compared</div>
<div><b>{gap if gap is not None else '—'} pts</b>mean gap</div>
<div><b>{cal.get('window_days', 180)}d</b>history window</div>
<div><b>{html.escape(str(cal.get('generated', '—'))[11:16])} UTC</b>computed</div></div>
<div class="m" style="overflow-x:auto">
<style>.num{{text-align:right;font-variant-numeric:tabular-nums}}</style>
<table style="width:100%;border-collapse:collapse;font-size:13px">
<thead><tr style="text-align:left;color:#8fa3bf">
<th style="padding:6px 8px">Market</th><th class="num">Left</th><th class="num">Move needed</th>
<th class="num">Model</th><th class="num">History</th><th class="num">Gap</th><th class="num">Windows</th></tr></thead>
<tbody>{''.join(trs)}</tbody></table></div>
<p class="tag">History is the share of overlapping windows in the last {cal.get('window_days', 180)} daily
closes of the same asset (Coingecko) in which the price moved at least as far as the strike requires. The model
is drift-free: it assumes returns are symmetric around zero. When an asset has been trending, the model will
sit above history on the upside and below it on the downside — that gap is the model's blind spot, not a bug
we are hiding. Windows overlap, so the counts are not independent samples.</p>"""


def build(here, spec, state):
    out = os.path.join(here, "web")
    os.makedirs(os.path.join(out, "m"), exist_ok=True)
    markets = spec["markets"]
    st = state["markets"]
    resolved = [m for m in markets if st.get(m["id"], {}).get("status") == "resolved"]

    cards = []
    for m in markets:
        s = st.get(m["id"], {})
        strike_v = s.get("strike") if s.get("strike") is not None else m.get("threshold", 0)
        p = s.get("prob")
        pct = 0 if p is None else round(p * 100)
        done = s.get("status") == "resolved"
        pill = '<span class="pill res">RESOLVED</span>' if done else '<span class="pill open">OPEN</span>'
        outcome = ""
        if done:
            o = s["proof"]["outcome"]
            outcome = f' <b class="{"yes" if o=="YES" else "no"}">{o}</b>'
        cards.append(f"""<div class="m" data-mint="{m['jup_mint']}" data-strike="{strike_v}" data-op="{m.get('comparator','>=')}" data-deadline="{m['deadline']}" data-sigma="{s.get('sigma',0.9)}"><p class="q"><a href="./m/{m['id']}.html">{html.escape(m['question'])}</a></p>
<div class="row">{pill}{outcome}<span class="pct" data-role="pct">{pct}%</span>
<div class="bar"><i data-role="bar" style="width:{pct}%"></i></div>
<span data-role="spot">spot {money(s.get('spot'))}</span><span>{'open' if m.get('reference')=='auto' else 'strike'} {money(strike_v)}</span>
<span data-role="left">{left(s.get('seconds_left', 0))}</span></div></div>""")

    body = f"""<header><h1>Settle</h1><span class="tag">prediction markets that resolve themselves</span>
<span style="margin-left:auto"><a href="./calibration.html">Model vs history →</a> &nbsp; <a href="./create.html">Create a market →</a></span></header>
<p class="lead">Every market here is a JSON rule about a Solana price. When the clock runs out, the resolver
reads the price at that moment, records the Solana slot it came from, hashes the record and publishes it.
No committee, no discretion, no "trust us".</p>
<div class="steps">
<div class="step"><b>1 · the rule is public first</b><span>Strike, comparator, deadline and price source are fixed before the market opens.</span></div>
<div class="step"><b>2 · the price comes with a slot</b><span>Jupiter's on-chain aggregator returns the Solana slot the quote was computed at, cross-checked against a second source.</span></div>
<div class="step"><b>3 · the record is hashed</b><span>The resolution record is published with its SHA-256 digest, so anyone can prove it was not edited afterwards.</span></div>
</div>
<div class="stats"><div><b>{len(markets)}</b>markets</div><div><b>{len(resolved)}</b>resolved</div>
<div><b>{state.get('updated','—')[11:16]} UTC</b>last update</div>
<div><b data-live>live</b>prices</div></div>
{''.join(cards)}"""
    with open(os.path.join(out, "index.html"), "w", encoding="utf-8") as f:
        f.write(page("Settle — prediction markets that resolve themselves", body))

    for m in markets:
        s = st.get(m["id"], {})
        strike_v = s.get("strike") if s.get("strike") is not None else m.get("threshold", 0)
        p = s.get("prob")
        pct = 0 if p is None else round(p * 100)
        done = s.get("status") == "resolved"
        proof = ""
        if done:
            pr = s["proof"]
            src = "\n".join(json.dumps(x, indent=1) for x in pr["sources"])
            body_only = {k: v for k, v in pr.items() if k != "digest"}
            os.makedirs(os.path.join(out, "proofs"), exist_ok=True)
            with open(os.path.join(out, "proofs", m["id"] + ".json"), "w", encoding="utf-8") as pf:
                json.dump(body_only, pf, ensure_ascii=False, indent=1, sort_keys=True)
            proof = f"""<div class="proof"><h3>Resolution proof</h3>
<p class="big {'yes' if pr['outcome']=='YES' else 'no'}">{pr['outcome']}</p>
<p>Rule: <code>{html.escape(pr['rule'])}</code></p>
<p>Captured price: <b>{money(pr['price'])}</b> · read at {html.escape(pr['resolved_at'])}</p>
<p class="tag">Chain head at that moment: slot <b>{pr['sources'][0].get('head_slot') or '—'}</b>
({html.escape(str(pr.get('chain_time') or '—'))}). The Jupiter quote itself was computed at slot
<b>{pr['sources'][0].get('slot')}</b> ({html.escape(str(pr.get('quote_slot_time') or '—'))}) — both timestamps come from the chain, not from this server.</p>
<p>Digest <code>{pr['digest']}</code></p>
<pre>{html.escape(src)}</pre>
<p style="margin-top:10px">Check it yourself — the record is published as
<a href="../proofs/{m['id']}.json">proofs/{m['id']}.json</a>:</p>
<pre>python -c "import json,hashlib;d=json.load(open('{m['id']}.json'));print(hashlib.sha256(json.dumps(d,sort_keys=True,separators=(',',':')).encode()).hexdigest())"</pre>
<p style="margin-top:10px">That prints the digest above. Change one digit of the record and it does not.</p></div>"""
        ref_note = ""
        if m.get("reference") == "auto":
            ref_note = (" The strike is the price captured when this market opened ("
                        + html.escape(str(s.get("ref_at"))) + ", slot "
                        + html.escape(str(s.get("ref_slot")))
                        + "), so the rule could not be moved after the fact.")
        body = f"""<div data-mint="{m['jup_mint']}" data-strike="{strike_v}" data-op="{m.get('comparator','>=')}" data-deadline="{m['deadline']}" data-sigma="{s.get('sigma',0.9)}">
<p><a href="../">← all markets</a></p>
<h1 style="font-size:22px;margin:10px 0 4px">{html.escape(m['question'])}</h1>
<p class="tag">{'RESOLVED' if done else 'OPEN'} · closes {html.escape(m['deadline'])}</p>
<p class="big" data-role="pct">{pct}%</p>
<p class="tag">model-implied probability of YES</p>
<div class="quote"><div class="qy" data-role="yes">YES {pct}¢</div><div class="qn" data-role="no">NO {100-pct}¢</div></div>
{spark(s.get('history') or [])}
<p class="tag" style="margin-top:-6px">probability, tick by tick — the board refreshes every 10 minutes</p>
<div class="grid">
<div class="kv"><span>Spot</span><b data-role="spot">{money(s.get('spot'))}</b></div>
<div class="kv"><span>{'Opening price' if m.get('reference')=='auto' else 'Strike'}</span><b>{money(strike_v)}</b></div>
<div class="kv"><span>Time left</span><b data-role="left">{left(s.get('seconds_left', 0))}</b></div>
<div class="kv"><span>Vol (30d, annualised)</span><b>{s.get('sigma','—')}</b></div>
</div>
<p class="tag">Resolution rule: <code>{html.escape(m['asset'])} {m.get('comparator','>=')} {strike_v:g}</code>
at <code>{html.escape(m['deadline'])}</code>, read from the Jupiter on-chain price for
<code>{html.escape(m['jup_mint'])}</code> and cross-checked against Coingecko.{ref_note}</p>
{proof}</div>"""
        with open(os.path.join(out, "m", m["id"] + ".html"), "w", encoding="utf-8") as f:
            f.write(page(m["question"], body))

    with open(os.path.join(out, "state.json"), "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=1)

    with open(os.path.join(out, "create.html"), "w", encoding="utf-8") as f:
        f.write(page("Create a market — Settle", CREATE))

    cal_path = os.path.join(here, "data", "calibration.json")
    if os.path.exists(cal_path):
        with open(cal_path, encoding="utf-8") as f:
            cal = json.load(f)
        with open(os.path.join(out, "calibration.html"), "w", encoding="utf-8") as f:
            f.write(page("Settle — model vs history", calib_body(cal)))


CREATE = """
<p><a href="./">← all markets</a></p>
<h1 style="font-size:22px;margin:10px 0 6px">Create a market</h1>
<p class="lead">Pick an asset, a strike and a deadline. You get the exact JSON rule the resolver will follow —
paste it into <code>markets.json</code> in a pull request, and the market goes live on the next tick.</p>
<div class="m">
<div class="grid" style="margin-top:0">
<div class="kv"><span>Asset</span>
<select id="asset" style="width:100%;background:#0b1220;color:#e9f0fa;border:1px solid #1d2942;border-radius:8px;padding:8px">
<option value="SOL|So11111111111111111111111111111111111111112|solana">SOL</option>
<option value="JUP|JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN|jupiter-exchange-solana">JUP</option>
<option value="JTO|jtojtomepa8beP8AuQc6eXt5FriJwfFMwQx2v2f9mCL|jito-governance-token">JTO</option>
<option value="PYTH|HZ1JovNiVvGrGNiiYvEozEVgZ58xaU3RKwX8eACQBCt3|pyth-network">PYTH</option>
<option value="WIF|EKpQGSJtjMFqKZ9KQanSqYXRcF8fBopzLHYxdM65zcjm|dogwifcoin">WIF</option>
<option value="BONK|DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263|bonk">BONK</option>
</select></div>
<div class="kv"><span>Condition</span>
<select id="op" style="width:100%;background:#0b1220;color:#e9f0fa;border:1px solid #1d2942;border-radius:8px;padding:8px">
<option value="&gt;=">at or above</option><option value="&lt;=">at or below</option></select></div>
<div class="kv"><span>Strike (USD)</span>
<input id="strike" value="75" style="width:100%;background:#0b1220;color:#e9f0fa;border:1px solid #1d2942;border-radius:8px;padding:8px"></div>
<div class="kv"><span>Deadline (UTC)</span>
<input id="deadline" value="2026-12-24T00:00:00Z" style="width:100%;background:#0b1220;color:#e9f0fa;border:1px solid #1d2942;border-radius:8px;padding:8px"></div>
</div>
<pre id="out" style="margin-top:4px"></pre>
<p style="margin-top:14px"><a id="pr" href="#" target="_blank" rel="noopener">Open a pull request with this rule →</a></p>
</div>
<script>
const $=id=>document.getElementById(id);
function build(){
  const [sym,mint,cg]=$('asset').value.split('|');
  const op=$('op').value, strike=parseFloat($('strike').value||'0');
  const dl=$('deadline').value.trim();
  const id=(sym+'-'+String(strike).replace('.','')+'-'+dl.slice(5,10).replace('-','')).toLowerCase();
  const q='Will '+sym+' be at or '+(op==='>='?'above':'below')+' $'+strike+' at '+dl.replace('T',' ').replace(':00Z','')+' UTC?';
  const rule={id,question:q,asset:sym,jup_mint:mint,cg_id:cg,comparator:op,threshold:strike,deadline:dl};
  const txt=JSON.stringify(rule,null,1);
  $('out').textContent=txt;
  const body=encodeURIComponent('New market:\\n\\n```json\\n'+txt+'\\n```\\n');
  $('pr').href='https://github.com/qhuanwrites/settle/issues/new?title='+encodeURIComponent('Market: '+id)+'&body='+body;
}
['asset','op','strike','deadline'].forEach(i=>$(i).addEventListener('input',build));
build();
</script>
"""

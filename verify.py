"""Re-hash every published resolution and check it against the digest we published.

If a single character of a resolution record was edited after the fact, this fails.
"""

import hashlib
import json
import os
import sys

here = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(here, "data", "state.json"), encoding="utf-8") as f:
    state = json.load(f)

bad = 0
checked = 0
for mid, m in sorted(state.get("markets", {}).items()):
    proof = m.get("proof")
    if not proof:
        continue
    checked += 1
    body = {k: v for k, v in proof.items() if k != "digest"}
    h = hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    ok = h == proof.get("digest")
    bad += 0 if ok else 1
    print(("OK   " if ok else "BAD  ") + f"{mid:24s} {proof.get('outcome'):3s} {h[:16]}")

print(f"{checked} resolutions checked, {bad} bad")
sys.exit(1 if bad else 0)

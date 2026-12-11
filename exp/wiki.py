"""Fetch each game's Wikipedia 'Gameplay' section, then embed it."""
import json, re, time, requests, numpy as np
UA = {"User-Agent": "game-shelf/1.0 (personal library site; similarity experiment)"}
T = json.load(open("exp/wiki_targets.json"))
s = requests.Session(); s.headers.update(UA)
def get(url, **kw):
    for a in range(8):
        r = s.get(url, timeout=90, **kw)
        if r.status_code in (429, 503):
            print("rate limited", url[:40], r.headers.get("Retry-After"), flush=True); time.sleep(min(60, int(r.headers.get("Retry-After", "0") or 0) or 10 * (a + 1))); continue
        r.raise_for_status(); return r
    r.raise_for_status()
# 1) Wikidata: IGDB slug -> English Wikipedia article
art = {}
slugs = [t["slug"] for t in T if t["slug"]]
for i in range(0, len(slugs), 40):
    vals = " ".join('"%s"' % x for x in slugs[i:i+40])
    q = f'SELECT ?igdb ?article WHERE {{ VALUES ?igdb {{ {vals} }} ?item wdt:P5794 ?igdb . ?article schema:about ?item ; schema:isPartOf <https://en.wikipedia.org/> . }}'
    r = get("https://query.wikidata.org/sparql", params={"query": q, "format": "json"})
    for b in r.json()["results"]["bindings"]:
        art[b["igdb"]["value"]] = requests.utils.unquote(b["article"]["value"].rsplit("/", 1)[1]).replace("_", " ")
    time.sleep(6); print("wikidata batch", i, len(art), flush=True)
# 2) fallback: search
for t in T:
    if t["slug"] in art: continue
    r = get("https://en.wikipedia.org/w/api.php", params={"action": "query", "list": "search", "srsearch": f'{t["title"]} video game', "srlimit": 1, "format": "json"})
    hits = r.json().get("query", {}).get("search", [])
    if hits: art[t["slug"]] = hits[0]["title"]; t["via"] = "search"
    time.sleep(0.2)
# 3) wikitext in batches of 50 pages (far fewer requests), Gameplay section -> plain text
import mwparserfromhell
HEAD = re.compile(r"^(==+)\s*(.+?)\s*==+\s*$", re.M)
want = {t["title"]: art[t["slug"]] for t in T if t["slug"] in art}
titles = sorted(set(want.values())); wt = {}
for i in range(0, len(titles), 50):
    r = get("https://en.wikipedia.org/w/api.php", params={"action": "query", "prop": "revisions", "rvprop": "content", "rvslots": "main",
            "redirects": 1, "titles": "|".join(titles[i:i+50]), "format": "json", "formatversion": 2})
    q = r.json()["query"]; red = {x["from"]: x["to"] for x in q.get("redirects", []) + q.get("normalized", [])}
    got = {p["title"]: p["revisions"][0]["slots"]["main"]["content"] for p in q["pages"] if p.get("revisions")}
    for t in titles[i:i+50]:
        tt = red.get(red.get(t, t), red.get(t, t))
        if tt in got: wt[t] = got[tt]
    print("wikitext", len(wt), flush=True); time.sleep(3)
def plain(x): return re.sub(r"\n{2,}", "\n", mwparserfromhell.parse(x).strip_code()).strip()
out = {}
for title, a in want.items():
    txt = wt.get(a, "")
    heads = list(HEAD.finditer(txt)); sec = ""
    for k, h in enumerate(heads):
        if len(h.group(1)) == 2 and re.search(r"gameplay|game mechanics|mechanics", h.group(2), re.I):
            end = next((x.start() for x in heads[k+1:] if len(x.group(1)) == 2), len(txt))
            sec = plain(HEAD.sub("", txt[h.end():end])); break
    lead = plain(txt[:heads[0].start()] if heads else txt)
    out[title] = {"article": a, "via": "search" if any(t.get("via") for t in T if t["title"] == title) else "wikidata", "gameplay": sec, "lead": lead}
json.dump(out, open("exp/wiki.json", "w"), ensure_ascii=False)
print(len(T), "games;", len(out), "articles;", sum(1 for v in out.values() if v["gameplay"]), "with a Gameplay section")
# 4) embed (first ~2000 characters of the Gameplay section; fall back to the lead paragraph)
from sentence_transformers import SentenceTransformer
keys = list(out); emb = {}
for v, f in (("G", lambda o: o["gameplay"]), ("GL", lambda o: o["gameplay"] or o["lead"])):
    texts = [f(out[k])[:2000] for k in keys]
    for m in ["BAAI/bge-base-en-v1.5", "BAAI/bge-large-en-v1.5"]:
        print("embedding", m, v, flush=True)
        emb[m.split("/")[1] + "|" + v] = SentenceTransformer(m).encode(texts, normalize_embeddings=True, batch_size=32, show_progress_bar=False)
np.savez_compressed("exp/wiki_emb.npz", keys=np.array(keys), **emb)

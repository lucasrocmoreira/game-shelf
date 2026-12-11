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
# 3) plain text, Gameplay section
HEAD = re.compile(r"^(==+)\s*(.+?)\s*==+\s*$", re.M)
out = {}
for t in T:
    a = art.get(t["slug"])
    if not a: continue
    r = get("https://en.wikipedia.org/w/api.php", params={"action": "query", "prop": "extracts", "explaintext": 1, "redirects": 1, "titles": a, "format": "json"})
    pages = r.json()["query"]["pages"]; txt = next(iter(pages.values())).get("extract", "") or ""
    heads = list(HEAD.finditer(txt)); sec = ""
    for k, h in enumerate(heads):
        if len(h.group(1)) == 2 and re.search(r"gameplay|game mechanics|mechanics", h.group(2), re.I):
            end = next((x.start() for x in heads[k+1:] if len(x.group(1)) == 2), len(txt))
            sec = HEAD.sub("", txt[h.end():end]).strip(); break
    lead = txt[:heads[0].start()].strip() if heads else txt.strip()
    if len(out) % 50 == 0: print("articles", len(out), flush=True)
    out[t["title"]] = {"article": a, "via": t.get("via", "wikidata"), "gameplay": sec, "lead": lead}
    time.sleep(0.2)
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

"""Each game's Wikipedia "Gameplay" section, for the similarity blend.

Synopses describe plot; this describes how a game plays (stealth, cover shooting, squad orders...).
In testing it improved same-subgenre matching in every genre family, on top of everything else.

Matching a game to its article:
1. Wikidata's IGDB link (exact), queried in batches.
2. Otherwise a strict Wikipedia search: edition words are dropped ("Director's Cut", "Remastered"...)
   and a result is accepted only if its title matches the game's (ignoring "(video game)"-style
   suffixes) and isn't a soundtrack, film, novel or series page.
Articles are then read in batches of 50 (Wikipedia throttles GitHub's servers hard otherwise).

Cached in cache/wikipedia.json; games are re-checked every RECHECK_DAYS, and a run stops after
TIME_BUDGET seconds, carrying on next time.
"""
import re
import time
from urllib.parse import unquote

from .util import days_since, log, now_iso, session

RECHECK_DAYS = 90
TIME_BUDGET = 25 * 60
MAX_SEARCHES = 150
MAX_CHARS = 2000
UA = {"User-Agent": "game-shelf/1.0 (personal game library site)"}
API = "https://en.wikipedia.org/w/api.php"
EDITION = re.compile(
    r"\s*[-:–]?\s*\b(director'?s cut|definitive edition|game of the year edition|goty edition|complete edition|"
    r"complete collection|gold edition|legacy edition|ultimate edition|enhanced edition|special edition|console edition|"
    r"deluxe edition|remastered|remaster|hd remaster|hd|the final cut|anniversary edition|royal)\b.*$", re.I)
BAD = re.compile(r"soundtrack|\(film\)|film\)|novel|\(series\)|franchise|\(TV series\)|comic|disambiguation", re.I)
HEAD = re.compile(r"^(==+)\s*(.+?)\s*==+\s*$", re.M)


def _get(url, params, started):
    for attempt in range(6):
        if time.time() - started > TIME_BUDGET:
            raise TimeoutError
        r = session.get(url, params=params, headers=UA, timeout=90)
        if r.status_code in (429, 503):
            time.sleep(min(60, int(r.headers.get("Retry-After") or 0) or 10 * (attempt + 1)))
            continue
        r.raise_for_status()
        return r
    r.raise_for_status()


def _norm(t):
    t = re.sub(r"\s*\([^)]*\)", "", t or "")
    return re.sub(r"[^a-z0-9]", "", t.lower().replace("&", "and"))


def _plain(wikitext):
    import mwparserfromhell
    return re.sub(r"\n{2,}", "\n", mwparserfromhell.parse(wikitext).strip_code()).strip()


def _gameplay(wikitext):
    heads = list(HEAD.finditer(wikitext))
    for k, h in enumerate(heads):
        if len(h.group(1)) == 2 and re.search(r"gameplay|game ?mechanics|mechanics", h.group(2), re.I):
            end = next((x.start() for x in heads[k + 1:] if len(x.group(1)) == 2), len(wikitext))
            return _plain(HEAD.sub("", wikitext[h.end():end]))[:MAX_CHARS]
    return ""


def refresh(games, cache):
    """games: [{key, slug, title}]. Updates cache {key: {article, via, gameplay, checked}} in place."""
    started = time.time()
    todo = [g for g in games if not (cache.get(g["key"]) and days_since(cache[g["key"]].get("checked")) < RECHECK_DAYS)]
    if not todo:
        return
    found = {}
    try:
        # 1) Wikidata: IGDB slug -> English article
        by_slug = {g["slug"]: g["key"] for g in todo if g.get("slug")}
        slugs = list(by_slug)
        for i in range(0, len(slugs), 40):
            vals = " ".join('"%s"' % s.replace('"', "") for s in slugs[i:i + 40])
            q = ("SELECT ?igdb ?article WHERE { VALUES ?igdb { %s } ?item wdt:P5794 ?igdb . "
                 "?article schema:about ?item ; schema:isPartOf <https://en.wikipedia.org/> . }" % vals)
            r = _get("https://query.wikidata.org/sparql", {"query": q, "format": "json"}, started)
            for b in r.json()["results"]["bindings"]:
                found[by_slug[b["igdb"]["value"]]] = (unquote(b["article"]["value"].rsplit("/", 1)[1]).replace("_", " "), "wikidata")
            time.sleep(5)
        # 2) strict search for the rest
        searches = 0
        for g in todo:
            if g["key"] in found or searches >= MAX_SEARCHES:
                continue
            searches += 1
            clean = EDITION.sub("", g["title"]).strip() or g["title"]
            r = _get(API, {"action": "query", "list": "search", "srsearch": f"{clean} video game", "srlimit": 3, "format": "json"}, started)
            for hit in r.json().get("query", {}).get("search", []):
                if not BAD.search(hit["title"]) and _norm(hit["title"]) in (_norm(clean), _norm(g["title"])):
                    found[g["key"]] = (hit["title"], "search")
                    break
            else:
                cache[g["key"]] = {"article": None, "checked": now_iso()}
            time.sleep(1)
        # 3) read the articles, 50 at a time
        titles = sorted({a for a, _ in found.values()})
        text = {}
        for i in range(0, len(titles), 50):
            r = _get(API, {"action": "query", "prop": "revisions", "rvprop": "content", "rvslots": "main", "redirects": 1,
                           "titles": "|".join(titles[i:i + 50]), "format": "json", "formatversion": 2}, started)
            q = r.json()["query"]
            alias = {x["from"]: x["to"] for x in q.get("normalized", []) + q.get("redirects", [])}
            pages = {p["title"]: p["revisions"][0]["slots"]["main"]["content"] for p in q["pages"] if p.get("revisions")}
            for t in titles[i:i + 50]:
                t2 = alias.get(alias.get(t, t), alias.get(t, t))
                if t2 in pages:
                    text[t] = pages[t2]
            time.sleep(3)
    except TimeoutError:
        log("wikipedia: time budget reached; the rest continues next run")
    for key, (article, via) in found.items():
        if article in text:
            cache[key] = {"article": article, "via": via, "gameplay": _gameplay(text[article]), "checked": now_iso()}
    log(f"wikipedia: {len(todo)} to check, {len(found)} articles found, {sum(1 for k in found if (cache.get(k) or {}).get('gameplay'))} with a Gameplay section")

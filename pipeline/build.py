"""Daily build: fetch libraries, match to IGDB, refresh scores, write site/data.json.

Run locally:  python -m pipeline.build
Environment:  STEAM_API_KEY, STEAM_ID, PSN_NPSSO, IGDB_CLIENT_ID, IGDB_CLIENT_SECRET,
              GMAIL_ADDRESS, GMAIL_APP_PASSWORD, OPENCRITIC_RAPIDAPI_KEY (all optional),
              plus the tuning knobs below.
"""
import json
import datetime as dt
import os
import sys
import traceback

import yaml

from . import edits, franchises, hltb, nso, psplus, scores, sources, titles, wikidata, wikipedia, rating, similarity
from .igdb import IGDB, genres_of, metadata_of
from .util import CACHE_DIR, CONFIG_DIR, SITE_DIR, days_since, load_json, log, now_iso, save_json

MATCHER_VERSION = 4          # bump to re-match games with an improved matcher (high-confidence ones are kept)
METACRITIC_VERSION = 3       # bump to re-check every Metacritic score
SCORE_REFRESH_DAYS = int(os.environ.get("SCORE_REFRESH_DAYS", "30"))
MAX_SCORE_LOOKUPS = int(os.environ.get("MAX_SCORE_LOOKUPS", "250"))
MAX_RECHECKS = int(os.environ.get("MAX_RECHECKS", "200"))
UNMATCHED_RETRY_DAYS = 3
OPENCRITIC_REFRESH_DAYS = 60
OPENCRITIC_MAX_REQUESTS = int(os.environ.get("OPENCRITIC_MAX_REQUESTS", "150"))
OPENCRITIC_MAX_SEARCHES = int(os.environ.get("OPENCRITIC_MAX_SEARCHES", "20"))


def env(name):
    v = os.environ.get(name, "").strip()
    return v or None


def load_overrides(ed):
    path = CONFIG_DIR / "overrides.yml"
    data = (yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else None) or {}
    igdb_fix = {edits.source_key(k): v for k, v in (data.get("igdb") or {}).items()}
    igdb_fix.update(ed["match"])  # fixes made in the app win
    # Same title, different game per console (e.g. NES vs Game Boy Tetris): {platform: {title: slug}}
    by_plat = {
        (plat, edits.source_key(t)): slug
        for plat, fixes in (data.get("igdb_by_platform") or {}).items()
        for t, slug in (fixes or {}).items()
    }
    from . import igdb as _igdb
    _igdb.FRANCHISE_REMOVE.clear()
    for k, names in (data.get("franchise_remove") or {}).items():
        _igdb.FRANCHISE_REMOVE[int(str(k).split(":")[-1])] = set(names or [])
    return {
        "igdb_by_platform": by_plat,
        "exclude": {edits.source_key(t) for t in data.get("exclude") or []},
        "igdb": igdb_fix,
        "metacritic": {edits.source_key(k): v for k, v in (data.get("metacritic") or {}).items()},
        "title": {edits.source_key(k): v for k, v in (data.get("rename") or {}).items()},
        "title_by_key": {k: v for k, v in (data.get("rename") or {}).items() if str(k).startswith("igdb:")},
    }


# ---------------------------------------------------------------- step 1: libraries
def fetch_libraries(status):
    snapshot = load_json(CACHE_DIR / "library_snapshot.json", {})
    jobs = {
        "steam": (
            lambda: sources.fetch_steam(env("STEAM_API_KEY"), env("STEAM_ID")),
            env("STEAM_API_KEY") and env("STEAM_ID"),
        ),
        "playstation": (lambda: sources.fetch_psn(env("PSN_NPSSO")), env("PSN_NPSSO")),
        "nintendo_eshop": (
            lambda: sources.load_nintendo_receipts(env("GMAIL_ADDRESS"), env("GMAIL_APP_PASSWORD")),
            env("GMAIL_ADDRESS") and env("GMAIL_APP_PASSWORD"),
        ),
        "manual": (sources.load_manual, True),
        "switch_online": (nso.fetch, True),
        "emudeck": (sources.load_emudeck, True),
    }
    entries = []
    for name, (fn, configured) in jobs.items():
        if not configured:
            status[name] = "not configured"
            continue
        try:
            got = fn()
            snapshot[name] = got
            status[name] = "ok"
        except Exception as e:  # keep yesterday's list so the site never goes blank
            log(f"!! {name} failed: {e}")
            traceback.print_exc()
            got = snapshot.get(name, [])
            status[name] = f"using last saved list ({type(e).__name__}: {str(e)[:400]})"
        entries.extend(got)
    save_json(CACHE_DIR / "library_snapshot.json", snapshot)
    return entries


def ekey(e):
    return f"{e['platform']}:{e['source_id']}"


# ---------------------------------------------------------------- collections
def expand_collections(entries, match_info, igdb=None):
    """A collection you own becomes its games, each its own row, so you can mark them played one by one.
    Each keeps "part_of" (the collection's name). One-game "collections" (a port under another name, e.g.
    Super Mario Advance) stay as they are. Contents: config/collection_contents.json, by IGDB id
    ("contains") or by IGDB slug ("slugs", resolved here and cached)."""
    cc = load_json(CONFIG_DIR / "collection_contents.json", {})
    ids = load_json(CACHE_DIR / "collection_ids.json", {})
    need = sorted({sl for v in cc.values() for sl in v.get("slugs") or [] if sl not in ids})
    if need and igdb:
        try:
            for i in range(0, len(need), 100):
                q = ",".join(json.dumps(sl) for sl in need[i:i + 100])
                for r in igdb.query("games", f"fields id,slug; where slug = ({q}); limit 500;"):
                    ids[r["slug"]] = r["id"]
            missing = [sl for sl in need if sl not in ids]
            if missing:
                log(f"  Collections: IGDB has no game with the slug {', '.join(missing)}")
            save_json(CACHE_DIR / "collection_ids.json", ids)
        except Exception as e:
            log(f"  Collections: slug lookup failed ({type(e).__name__}); those collections stay whole this run")
    by_id = {}
    for key, v in cc.items():
        cids = list(v.get("contains") or []) or [ids.get(sl) for sl in v.get("slugs") or []]
        pairs = [(int(c), n) for c, n in zip(cids, v.get("games") or []) if c]
        if len(pairs) >= 2 and len(pairs) == len(v.get("games") or []):
            by_id[int(key.split(":")[1])] = (v["title"], key, pairs)
    out, n = [], 0
    for e in entries:
        hit = by_id.get((match_info.get(ekey(e)) or {}).get("id"))
        if not hit:
            out.append(e)
            continue
        title, key, pairs = hit
        n += 1
        for cid, name in pairs:
            c = {k: v for k, v in e.items() if k not in ("playtime_hours", "last_played", "igdb", "cover", "steam_appid")}
            c.update(title=name, source_id=f"{e['source_id']}#{cid}", part_of=title, part_of_key=key)
            match_info[ekey(c)] = {"id": cid, "via": "collection", "conf": "exact"}
            out.append(c)
    if n:
        log(f"  Collections: {n} split into their games")
    return out


# ---------------------------------------------------------------- step 2: IGDB matching
def match_to_igdb(entries, igdb, overrides):
    matches = load_json(CACHE_DIR / "igdb_matches.json", {})

    def fix_for(e):
        sk = edits.source_key(e["title"])
        return (
            overrides["igdb_by_platform"].get((e["platform"], sk))
            or overrides["igdb"].get(sk)
            or e.get("igdb")
        )

    def needs(e):
        m = matches.get(ekey(e))
        fix = fix_for(e)
        if fix:
            return not m or m.get("via") != "fix" or m.get("slug") != fix
        if not m or m.get("via") == "fix":
            return True
        if e.get("match_platforms") and m.get("mp") != sorted(e["match_platforms"]):
            return True  # matched against the wrong systems before (e.g. PS Plus Classics vs. their PS4 re-releases)
        if m.get("v") != MATCHER_VERSION:
            # v2 matches that were confident (or exact Steam ids) stay; close calls and misses are redone.
            return not (m.get("v") in (2, 3) and m.get("conf") in ("high", "exact"))
        if m.get("via") == "search" and m.get("id") is None and not m.get("candidates"):
            return True  # IGDB returned nothing at all: treat as "not checked yet", never as "no match"
        return m.get("id") is None and days_since(m.get("checked")) >= UNMATCHED_RETRY_DAYS

    todo = [e for e in entries if needs(e)]
    log(f"IGDB matching: {len(todo)} entries to (re)match")

    def record(e, gid, via, score=None, conf=None, slug=None, candidates=None):
        matches[ekey(e)] = {
            "id": gid, "via": via, "v": MATCHER_VERSION, "checked": now_iso(),
            "score": score, "conf": conf, "slug": slug, "title": e["title"], "candidates": candidates,
            "mp": sorted(e["match_platforms"]) if e.get("match_platforms") else None,
        }

    # 1) Fixes made in the app (or config/overrides.yml) win over everything.
    remaining = []
    for e in todo:
        fix = fix_for(e)
        if not fix:
            remaining.append(e)
            continue
        if fix == "none":
            record(e, None, "fix", slug="none")
            continue
        try:
            g = igdb.game_by_slug(fix)
            record(e, g["id"] if g else None, "fix", conf="manual", slug=fix)
            if not g:
                log(f"  Match fix: no IGDB game with slug '{fix}' (for {e['title']})")
        except Exception as e2:
            log(f"  Match fix lookup failed for {e['title']}: {e2}")

    # 2) Steam app ids map exactly via IGDB's external_games table.
    steam = [e for e in remaining if e.get("steam_appid")]
    found = {}
    if steam:
        try:
            found = igdb.steam_appids_to_games([e["steam_appid"] for e in steam])
        except Exception as e2:
            log(f"  Steam id mapping failed ({e2}); falling back to title search")

    # 3) Everything else: scored title search, once per distinct title.
    groups = {}
    for e in remaining:
        gid = found.get(str(e.get("steam_appid")))
        if gid:
            record(e, gid, "steam", conf="exact")
            continue
        if titles.looks_like_non_game(e["title"]):
            record(e, None, "non-game")
            continue
        groups.setdefault((edits.source_key(e["title"]), tuple(sorted(e.get("match_platforms") or []))), []).append(e)

    log(f"  searching IGDB for {len(groups)} distinct titles")
    failures = empties = done = 0
    for i, group in enumerate(groups.values(), 1):
        title = group[0]["title"]
        platforms = set().union(*({*e["match_platforms"]} if e.get("match_platforms") else {e["platform"]} for e in group))
        try:
            g, score, conf, n = igdb.best_match(title, platforms, group[0].get("year"))
        except Exception as e2:  # not cached: retried on the next run
            failures += 1
            log(f"  IGDB search failed for {title!r}: {str(e2)[:160]}")
            if failures >= 25:
                log("  Too many IGDB errors; stopping matching for this run")
                break
            continue
        done += 1
        if n == 0:
            empties += 1
            log(f"  IGDB returned nothing for {title!r}; will retry next run")
            if done >= 20 and empties == done:
                save_json(CACHE_DIR / "igdb_matches.json", matches)
                raise RuntimeError("IGDB search returned no results for the first 20 titles; search looks broken")
            continue
        for e in group:
            record(e, g["id"] if g else None, "search", score, conf, candidates=n)
        if not g:
            log(f"  no confident match: {title!r} (best {score} of {n} candidates)")
        if i % 50 == 0:
            save_json(CACHE_DIR / "igdb_matches.json", matches)

    save_json(CACHE_DIR / "igdb_matches.json", matches)
    return {ekey(e): matches.get(ekey(e)) or {} for e in entries}


# ---------------------------------------------------------------- step 3: merge platforms
def merge(entries, match_info, igdb_games, overrides, ed):
    merged = {}
    for e in entries:
        info = match_info.get(ekey(e)) or {}
        gid = info.get("id")
        g = igdb_games.get(gid) if gid else None
        sk = edits.source_key(e["title"])
        k = f"igdb:{gid}" if g else f"t:{sk}"
        row = merged.setdefault(
            k,
            {
                "key": k,
                "title": (g or {}).get("name") or titles.clean(e["title"]),
                "platforms": [],
                "playtime_hours": 0.0,
                "last_played": None,
                "steam_appid": None,
                "igdb": g,
                "cover": None,
                "ps_plus": True,
                "nso": True,
                "emu": False,
                "emu_only": True,
                "steam_native": False,
                "src": set(),
                "conf": None,
                "non_game": True,
                "manual": False,
            },
        )
        row["src"].add(sk)
        row.setdefault("raw", set()).add(e["title"])
        row["ps_plus"] = row["ps_plus"] and bool(e.get("ps_plus"))
        row["nso"] = row["nso"] and bool(e.get("nso"))
        row["emu"] = row["emu"] or bool(e.get("emu"))  # you can emulate it with EmuDeck
        row["emu_only"] = row["emu_only"] and bool(e.get("emu"))  # and you own no real copy
        if not e.get("emu") and "Steam" in (e["platform"], e.get("also_platform")):
            row["steam_native"] = True  # a real Steam copy, not only the emulated one
        if e.get("also_platform") and e["also_platform"] not in row["platforms"]:
            row["platforms"].append(e["also_platform"])
        row["non_game"] = row["non_game"] and titles.looks_like_non_game(e["title"])
        row["manual"] = row["manual"] or bool(e.get("manual"))
        if info.get("conf") and (row["conf"] in (None, "medium")):
            row["conf"] = info["conf"]
        if e["platform"] not in row["platforms"]:
            row["platforms"].append(e["platform"])
        row["playtime_hours"] = round(row["playtime_hours"] + (e.get("playtime_hours") or 0), 1)
        if e.get("last_played") and (row["last_played"] or "") < e["last_played"]:
            row["last_played"] = e["last_played"]
        if e.get("steam_appid") and not row["steam_appid"]:
            row["steam_appid"] = e["steam_appid"]
        if e.get("cover") and not row["cover"]:
            row["cover"] = e["cover"]
        if e.get("part_of"):  # one of the games in a collection you own
            if e["part_of"] not in row.setdefault("part_of", []):
                row["part_of"].append(e["part_of"])
            if e["part_of_key"] not in row.setdefault("parent_keys", []):
                row["parent_keys"].append(e["part_of_key"])

    for row in merged.values():
        rename = overrides["title_by_key"].get(row["key"]) or overrides["title"].get(edits.source_key(row["title"]))
        if rename:
            row["title"] = rename
        keys = {row["key"]} | {f"t:{s}" for s in row["src"]} | {f"t:{edits.source_key(row['title'])}"}
        parents = set(row.get("parent_keys") or [])  # hiding or "not interested" on a collection covers its games
        if keys & set(ed["unhidden"]):
            row["hidden"] = None
        elif (keys | parents) & set(ed["hidden"]) or row["src"] & overrides["exclude"]:
            row["hidden"] = "you"
        elif row["non_game"] and not row["igdb"]:
            row["hidden"] = "auto"
        else:
            row["hidden"] = None
        noint = [ed["noint"][k] for k in keys | parents if k in ed["noint"]]
        row["played_old"] = any(k in ed["played_old"] for k in keys)  # marked "played before": not a recent finish
        row["prefer"] = any(k in ed["prefer"] for k in keys)  # the version you chose to play
        row["noint"] = noint[0] if noint else None
        hours = [ed["hours"][k] for k in keys if isinstance(ed["hours"].get(k), dict)]
        row["manual_hours"] = hours[0] if hours else None  # hours you entered (DS, 3DS… report none)
        playing = [ed["playing"][k] for k in keys if k in ed["playing"]]
        row["playing"] = playing[0] if playing else None
        played = [ed["played"][k] for k in keys if k in ed["played"]]
        row["played"], row["pending_key"] = (played[0] if played else None), None
        if not played:  # "I've played it" ticked when adding a game in the app, before it had a key
            for t in row.get("raw", ()):
                pk = "pending:" + t.lower()
                if pk in ed["played"]:
                    row["played"], row["pending_key"] = ed["played"][pk], pk
    return merged


# ---------------------------------------------------------------- step 4: scores
def _parent(g):
    t = g.get("game_type", g.get("category"))
    t = t.get("id") if isinstance(t, dict) else t
    p = g.get("version_parent") or (g.get("parent_game") if t in (9, 10, 11) else None)  # remaster, expanded game, port
    return p.get("id") if isinstance(p, dict) else p


def original_years(igdb_client, games):
    """Ports, remasters and editions are separate IGDB entries with their own (later) release date,
    e.g. the 2015 Final Fantasy VII port of the 2012 PC re-release of the 1997 original. Follow the
    chain up to the original and record its year as _orig_year."""
    parent = {gid: _parent(g) for gid, g in games.items() if _parent(g)}
    year = {gid: _year(g) for gid, g in games.items()}
    todo = set(parent.values()) - set(year)
    for _ in range(4):  # a few levels: port of a re-release of the original
        if not todo:
            break
        ids, todo = sorted(todo), set()
        for i in range(0, len(ids), 200):
            chunk = ",".join(map(str, ids[i : i + 200]))
            rows = igdb_client.query("games", f"fields first_release_date,version_parent,parent_game,game_type; where id = ({chunk}); limit 500;")
            for row in rows:
                year[row["id"]] = _year(row)
                p = _parent(row)
                if p:
                    parent[row["id"]] = p
                    if p not in year:
                        todo.add(p)
    n = 0
    for gid in games:
        best, cur, seen = year.get(gid), gid, set()
        while cur in parent and cur not in seen:
            seen.add(cur)
            cur = parent[cur]
            if year.get(cur) and (best is None or year[cur] < best):
                best = year[cur]
        if cur != gid:
            games[gid]["_root"] = cur  # the original this port, remaster or edition comes from
        if best and best != year.get(gid):
            games[gid]["_orig_year"] = best
            n += 1
    log(f"  IGDB: original release year found for {n} ports, remasters and editions")


VR_NAMES = {}  # IGDB platform id -> "PS VR" / "PS VR2" / "PC VR" / "Quest", filled from IGDB's platform names


def load_vr_platforms(igdb_client, igdb_games):
    """Which IGDB platforms are VR headsets, by name (cached): PlayStation VR, PlayStation VR2, SteamVR,
    Oculus Rift, Windows Mixed Reality, Meta/Oculus Quest..."""
    cache = load_json(CACHE_DIR / "platforms.json", {})
    ids = sorted({p for g in igdb_games.values() for p in g.get("platforms") or []} - {int(k) for k in cache})
    for i in range(0, len(ids), 200):
        try:
            for row in igdb_client.query("platforms", f"fields name; where id = ({','.join(map(str, ids[i:i + 200]))}); limit 500;"):
                cache[str(row["id"])] = row.get("name") or ""
        except Exception as e:
            log(f"  IGDB platform names failed: {type(e).__name__}")
            break
    save_json(CACHE_DIR / "platforms.json", cache)
    for pid, name in cache.items():
        n = name.lower()
        if "playstation vr2" in n:
            VR_NAMES[int(pid)] = "PS VR2"
        elif "playstation vr" in n:
            VR_NAMES[int(pid)] = "PS VR"
        elif "quest" in n or "oculus go" in n:
            VR_NAMES[int(pid)] = "Quest"
        elif any(w in n for w in ("steamvr", "oculus rift", "oculus vr", "windows mixed reality", "valve index", "htc vive", "pc vr")):
            VR_NAMES[int(pid)] = "PC VR"


def _year(g):
    ts = (g or {}).get("first_release_date")
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).year if ts else None


def fetch_metacritic(row, c, wd, overrides):
    """Most reliable source first: your fix, Wikidata, Steam's link, then IGDB slug / title with a year check."""
    prev_v = c.get("mc_v")
    g = row["igdb"] or {}
    year = _year(g)
    fix = None
    for s in row["src"] | {edits.source_key(row["title"])}:
        fix = fix or overrides["metacritic"].get(s)
    tries = []
    if fix:
        tries.append((fix, None))
    else:
        if wd.get("metacritic_slug"):
            tries.append((wd["metacritic_slug"], None))
        if c.get("steam_mc_slug"):
            tries.append((c["steam_mc_slug"], None))
        if g.get("slug"):
            tries.append((g["slug"], year))
        tries.append((scores.slugify(titles.clean(row["title"])), year))
    prev = (c.get("metacritic"), c.get("metacritic_slug"), c.get("metacritic_n"))
    c["metacritic"], c["metacritic_slug"], c["metacritic_n"] = None, None, None
    c["mc_v"] = METACRITIC_VERSION
    if not fix and c.get("steam_mc"):  # Steam lists the exact Metacritic score for its own games
        c["metacritic"], c["metacritic_slug"] = c["steam_mc"], c.get("steam_mc_slug")
        return
    seen, answered = set(), False
    for slug, expect in tries:
        if not slug or slug in seen:
            continue
        seen.add(slug)
        score = scores.metacritic(slug, is_slug=True, expect_year=expect)
        last = getattr(scores.metacritic, "last", {}) or {}
        answered = answered or last.get("status") in ("ok", "missing")
        if score:
            c["metacritic"], c["metacritic_slug"], c["metacritic_n"] = score, slug, last.get("count")
            break
    if c["metacritic"] is None and not answered and prev[0] is not None:
        # Metacritic didn't answer at all (outage, blocking): keep the score we had instead of erasing it.
        c["metacritic"], c["metacritic_slug"], c["metacritic_n"] = prev
        c["mc_v"] = prev_v
        return
    c["mc_v"] = METACRITIC_VERSION


def refresh_scores(merged, overrides, wd_cache, offline=False):
    cache = load_json(CACHE_DIR / "scores.json", {})
    rows = [r for r in merged.values() if r["hidden"] is None]

    def due(r):
        c = cache.get(r["key"])
        return c is None or days_since(c.get("checked")) >= SCORE_REFRESH_DAYS

    stale = sorted((r for r in rows if due(r)), key=lambda r: (bool(r.get("catalog_only")), r["key"] in cache, cache.get(r["key"], {}).get("checked", "")))
    if offline:
        stale = []
    log(f"Scores: {len(stale)} games due, doing up to {MAX_SCORE_LOOKUPS} this run")
    done = set()
    for i, row in enumerate(stale[:MAX_SCORE_LOOKUPS], 1):
        c = cache.get(row["key"], {})
        g = row["igdb"] or {}
        log(f"  [{i}] {row['title']}")
        if row["steam_appid"]:
            st = scores.steam_store(row["steam_appid"])
            c.update({k: v for k, v in st.items() if k not in ("metacritic_slug", "metacritic")})
            c["steam_mc"], c["steam_mc_slug"] = st.get("metacritic"), st.get("metacritic_slug")
            c["steam_v"] = 3
        fetch_metacritic(row, c, wd_cache.get(g.get("slug"), {}), overrides)
        bl = scores.backloggd(g.get("slug"))
        if bl is not None:
            c["backloggd"] = bl
            c["backloggd_n"] = getattr(scores.backloggd, "last_count", None) or c.get("backloggd_n")
        c["bl_v"] = scores.BACKLOGGD_PARSER_VERSION
        c["checked"] = now_iso()
        cache[row["key"]] = c
        done.add(row["key"])
        if i % 25 == 0:
            save_json(CACHE_DIR / "scores.json", cache)

    if not offline:
        # Re-check games scored by older parsers (cheap passes, capped per run).
        recheck_mc = [r for r in rows if r["key"] not in done and r["key"] in cache and cache[r["key"]].get("mc_v") != METACRITIC_VERSION]
        # Most suspicious first: a Metascore far above every other rating of the game.
        def _gap(r):
            c, g = cache[r["key"]], r["igdb"] or {}
            other = [v for v in (g.get("aggregated_rating"), g.get("rating"), (c.get("backloggd") or 0) * 20) if v]
            return -((c.get("metacritic") or 0) - (sum(other) / len(other) if other else 100))
        recheck_mc.sort(key=_gap)
        if recheck_mc:
            log(f"Metacritic: re-checking {min(len(recheck_mc), MAX_RECHECKS)} of {len(recheck_mc)} games with the stricter matcher")
            for row in recheck_mc[:MAX_RECHECKS]:
                fetch_metacritic(row, cache[row["key"]], wd_cache.get((row["igdb"] or {}).get("slug"), {}), overrides)
        # Steam review totals: the store call used to miss them (fixed Nov 2026); fetch them for every Steam game once.
        recheck_st = [r for r in rows if r["key"] not in done and r.get("steam_appid") and r["key"] in cache
                      and cache[r["key"]].get("steam_v") != 3]
        if recheck_st:
            log(f"Steam: fetching review totals for {min(len(recheck_st), MAX_RECHECKS)} of {len(recheck_st)} games")
            for row in recheck_st[:MAX_RECHECKS]:
                c = cache[row["key"]]
                st = scores.steam_store(row["steam_appid"])
                c.update({k: v for k, v in st.items() if k not in ("metacritic_slug", "metacritic")})
                c["steam_v"] = 3
        # Backloggd rating counts (saved from Nov 2026): fill them in for games re-checked before counts were read.
        fill_bl = [r for r in rows if r["key"] not in done and r["key"] in cache and (r["igdb"] or {}).get("slug")
                   and cache[r["key"]].get("bl_v") == scores.BACKLOGGD_PARSER_VERSION
                   and cache[r["key"]].get("backloggd") is not None and not cache[r["key"]].get("backloggd_n")]
        if fill_bl:
            pending = any(cache[r["key"]].get("bl_v") != scores.BACKLOGGD_PARSER_VERSION for r in rows if r["key"] in cache and (r["igdb"] or {}).get("slug"))
            n_fill = min(len(fill_bl), max(50, MAX_RECHECKS // 3) if pending else MAX_RECHECKS)  # full share once re-checks are done
            log(f"Backloggd: reading rating counts for {n_fill} of {len(fill_bl)} games")
            for row in fill_bl[:n_fill]:
                c = cache[row["key"]]
                bl = scores.backloggd(row["igdb"]["slug"])
                if bl is not None:
                    c["backloggd"] = bl
                c["backloggd_n"] = getattr(scores.backloggd, "last_count", None) or c.get("backloggd_n") or 0
        recheck_bl = [
            r for r in rows if r["key"] not in done and r["key"] in cache and (r["igdb"] or {}).get("slug")
            and cache[r["key"]].get("bl_v") != scores.BACKLOGGD_PARSER_VERSION
        ]
        if recheck_bl:
            log(f"Backloggd: re-checking {min(len(recheck_bl), MAX_RECHECKS)} games")
            for row in recheck_bl[:MAX_RECHECKS]:
                c = cache[row["key"]]
                bl = scores.backloggd(row["igdb"]["slug"])
                if bl is not None:
                    c["backloggd"] = bl
                    c["backloggd_n"] = getattr(scores.backloggd, "last_count", None) or c.get("backloggd_n")
                c["bl_v"] = scores.BACKLOGGD_PARSER_VERSION
        save_json(CACHE_DIR / "scores.json", cache)
        refresh_opencritic(rows, cache, wd_cache)

    save_json(CACHE_DIR / "scores.json", cache)
    return cache


def _opencritic_allowance():
    """How many OpenCritic requests this run may use. The budget is shared by every run of the day (a busy
    day of updates used to spend it many times over), paced to the plan's quota as RapidAPI reports it,
    and zero while paused (config/opencritic.json {"paused": true}) or once the plan is used up."""
    cfg = load_json(CONFIG_DIR / "opencritic.json", {})
    st = load_json(CACHE_DIR / "opencritic_quota.json", {})
    today = now_iso()[:10]
    if st.get("day") != today:
        st.update({"day": today, "used_today": 0})
    if cfg.get("paused"):
        return 0, 0, st, "paused in config/opencritic.json"
    if st.get("reset_at") and now_iso() >= st["reset_at"]:
        st["remaining"] = st.get("limit")  # the plan period started over
        st.pop("reset_at", None)
    daily = int(cfg.get("max_per_day", OPENCRITIC_MAX_REQUESTS))
    left = st.get("remaining")
    if left is not None:
        left -= 5  # keep a small reserve
        days = max(1, round((st.get("reset_seconds") or 30 * 86400) / 86400)) if st.get("reset_at") else 30
        daily = min(daily, max(0, left // days))
    budget = max(0, daily - st["used_today"])
    return budget, min(OPENCRITIC_MAX_SEARCHES, budget // 4), st, f"{budget} requests left today"


def refresh_opencritic(rows, cache, wd_cache):
    budget, searches, st, why = _opencritic_allowance()
    oc = scores.OpenCritic(env("OPENCRITIC_RAPIDAPI_KEY"), budget, searches)
    if not oc.key:
        return
    if budget <= 0:
        log(f"OpenCritic: skipped this run ({why})")
        save_json(CACHE_DIR / "opencritic_quota.json", st)
        return
    todo = []
    for r in rows:
        if not r["igdb"]:
            continue
        c = cache.setdefault(r["key"], {})
        if days_since(c.get("oc_checked")) < OPENCRITIC_REFRESH_DAYS:
            continue
        oc_id = c.get("opencritic_id") or wd_cache.get(r["igdb"].get("slug"), {}).get("opencritic_id")
        # Known ids first (1 request each), then searches for the games you play most.
        todo.append((bool(r.get("catalog_only")), 0 if oc_id else 1, -(r["playtime_hours"] or 0), -(r["igdb"].get("total_rating_count") or 0), r, oc_id))
    todo.sort(key=lambda t: t[:4])
    log(f"OpenCritic: {len(todo)} games due; daily budget {oc.requests_left} requests / {oc.searches_left} searches")
    got = 0
    for _, _, _, _, r, oc_id in todo:
        if not oc.active:
            break
        c = cache[r["key"]]
        if not oc_id:
            yr = _year(r["igdb"])
            if yr and yr < 2013:  # OpenCritic covers games from about 2015 on: don't spend searches on older ones
                c["oc_checked"] = now_iso()
                continue
            if oc.searches_left <= 0:
                continue
            oc_id = oc.find_id(r["title"])
            if not oc_id:
                c["oc_checked"] = now_iso()  # not on OpenCritic; look again in 60 days
                continue
        res = oc.game(oc_id)
        if res is None:
            continue
        year = _year(r["igdb"])
        if year and res.get("opencritic_year") and abs(res["opencritic_year"] - year) > 1:
            c["oc_checked"] = now_iso()
            continue
        c.update({k: v for k, v in res.items() if k != "opencritic_year"})
        c["opencritic_id"] = oc_id
        c["oc_checked"] = now_iso()
        got += 1
    st["used_today"] = st.get("used_today", 0) + (budget - oc.requests_left)
    if oc.quota.get("remaining") is not None:
        st["remaining"] = oc.quota["remaining"]
    if oc.quota.get("limit") is not None:
        st["limit"] = oc.quota["limit"]
    if oc.quota.get("reset_in") is not None:
        st["reset_seconds"] = oc.quota["reset_in"]
        st["reset_at"] = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=oc.quota["reset_in"])).isoformat()
    save_json(CACHE_DIR / "opencritic_quota.json", st)
    log(f"OpenCritic: updated {got} games; used {st['used_today']} requests today; plan: {oc.quota or 'no quota reported'}")


# ---------------------------------------------------------------- step 5: output
def time_to_beat(row, hl):
    """Hours: HowLongToBeat first, IGDB's time-to-beat data as a fallback."""
    if hl.get("main") or hl.get("extra") or hl.get("complete"):
        return {"main": hl.get("main"), "extra": hl.get("extra"), "complete": hl.get("complete"), "src": "HowLongToBeat"}
    it = (row["igdb"] or {}).get("_ttb") or {}
    if it:
        return {"main": it.get("hastily") or it.get("normally"), "extra": it.get("normally"), "complete": it.get("completely"), "src": "IGDB"}
    return None


def to_site_row(row, sc, hl=None):
    g = row["igdb"] or {}
    cover = None
    if (g.get("cover") or {}).get("image_id"):
        cover = f"https://images.igdb.com/igdb/image/upload/t_cover_big/{g['cover']['image_id']}.jpg"
    elif row["cover"]:
        cover = row["cover"]
    elif row["steam_appid"]:
        cover = f"https://cdn.akamai.steamstatic.com/steam/apps/{row['steam_appid']}/library_600x900.jpg"

    def r1(v):
        return round(v) if isinstance(v, (int, float)) else None

    bl = sc.get("backloggd")
    links = {}
    if g.get("slug"):
        links["backloggd"] = f"https://backloggd.com/games/{g['slug']}/"
    if g.get("url"):
        links["igdb"] = g["url"]
    if sc.get("metacritic_slug"):
        links["metacritic"] = f"https://www.metacritic.com/game/{sc['metacritic_slug']}/"
    if sc.get("opencritic_id"):
        links["opencritic"] = f"https://opencritic.com/game/{sc['opencritic_id']}/-"
    if row["steam_appid"]:
        links["steam"] = f"https://store.steampowered.com/app/{row['steam_appid']}/"

    out = {
        "key": row["key"],
        "src": sorted(row["src"] | {edits.source_key(row["title"])}),
        "title": row["title"],
        # Consoles you play on come first, so a classic reads "Switch + SNES".
        "platforms": sorted(row["platforms"], key=lambda p: (p not in ("Switch", "Switch 2", "PS5", "PS4", "Steam"), p)),
        "genres": genres_of(g) or sc.get("steam_genres") or [],
        "year": _year(g),
        "orig_year": g.get("_orig_year") or _year(g),  # first release of the original, for ports and remasters
        "vr": sorted({VR_NAMES[p] for p in g.get("platforms") or [] if p in VR_NAMES}
                     | ({"Quest"} if "Quest" in row["platforms"] else set())),  # headsets it runs on
        "playtime": max(row["playtime_hours"] or 0, (row.get("manual_hours") or {}).get("h") or 0) or row["playtime_hours"],
        "playtime_src": row["playtime_hours"],
        "manual_hours": row.get("manual_hours"),
        "last_played": row["last_played"],
        "cover": cover,
        "matched": bool(g),
        "match": row["conf"],
        "slug": g.get("slug"),
        "hidden": row["hidden"],
        "played": row["played"],
        "playing": row["playing"],
        "noint": row.get("noint"),
        "played_old": row.get("played_old") or None,
        "prefer": row.get("prefer") or None,
        "part_of": row.get("part_of") or None,
        "pending_key": row["pending_key"],
        "ps_plus": row["ps_plus"],
        "nso": row["nso"],
        "emu": row.get("emu", False),
        "emu_only": bool(row.get("emu") and row.get("emu_only", True)),
        "steam_native": row.get("steam_native", False),
        "manual": row["manual"],
        "scores": {
            "metacritic": sc.get("metacritic"),
            "opencritic": sc.get("opencritic"),
            "backloggd": round(bl * 20) if isinstance(bl, (int, float)) else None,
            "igdb_critic": r1(g.get("aggregated_rating")),
            "igdb_user": r1(g.get("rating")),
            "steam": sc.get("steam_pct"),
        },
        "counts": {k: v for k, v in {
            "metacritic": sc.get("metacritic_n"),
            "opencritic": sc.get("opencritic_n"),
            "backloggd": sc.get("backloggd_n"),
            "igdb_critic": g.get("aggregated_rating_count"),
            "igdb_user": g.get("rating_count"),
            "steam": sc.get("steam_reviews"),
        }.items() if v},
        "mc_verified": sc.get("mc_v") == METACRITIC_VERSION if sc.get("metacritic") is not None else None,
        "backloggd_stars": bl,
        "opencritic_pct": sc.get("opencritic_pct"),
        "opencritic_tier": sc.get("opencritic_tier"),
        "links": links,
        "ttb": time_to_beat(row, hl or {}),
    }
    if (hl or {}).get("hltb_id"):
        out["links"]["hltb"] = f"https://howlongtobeat.com/game/{hl['hltb_id']}"
    if g:
        out.update(metadata_of(g))
    out["rating"] = rating.compute(out["scores"], counts=out["counts"])
    return out


LEGACY_CONSOLES = [(7, "PS1"), (8, "PS2"), (38, "PSP"), (9, "PS3"), (46, "PS Vita")]  # oldest first


def original_console(game):
    """Oldest PlayStation console the IGDB game came out on (for Classics without a serial)."""
    plats = set((game or {}).get("platforms") or [])
    return next((name for pid, name in LEGACY_CONSOLES if pid in plats), None)


def _root_of(key, igdb_games):
    """The original game behind a remaster or edition (God of War III Remastered -> God of War III)."""
    if not str(key).startswith("igdb:"):
        return None
    gid = int(key.split(":")[1])
    return (igdb_games.get(gid) or {}).get("_root") or gid


def write_catalog(cat_entries, catalog, match_info, igdb_games, library, cache, hl_cache, status, emb=None):
    """site/psplus.json: the PS Plus catalogs with the same scores and details as your library."""
    seen = load_json(CACHE_DIR / "psplus_seen.json", {})
    first_import = not seen
    today = now_iso()[:10]
    details = {}
    for e in cat_entries:
        gid = (match_info.get(ekey(e)) or {}).get("id")
        k = f"igdb:{gid}" if gid in igdb_games else f"t:{edits.source_key(e['title'])}"
        d = details.setdefault(k, {"tiers": set(), "streaming": False})
        d["tiers"].add(e["tier"])
        d["streaming"] = d["streaming"] or e.get("streaming")
        d.setdefault("store_url", e.get("store_url"))
        if e["tier"] == "Classics" and not d.get("origin"):
            d["origin"] = e.get("origin") or original_console(igdb_games.get(gid))
        d.setdefault("image", e.get("image"))
        seen.setdefault(e["concept"], "" if first_import else today)
        if seen[e["concept"]]:
            d["added"] = max(d.get("added") or "", seen[e["concept"]])
    save_json(CACHE_DIR / "psplus_seen.json", seen)

    owned_roots = {_root_of(k, igdb_games) for k, r in library.items() if not r["hidden"]} - {None}
    games = []
    for k, row in catalog.items():
        out = to_site_row(row, cache.get(k, {}), hl_cache.get(k))
        d = details.get(k, {})
        out["tiers"] = sorted(d.get("tiers", []))
        out["streaming"] = d.get("streaming", False)
        out["owned"] = (k in library and not library[k]["hidden"]) or _root_of(k, igdb_games) in owned_roots
        out["added"] = d.get("added")  # date it first appeared in the catalog (empty for the initial import)
        if d.get("store_url"):
            out["links"]["store"] = d["store_url"]
        if not out["cover"] and d.get("image"):
            out["cover"] = d["image"]
        out["ps_plus"] = False
        for f, v in ((emb or {}).get(k) or {}).items():
            if v: out[f] = v
        if d.get("origin") and d["origin"] not in out["platforms"]:
            out["platforms"].append(d["origin"])  # e.g. PS4, PS5, PS2
        games.append(out)
    games.sort(key=lambda g: g["title"].lower())
    save_json(
        SITE_DIR / "psplus.json",
        {"generated": now_iso(), "status": {"psplus": status.get("psplus")}, "rating_model": rating.MODEL, "count": len(games), "games": games},
        pretty=False,
    )
    log(f"PS Plus catalog: {len(games)} games written ({sum(g['owned'] for g in games)} also in your library)")

def apply_story(data):
    """Series order for Play next (config/story.json): each franchise's story type, its arcs, and the
    games that are essential, optional, or need another game first."""
    cfg = load_json(CONFIG_DIR / "story.json", {})
    default, conf = cfg.get("default", "loose"), cfg.get("franchises") or {}
    for f in data.get("franchises") or []:
        c = conf.get(f["name"]) or {}
        f["story"] = c.get("story", default)
        if c.get("arcs"):
            f["arcs"] = c["arcs"]
        ess, opt, after = set(c.get("ess") or []), set(c.get("opt") or []), c.get("after") or {}
        for e in f["games"]:
            if e["id"] in ess:
                e["ess"] = True
            if e["id"] in opt:
                e["opt"] = True
            if after.get(str(e["id"])):
                e["after"] = after[str(e["id"])]
    # What still needs a look (read by the weekly curation check): franchises without a story type, and
    # games that joined a saga or arcs franchise after it was curated.
    reviewed, todo = cfg.get("reviewed") or {}, []
    for f in data.get("franchises") or []:
        if f["name"] not in conf:
            todo.append({"franchise": f["name"], "why": "no story type"})
        elif f["story"] in ("saga", "arcs"):
            seen = set(reviewed.get(f["name"]) or [])
            for e in f["games"]:
                if e["id"] not in seen:
                    todo.append({"franchise": f["name"], "game": e["title"], "id": e["id"], "year": e.get("year"), "why": "new game in a story series"})
    data["curation_todo"] = todo
    if todo:
        log(f"  Story order: {len(todo)} item(s) to curate (franchises.json curation_todo)")


FRANCHISE_SCORE_DAYS = 120  # games you don't own: re-check their scores this often


def franchise_scores(data, cache, offline=False):
    """Franchise games you don't own get the same sources as your library (Metacritic and Backloggd, plus
    IGDB), saved in the same score cache, so the guides rank them with the same formula. A batch per run:
    main entries first, best known first."""
    todo, seen = [], set()
    for f in data.get("franchises") or []:
        for e in f["games"]:
            if e.get("keys") or not e.get("slug") or e["id"] in seen:
                continue
            seen.add(e["id"])
            c = cache.get(f"igdb:{e['id']}") or {}
            if not c.get("checked") or days_since(c.get("checked")) >= FRANCHISE_SCORE_DAYS:
                todo.append(e)
    budget = 0 if offline else int(os.environ.get("FRANCHISE_SCORE_BUDGET", str(max(150, MAX_RECHECKS // 2))))
    todo.sort(key=lambda e: (e.get("spin", False), -(e.get("ratings") or 0)))
    if todo:
        log(f"Franchises: fetching scores for {min(budget, len(todo))} of {len(todo)} games you don't own")
    for i, e in enumerate(todo[:budget], 1):
        key = f"igdb:{e['id']}"
        c = cache.setdefault(key, {})
        mc = scores.metacritic(e["slug"], is_slug=True, expect_year=e.get("year"))
        last = getattr(scores.metacritic, "last", {}) or {}
        if mc or last.get("status") in ("ok", "missing"):
            c["metacritic"], c["metacritic_slug"], c["metacritic_n"] = mc, (e["slug"] if mc else None), (last.get("count") if mc else None)
            c["mc_v"] = METACRITIC_VERSION
        bl = scores.backloggd(e["slug"])
        if bl is not None:
            c["backloggd"], c["backloggd_n"] = bl, getattr(scores.backloggd, "last_count", None)
        c["bl_v"] = scores.BACKLOGGD_PARSER_VERSION
        c["checked"], c["franchise_only"] = now_iso(), True
        if i % 50 == 0:
            save_json(CACHE_DIR / "scores.json", cache)
    save_json(CACHE_DIR / "scores.json", cache)
    # Every game you don't own: the inputs the page needs to score it like the rest of the shelf, plus
    # its synopsis (in a separate file the page loads only when you open one) and whether you've played it.
    details, played = {}, (edits.load().get("played") or {})
    for f in data.get("franchises") or []:
        for e in f["games"]:
            ig = e.pop("ig", None) or [None, None, None, None]
            summary = e.pop("_sum", None)
            if e.get("keys"):
                continue  # in your library: the page uses your library's score
            if summary:
                details[str(e["id"])] = {"summary": summary}
            if played.get(f"igdb:{e['id']}"):
                e["played"] = played[f"igdb:{e['id']}"]
            c = cache.get(f"igdb:{e['id']}") or {}
            bl = c.get("backloggd")
            sc = {k: v for k, v in {
                "metacritic": c.get("metacritic"),
                "backloggd": round(bl * 20) if isinstance(bl, (int, float)) else None,
                "igdb_critic": round(ig[0], 1) if ig[0] else None,
                "igdb_user": round(ig[2], 1) if ig[2] else None,
            }.items() if v is not None}
            n = {k: v for k, v in {"metacritic": c.get("metacritic_n"), "backloggd": c.get("backloggd_n"),
                                    "igdb_critic": ig[1], "igdb_user": ig[3]}.items() if v}
            if sc:
                e["scores"], e["counts"] = sc, n
                r = rating.compute(sc, counts=n)
                e["score"] = round(r["score"]) if r else e.get("score")
    save_json(SITE_DIR / "franchise_details.json", details, pretty=False)


def main():
    offline = "--offline" in sys.argv
    status = {}
    ed = edits.load()
    overrides = load_overrides(ed)
    entries = fetch_libraries(status)
    if not entries:
        log("No games from any source; leaving the existing site data untouched.")
        return 1

    # PS Plus catalogs (shown in their own tab, not part of your library)
    snapshot = load_json(CACHE_DIR / "library_snapshot.json", {})
    try:
        cat_entries = psplus.fetch() if not offline else snapshot.get("psplus", [])
        snapshot["psplus"] = cat_entries
        save_json(CACHE_DIR / "library_snapshot.json", snapshot)
        status["psplus"] = "ok"
    except Exception as e:
        log(f"!! PS Plus catalog failed: {e}")
        cat_entries = snapshot.get("psplus", [])
        status["psplus"] = f"using last saved list ({type(e).__name__}: {str(e)[:160]})"

    igdb_games, match_info = {}, {}
    if env("IGDB_CLIENT_ID") and env("IGDB_CLIENT_SECRET") and not offline:
        try:
            igdb = IGDB(env("IGDB_CLIENT_ID"), env("IGDB_CLIENT_SECRET"))
            match_info = match_to_igdb(entries + cat_entries, igdb, overrides)
            entries = expand_collections(entries, match_info, igdb)
            cat_entries = expand_collections(cat_entries, match_info, igdb)
            igdb_games = igdb.games_by_ids(m.get("id") for m in match_info.values() if m.get("id"))
            try:
                for gid, t in igdb.time_to_beats(igdb_games.keys()).items():
                    if gid in igdb_games:
                        igdb_games[gid]["_ttb"] = t
            except Exception as e2:
                log(f"  IGDB time-to-beat lookup failed ({type(e2).__name__}); continuing without it")
            try:
                load_vr_platforms(igdb, igdb_games)
            except Exception as e2:
                log(f"  VR platform lookup failed ({type(e2).__name__})")
            try:
                original_years(igdb, igdb_games)
            except Exception as e2:
                log(f"  IGDB original-release lookup failed ({type(e2).__name__}); continuing without it")
            status["igdb"] = "ok"
        except Exception as e:
            log(f"!! IGDB failed: {e}")
            traceback.print_exc()
            status["igdb"] = f"failed ({type(e).__name__})"
            cached = load_json(CACHE_DIR / "igdb_matches.json", {})
            match_info = {ekey(e2): cached.get(ekey(e2)) or {} for e2 in entries + cat_entries}
            entries = expand_collections(entries, match_info)
            cat_entries = expand_collections(cat_entries, match_info)
    else:
        status["igdb"] = "not configured" if not offline else "skipped (offline)"

    merged = merge(entries, match_info, igdb_games, overrides, ed)
    catalog = merge(cat_entries, match_info, igdb_games, overrides, ed)
    for k, row in catalog.items():
        row["catalog_only"] = k not in merged
    # Score library games and catalog-only games together; library games always go first.
    scored = {**{k: r for k, r in catalog.items() if r["catalog_only"]}, **merged}

    wd_cache = load_json(CACHE_DIR / "wikidata.json", {})
    if not offline:
        slugs = [r["igdb"]["slug"] for r in scored.values() if r["igdb"] and r["hidden"] is None]
        wd_cache = wikidata.lookup(slugs, wd_cache)
        save_json(CACHE_DIR / "wikidata.json", wd_cache)

    cache = refresh_scores(scored, overrides, wd_cache, offline=offline)
    if env("OPENCRITIC_RAPIDAPI_KEY"):
        status["opencritic"] = "ok"

    hl_cache = load_json(CACHE_DIR / "hltb.json", {})
    if not offline:
        visible = [(r["key"], r["title"], _year(r["igdb"])) for r in merged.values() if r["hidden"] is None]
        visible += [(r["key"], r["title"], _year(r["igdb"])) for r in catalog.values() if r["catalog_only"] and r["hidden"] is None]
        status["hltb"] = hltb.refresh(visible, hl_cache, budget=int(os.environ.get("HLTB_MAX_LOOKUPS", "250")))
        save_json(CACHE_DIR / "hltb.json", hl_cache)

    games = [to_site_row(r, cache.get(r["key"], {}), hl_cache.get(r["key"])) for r in merged.values()]
    games.sort(key=lambda g: g["title"].lower())
    # Similarity vectors, shared by library and catalog: a language model's reading of each game's labels
    # ("emb"), of its synopsis ("embs"), and of its Wikipedia "Gameplay" section ("embw").
    emb = {}
    try:
        rows = {g["key"]: g for g in games}
        for k, r in catalog.items():
            if r["catalog_only"] and k not in rows:
                rows[k] = to_site_row(r, cache.get(k, {}), hl_cache.get(k))
        parts = {
            "emb": similarity.vectors({k: similarity.text_of(g) for k, g in rows.items()}, CACHE_DIR / "embeddings.npz"),
            "embs": similarity.vectors({k: g.get("summary") or "" for k, g in rows.items()},
                                       CACHE_DIR / "embeddings_synopsis.npz", similarity.SYN_MODEL),
        }
        wiki = load_json(CACHE_DIR / "wikipedia.json", {})
        try:
            wikipedia.refresh([{"key": k, "slug": g.get("slug"), "title": g["title"]} for k, g in rows.items() if g.get("matched", True)], wiki)
        except Exception:
            log("wikipedia refresh failed:\n" + traceback.format_exc())
        save_json(CACHE_DIR / "wikipedia.json", wiki)
        parts["embw"] = similarity.vectors({k: (wiki.get(k) or {}).get("gameplay") or "" for k in rows},
                                           CACHE_DIR / "embeddings_wikipedia.npz", similarity.SYN_MODEL)
        for f, vecs in parts.items():
            for k, v in vecs.items():
                emb.setdefault(k, {})[f] = v
        log("similarity vectors: " + ", ".join(f"{f} {len(v)}" for f, v in parts.items()))
        status["similarity"] = "ok"
    except Exception:
        log("similarity vectors failed:\n" + traceback.format_exc())
        status["similarity"] = "failed"
    for g in games:
        for f, v in (emb.get(g["key"]) or {}).items():
            if v: g[f] = v
    save_json(
        SITE_DIR / "data.json",
        {"generated": now_iso(), "status": status, "rating_model": rating.MODEL, "count": len(games), "games": games},
        pretty=False,
    )
    write_catalog(cat_entries, catalog, match_info, igdb_games, merged, cache, hl_cache, status, emb)

    if igdb_games and not offline:
        try:
            rows = {**{k: r for k, r in catalog.items() if r["catalog_only"]}, **merged}
            fr = franchises.build(igdb, igdb_games, rows)
            apply_story(fr)
            try:
                franchise_scores(fr, cache, offline=offline)
            except Exception as e2:
                log(f"  Franchise scores failed ({type(e2).__name__}: {e2}); guides keep IGDB-only scores")
                traceback.print_exc()
            save_json(SITE_DIR / "franchises.json", fr, pretty=False)
            status["franchises"] = "ok"
        except Exception as e:
            log(f"!! Franchises failed: {e}")
            traceback.print_exc()
            old = load_json(SITE_DIR / "franchises.json", {"franchises": []})
            old["error"] = f"{type(e).__name__}: {str(e)[:300]}"
            save_json(SITE_DIR / "franchises.json", old, pretty=False)

    visible = [g for g in games if not g["hidden"]]
    unmatched = [g["title"] for g in visible if not g["matched"]]
    log(f"Done: {len(games)} games ({len(visible)} visible), {len(unmatched)} visible without an IGDB match")
    if unmatched:
        log("Unmatched (use 'Wrong match?' in the app to fix): " + "; ".join(unmatched[:80]))
    return 0


if __name__ == "__main__":
    sys.exit(main())

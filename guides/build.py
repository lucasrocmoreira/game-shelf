"""Validate every franchise guide in guides/ and publish them to site/guides.json.

Usage: python3 guides/build.py          (validate + write site/guides.json)
       python3 guides/build.py --todo   (list franchises without a guide, biggest first)
Exits non-zero if any guide is invalid; nothing is written then.
"""
import json, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parent
DATA = json.loads((ROOT / "franchise_data.json").read_text())
FR = {f["id"]: f for f in DATA["franchises"]}
PLATFORMS = {"NES", "SNES", "Game Boy", "GBA", "N64", "GameCube", "Wii", "Wii U", "DS", "3DS", "Switch",
             "Switch 2", "Virtual Boy", "Arcade", "Mobile", "PS1", "PS2", "PS3", "PS4", "PS5", "PSP",
             "PS Vita", "Steam", "PC", "Genesis", "Master System", "Game Gear", "Saturn", "Dreamcast",
             "Sega CD", "32X", "Xbox", "Xbox 360", "Xbox One", "Xbox Series", "TurboGrafx-16", "Neo Geo",
             "MSX", "DOS", "Amiga", "Commodore 64", "Atari", "Game & Watch", "Mac", "Linux", "Other"}
FORMAT = 2  # guides in an older format are listed by --todo again (to be rewritten)
TOP = ["format", "id", "franchise", "written_by", "written_on", "summary", "evolution", "where_to_start",
       "games", "orders", "tips", "fun_facts", "uncertain"]
WARN = []  # printed, but not fatal
PERSONAL = re.compile(r"\byou own\b|\byour (copy|copies|library|collection|wii|switch|3ds|ps\d|steam deck|emudeck)\b"
                      r"|\byou'?re (playing|already)\b|\byou'?ve (played|finished)\b|\balready played\b", re.I)


def guide_files():
    return sorted(p for p in ROOT.glob("*.json") if p.name not in {"franchise_data.json", "audits.json"})


def check(g, name):
    errs = []
    for k in TOP:
        if k not in g:
            errs.append(f"missing key {k}")
    f = FR.get(g.get("id"))
    if not f:
        return errs + [f"unknown franchise id {g.get('id')}"]
    ids = {x["id"] for x in f["games"]}
    mains = {x["id"] for x in f["games"] if x["type"] == "main"}
    covered = [x["game_id"] for x in g.get("games", [])]
    if len(covered) != len(set(covered)):
        errs.append("duplicate game entries")
    for gid in covered:
        if gid not in ids:
            errs.append(f"games: unknown game_id {gid}")
    miss = mains - set(covered)
    if miss:
        errs.append(f"main games without an entry: {sorted(miss)}")
    if g.get("format") != FORMAT:
        errs.append(f"format must be {FORMAT}")
    info = {x["id"]: x for x in f["games"]}
    for e in g.get("games", []):
        gid = e.get("game_id")
        for k in ("best", "why", "pros", "cons", "versions", "requires"):
            if k not in e:
                errs.append(f"game {gid}: missing {k}")
        vs = e.get("versions") or []
        if not vs:
            errs.append(f"game {gid}: versions is empty (list the one release, marked best)")
            continue
        bests = [v for v in vs if v.get("best")]
        if len(bests) != 1:
            errs.append(f"game {gid}: exactly one version must have best: true")
        elif bests[0].get("name") != (e.get("best") or {}).get("name"):
            errs.append(f"game {gid}: best.name must match the version marked best")
        x = info.get(gid) or {}
        if (x.get("remakes") or x.get("remake_of")) and len(vs) < 2:
            errs.append(f"game {gid}: has a remake/original in the data, so compare at least 2 versions")
        if len(vs) > 1:
            for v in vs:
                if not (v.get("pros") or v.get("cons")) or not v.get("verdict"):
                    errs.append(f"game {gid}: version {v.get('name')!r} needs pros/cons against the others and a verdict")
        for k in ("tips", "fun_facts"):
            if k in e and not (isinstance(e[k], list) and all(isinstance(t, str) for t in e[k])):
                errs.append(f"game {gid}: {k} must be a list of strings")
        for v in vs:
            for k in ("name", "platforms", "best", "pros", "cons", "verdict"):
                if k not in v:
                    errs.append(f"game {gid}: version {v.get('name')!r} missing {k}")
            for p in v.get("platforms", []):
                if p not in PLATFORMS:
                    errs.append(f"game {gid}: unknown platform {p!r}")
    ws = g.get("where_to_start") or {}
    if ws.get("game_id") not in ids:
        errs.append("where_to_start.game_id not in franchise")
    if "skip" in g or "avoid" in g:
        errs.append("skip/avoid belong in each game (game 'skip', version 'avoid'), not at the top level")
    for e in g.get("games", []):
        if e.get("skip") is not None and not (isinstance(e["skip"], str) and e["skip"].strip()):
            errs.append(f"game {e.get('game_id')}: skip must be null or a reason")
        for v in e.get("versions") or []:
            if v.get("avoid") and v.get("best"):
                errs.append(f"game {e.get('game_id')}: the best version can't be marked avoid")
    for sec in ("skip", "avoid"):
        for x in g.get(sec, []):
            if x.get("game_id") not in ids:
                errs.append(f"{sec}: unknown game_id {x.get('game_id')}")
    prefs = [o for o in g.get("orders", []) if o.get("preferred")]
    if len(prefs) == 1 and prefs[0].get("games"):
        pg = [x.get("game_id") for x in prefs[0]["games"]]
        first = next((i for i in pg if (info.get(i) or {}).get("type") == "main"), pg[0])
        if ws.get("game_id") != first:
            errs.append("where_to_start must be the first main game of the preferred order")
    if len(prefs) != 1:
        errs.append("exactly one order must have preferred: true")
    elif not prefs[0].get("preferred_why"):
        errs.append("the preferred order needs a preferred_why")
    entries = {e.get("game_id"): e for e in g.get("games", [])}
    norm = lambda t: re.sub(r"[^a-z0-9]", "", (t or "").lower())
    for o in g.get("orders", []):
        listed = [x.get("game_id") for x in o.get("games", [])]
        for gid in listed:
            if gid not in ids:
                errs.append(f"order {o.get('label')}: unknown game_id {gid}")
            elif gid not in entries:
                errs.append(f"order {o.get('label')}: game {gid} has no entry in games")
        titles = {norm(info[i]["title"]): i for i in listed if i in info}
        for i in listed:
            r = (info.get(i) or {}).get("remake_of")
            if r and norm(r) in titles and titles[norm(r)] != i:
                WARN.append(f"{name}: order {o.get('label')}: lists both {info[i]['title']} ({info[i]['year']}) and the game it remakes (fine only if both are worth playing)")
    text = json.dumps(g, ensure_ascii=False)
    links = len(set(re.findall(r"https?://[^\s)\"]+", text)))
    need = 3 if len(f["games"]) < 20 else 8 if len(f["games"]) < 60 else 12
    if len(f["games"]) >= 5 and links < need:
        errs.append(f"only {links} distinct source links; a franchise this size needs at least {need}")
    if "—" in text:
        errs.append("contains an em dash")
    for m in PERSONAL.finditer(text):
        errs.append(f"refers to a personal collection: ...{text[max(0, m.start() - 40):m.end() + 20]}...")
    return [f"{name}: {e}" for e in errs]


def main():
    done, legacy = {}, {}
    errs = []
    for p in guide_files():
        try:
            arr = json.loads(p.read_text())
        except Exception as ex:
            errs.append(f"{p.name}: invalid JSON ({ex})")
            continue
        for g in (arr if isinstance(arr, list) else [arr]):
            if g.get("format") != FORMAT:  # old format: still published, but listed by --todo for a rewrite
                legacy[g.get("id")] = g
                continue
            errs += check(g, p.name)
            done[g.get("id")] = g
    if "--todo" in sys.argv:
        todo = [f for f in DATA["franchises"] if f["id"] not in done]
        todo.sort(key=lambda f: -sum(1 for x in f["games"] if x["copies_you_have"]))
        for f in todo:
            print(f'{f["id"]}\t{f["franchise"]}\t{len(f["games"])} games')
        print(f"{len(todo)} to go, {len(done)} done", file=sys.stderr)
        return
    if WARN:
        print("warnings:\n  " + "\n  ".join(WARN))
    if errs:
        print("\n".join(errs))
        sys.exit(1)
    out = ROOT.parent / "site" / "guides.json"
    pub = {**legacy, **done}
    out.write_text(json.dumps({str(k): v for k, v in pub.items()}, ensure_ascii=False))
    print(f"ok: {len(done)} guides, plus {len(legacy)} in the old format still to rewrite -> {out}")


if __name__ == "__main__":
    main()

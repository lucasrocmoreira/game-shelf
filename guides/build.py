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
TOP = ["id", "franchise", "written_by", "written_on", "summary", "evolution", "where_to_start",
       "games", "orders", "skip", "avoid", "tips", "fun_facts", "uncertain"]
PERSONAL = re.compile(r"\byou own\b|\byour (copy|copies|library|collection|wii|switch|3ds|ps\d|steam deck|emudeck)\b"
                      r"|\byou'?re (playing|already)\b|\byou'?ve (played|finished)\b|\balready played\b", re.I)


def guide_files():
    return sorted(p for p in ROOT.glob("*.json") if p.name != "franchise_data.json")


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
    for e in g.get("games", []):
        for k in ("best", "why", "pros", "cons", "other_versions", "requires"):
            if k not in e:
                errs.append(f"game {e.get('game_id')}: missing {k}")
        for p in (e.get("best") or {}).get("platforms", []) + [p for o in e.get("other_versions", []) for p in o.get("platforms", [])]:
            if p not in PLATFORMS:
                errs.append(f"game {e.get('game_id')}: unknown platform {p!r}")
    ws = g.get("where_to_start") or {}
    if ws.get("game_id") not in ids:
        errs.append("where_to_start.game_id not in franchise")
    for sec in ("skip", "avoid"):
        for x in g.get(sec, []):
            if x.get("game_id") not in ids:
                errs.append(f"{sec}: unknown game_id {x.get('game_id')}")
    for o in g.get("orders", []):
        for x in o.get("games", []):
            if x.get("game_id") not in ids:
                errs.append(f"order {o.get('label')}: unknown game_id {x.get('game_id')}")
    text = json.dumps(g, ensure_ascii=False)
    if "—" in text:
        errs.append("contains an em dash")
    for m in PERSONAL.finditer(text):
        errs.append(f"refers to a personal collection: ...{text[max(0, m.start() - 40):m.end() + 20]}...")
    return [f"{name}: {e}" for e in errs]


def main():
    done = {}
    errs = []
    for p in guide_files():
        try:
            arr = json.loads(p.read_text())
        except Exception as ex:
            errs.append(f"{p.name}: invalid JSON ({ex})")
            continue
        for g in (arr if isinstance(arr, list) else [arr]):
            errs += check(g, p.name)
            done[g.get("id")] = g
    if "--todo" in sys.argv:
        todo = [f for f in DATA["franchises"] if f["id"] not in done]
        todo.sort(key=lambda f: -sum(1 for x in f["games"] if x["copies_you_have"]))
        for f in todo:
            print(f'{f["id"]}\t{f["franchise"]}\t{len(f["games"])} games')
        print(f"{len(todo)} to go, {len(done)} done", file=sys.stderr)
        return
    if errs:
        print("\n".join(errs))
        sys.exit(1)
    out = ROOT.parent / "site" / "guides.json"
    out.write_text(json.dumps({str(k): v for k, v in done.items()}, ensure_ascii=False))
    print(f"ok: {len(done)} guides -> {out}")


if __name__ == "__main__":
    main()

# How to write a franchise guide

Instructions for whoever writes the next guides (a Claude session, usually a scheduled one).
`mario.json` is the reference example: match its depth, tone and format.

## What a guide is

A feature in a specialist games magazine about one franchise. It is **completely independent of
any player's collection or progress**: never mention what someone owns, plays or has finished.
For each game it names the best version available anywhere, and why. The app adds the personal
side itself (what Lucas owns, what he should play next).

## Inputs

- `guides/franchise_data.json`: every franchise, with its games (`id`, `title`, `year`, `type`
  main/spin-off, `sub_series`, `remakes`, `remake_of`, `score`). Use it only for the game list,
  the `game_id`s and the scores. Ignore `copies_you_have`, `status`, `app_*` and `player`.
- `python3 guides/build.py --todo` lists franchises without a guide, biggest first.

## Research

Use web search as much as it helps, scaled to the franchise:
- Big franchises with many ports and remakes (Mega Man, Pokémon, Zelda, Final Fantasy, Sonic...):
  check every version difference that would change a reader's pick: remakes vs originals,
  collections (which versions they're based on, what's cut or added, emulation quality, input lag),
  censorship or localisation changes, missing content, frame rate and resolution, accessories.
- Small franchises (1 to 5 games, one version each): a few checks are enough.
- Prefer reviews and comparisons from Nintendo Life, Digital Foundry, Eurogamer, GameSpot, IGN,
  Nintendo World Report, Hardcore Gaming 101, PCGamingWiki (PC ports), official store pages and
  wikis such as Mario Wiki, Bulbapedia, The Cutting Room Floor.
- Put a source URL in the text (in parentheses) for any non-obvious claim. Aim for 5+ links in a
  big guide. Don't state anything you couldn't confirm; put real doubts in `uncertain`.
- Current state of the world matters: which versions are still sold, recent remasters and
  Switch 2 Editions, delisted collections, dead online services. Today's date counts.

## Coverage

- One entry in `games` for **every main game** of the franchise (`type` = "main"). `build.py`
  fails if one is missing.
- Plus notable spin-offs (good scores, cult classics, important to the series). Skip trivial ones.
- A remake that has its own `game_id` gets a short entry pointing to the main entry's verdict.
- Minor games get short entries (one pro, one con); important games get full ones.

## Format

`guides/<franchise-slug>.json`: a JSON array with one object:

```
{ "id": <franchise id>, "franchise": "<name>", "written_by": "Claude", "written_on": "YYYY-MM-DD",
  "summary": "2-3 sentences on what the franchise is and how its parts relate.",
  "evolution": [ {"period": "1987–1994", "title": "...", "text": "2-3 sentences"} ],   // 3-6 eras
  "where_to_start": {"game_id": N, "why": "the best first game for someone who has played nothing"},
  "games": [ { "game_id": N,
      "best": {"name": "Title (Platform)", "platforms": ["SNES"]},
      "why": "what the game is and why this version",
      "pros": ["specific to this game/version"], "cons": ["specific"],
      "other_versions": [ {"name": "...", "platforms": ["GBA"], "verdict": "when it's the better pick"} ],
      "requires": null or "accessory / language / control requirement" } ],
  "orders": [ {"kind": "release|story|newcomer|mechanics|<other>", "label": "...", "why": "...",
               "games": [ {"game_id": N, "note": null or "short"} ] } ],    // 2-4 orders
  "skip": [ {"game_id": N, "why": "..."} ],
  "avoid": [ {"game_id": N, "version": "the specific bad version", "why": "..."} ],
  "tips": ["practical, specific"], "fun_facts": ["true, sourced if obscure"],
  "uncertain": ["what you couldn't confirm"] }
```

Platform names: NES, SNES, Game Boy (includes Game Boy Color), GBA, N64, GameCube, Wii, Wii U, DS,
3DS, Switch, Switch 2, Virtual Boy, Arcade, Mobile, PS1, PS2, PS3, PS4, PS5, PSP, PS Vita, Steam
(PC releases), Genesis, Master System, Game Gear, Saturn, Dreamcast, Sega CD, 32X, Xbox, Xbox 360,
Xbox One, Xbox Series, TurboGrafx-16, Neo Geo, MSX, DOS, Amiga, Other.

Include a `story` order when the franchise has a story to follow, and a `release` order always.

## Style

- Plain, direct English; no em dashes; no hype words.
- Every pro and con must be specific to that game or version. If a sentence would fit any game,
  cut it. No repeated boilerplate lines.
- Give a clear verdict for each game; say when the original is better than the remake.

## Publish

1. `python3 guides/build.py` (fix every error it reports; it also writes `site/guides.json`).
2. Commit `guides/*.json` and `site/guides.json`, then push:
   `for i in 1 2 3 4; do git pull -q --rebase && git push -q && break; sleep 8; done`
   If `git pull --rebase` conflicts on `site/guides.json`, rerun `build.py` and commit again.
3. Don't change anything else in the repo.

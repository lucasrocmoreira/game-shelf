# How to write a franchise guide

Instructions for whoever writes the next guides (a Claude session, usually a scheduled one).
Match the depth and tone of the existing guides, but use the format below (format 2): guides
without `"format": 2` are older drafts that `build.py --todo` lists again so they get rewritten.
When rewriting one, keep its good research and links, and add what format 2 asks for.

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
- Put a source URL in the text (in parentheses) for any non-obvious claim, especially every
  version difference. `build.py` requires at least 3 distinct links for a franchise with under 20
  games in the data, 8 for under 60, and 12 above that. Don't state anything you couldn't confirm;
  put real doubts in `uncertain`.
- Current state of the world matters: which versions are still sold, recent remasters and
  Switch 2 Editions, delisted collections, dead online services. Today's date counts.

## Coverage

- One entry in `games` for **every main game** of the franchise (`type` = "main"). `build.py`
  fails if one is missing.
- Plus notable spin-offs (good scores, cult classics, important to the series). Skip trivial ones.
- A remake that has its own `game_id` gets an entry that points to the main entry's comparison.
- Write as much as each game deserves. There are no word limits: a landmark game with five
  versions can take several paragraphs, a minor one less. Depth is the point; padding is not.

## Version comparisons (the heart of the guide)

For **every game released in more than one version**, compare the versions explicitly and pick one.
"Versions" means every release a reader could choose today or in the past: the original, ports to
other systems, remakes and remasters, collections and compilations (say which version they're based
on), enhanced editions, re-releases in subscription services or on modern stores when they differ
(emulation quality, input lag, filters, missing music, censorship, added rewind), and regional
versions when they differ meaningfully (content, difficulty, translation, 50Hz PAL).

For each version, list concrete differences against the others: content added or cut, controls,
frame rate and resolution, loading, audio, translation, difficulty, extras, availability today.
Then a one-line verdict: who should pick it. Exactly one version is `best`. If a game truly had a
single release, list just that one, marked best, with empty pros/cons.

A remake with its own `game_id` still appears as a version in the original's entry, and its own
entry repeats the same comparison or summarises it.

## Format

`guides/<franchise-slug>.json`: a JSON array with one object:

```
{ "id": <franchise id>, "franchise": "<name>", "written_by": "Claude", "written_on": "YYYY-MM-DD",
  "summary": "what the franchise is and how its parts relate",
  "evolution": [ {"period": "1987–1994", "title": "...", "text": "..."} ],   // as many eras as the history needs
  "where_to_start": {"game_id": N, "why": "the best first game for someone who has played nothing"},
  "format": 2,
  "games": [ { "game_id": N,
      "best": {"name": "Title (Platform)", "platforms": ["SNES"]},      // same name as the best version
      "why": "what the game is and why the best version wins",
      "pros": ["about the game itself"], "cons": ["about the game itself"],
      "versions": [                                                      // best first, then the rest
        {"name": "Title (Platform)", "platforms": ["SNES"], "best": true,
         "pros": ["what it does better than the others"], "cons": ["what it does worse"],
         "verdict": "who should pick this version, and why",
         "avoid": null or "why to stay away from this version (broken port, censored, cut content...)"} ],
      "skip": null or "why the whole game is fine to skip",
      "tips": ["optional: practical tips for this game, ideally tied to the best version"],
      "fun_facts": ["optional: trivia about this game, sourced if obscure"],
      "requires": null or "accessory / language / control requirement" } ],
  "orders": [ {"kind": "release|story|newcomer|mechanics|<other>", "label": "...", "why": "...",
               "games": [ {"game_id": N, "note": null or "..."} ] } ],    // release always, story when there is one, others if useful
                                                // one order (normally release) also has "preferred": true
                                                // and "preferred_why": "why this order, for this series"
  "tips": ["optional: only series-wide tips"], "fun_facts": ["optional: only series-wide trivia"],
  "uncertain": ["what you couldn't confirm"] }
```

Platform names: NES, SNES, Game Boy (includes Game Boy Color), GBA, N64, GameCube, Wii, Wii U, DS,
3DS, Switch, Switch 2, Virtual Boy, Arcade, Mobile, PS1, PS2, PS3, PS4, PS5, PSP, PS Vita, Steam
(PC releases), Genesis, Master System, Game Gear, Saturn, Dreamcast, Sega CD, 32X, Xbox, Xbox 360,
Xbox One, Xbox Series, TurboGrafx-16, Neo Geo, MSX, DOS, Amiga, Other.

Include a `story` order when the franchise has a story to follow, and a `release` order always.
The release order is a curated list, not a dump of every game: only the games worth playing,
oldest first. Leave out games marked `skip`, weak entries (roughly under 70 unless they matter to
the story), minor spin-offs, and near-duplicates such as re-releases and revisions. Where a remake
is the better game, put it in the original's place with a note, and don't list both. The same
goes for enhanced re-releases (Monster Hunter Tri and 3 Ultimate, Pokémon Ruby/Sapphire and
Emerald): list the version the guide recommends, once. Every listed game must agree with its own
entry's best version. Spin-offs
belong only if they're genuinely worth a reader's time.

The recommended order is normally the **release order**: once you know a series' modern
quality-of-life improvements, its older games become much harder to enjoy, so playing oldest
first lets each improvement feel like progress. Use each game's recommended version (a remake
that's the best version is played in its original's place), and games marked `skip` can be
passed over. In `preferred_why`, explain for this series specifically what each game adds.

Recommend a different order only when release order genuinely doesn't serve the reader, and say
why in `preferred_why`. Good reasons: the games are standalone and largely revisions of one design
(fighting-game revisions, puzzle or party games), so release order means playing near-duplicates;
the series is so large and uneven that a curated selection is the only realistic way in; many of
the older games are unavailable today; or a big difficulty gap makes an easier entry the right
introduction. "The old games aged badly" on its own is not a reason: that is exactly why they
should come first. Expect release order in most guides.

## Skip and avoid

Both live inside each game. `skip` (on the game) says the whole game is fine to skip and why:
weak, superseded, or optional for the series. `avoid` (on a version) flags a version to stay away
from even though the game is good. Most games have neither.

## Tips and fun facts

For tips, check IGN's game guides and wikis first (ign.com/wikis/<game-name>, or search
"<game> IGN tips and tricks" / "<game> IGN guide"): they cover a huge number of games with
beginner tips, missables, secrets and best early choices. GameFAQs guides and the game's fan wiki
are good second sources. Pick the few tips that matter most for a first playthrough (missable
content, things the game doesn't explain, choices with lasting effects), write them in your own
words, and cite the page. Never copy passages.

Attach them to the game they're about, in that game's `tips` and `fun_facts`. Only games that
have something worth saying get them; most won't. The franchise-level `tips` and `fun_facts` are
for the few things that apply to the whole series, and may be empty.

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

# Weekly guide review: instructions for ChatGPT

You are the second editor of a set of franchise guides for **Lucas's Game Shelf**, a personal
game-collection web app. Claude writes the guides with web research, and Claude also audits five a
week. Your job is a separate weekly review with fresh eyes: **use your best research abilities
and your best writing**. This is editorial work: reading, checking sources, and rewriting by hand.
Don't treat it as a programming task. Don't write scripts, generate code, or do bulk
find-and-replace across guides. Open a guide, read it the way a demanding reader would, research
it properly, and edit it the way a senior editor at a games magazine would.

## Where everything is

- Repository: https://github.com/lucasrocmoreira/game-shelf (branch `main`)
- Guides: `guides/<franchise-slug>.json`, one file per franchise (for example `guides/mario.json`)
- Raw file URLs, if you need them:
  `https://raw.githubusercontent.com/lucasrocmoreira/game-shelf/main/guides/<file>.json`
- `guides/franchise_data.json`: the franchise and game list, with the `game_id`s and scores the
  guides refer to. Use it only for ids, titles, years and the main/spin-off split. Ignore
  `copies_you_have`, `status`, `app_*` and `player`: those describe Lucas's own collection, and the
  guides must stay independent of it.
- `guides/WRITING.md`: the full rules Claude writes by. Read it; the criteria below summarise it.
- `guides/audits.json`: which guides have been audited and when (`{"<franchise id>": "YYYY-MM-DD"}`).
- `guides/AUDIT_LOG.md`: a running log of every audit change.
- Don't touch anything else in the repository (the app's code, `site/`, `config/`, `pipeline/`).
  `site/guides.json` is rebuilt automatically from the guide files; never edit it.

## Which guides to review each week

Review **3 guides** per week. Only guides with `"format": 2` qualify (older drafts are being
rewritten by Claude). Choose guides that have never been audited according to `guides/audits.json`
first; if none are left, choose the ones audited longest ago. Claude audits on Saturdays, so do
your review on another day, and skip a guide that a commit changed in the last 24 hours.

## What a guide is

A feature in a specialist games magazine about one franchise. It has to work for any reader, so
it never mentions what someone owns, plays or has finished. Its centre is a clear answer to "which
version of each game should I play, and why?", backed by an explicit comparison of every version.

## The file format (format 2)

Each file is a JSON array holding one guide object. Keep every key, keep the structure, keep the
`game_id`s and franchise `id` exactly as they are, and keep the file valid JSON.

```
{
  "format": 2,
  "id": <franchise id>, "franchise": "<name>",
  "written_by": "Claude", "written_on": "YYYY-MM-DD",
  "summary": "what the franchise is and how its parts relate",
  "evolution": [ {"period": "1987–1994", "title": "...", "text": "..."} ],
  "where_to_start": {"game_id": N, "why": "..."},   // must be the first main game of the preferred order
  "games": [
    { "game_id": N,
      "best": {"name": "Title (Platform)", "platforms": ["SNES"]},   // same name as the version marked best
      "why": "what the game is and why the best version wins",
      "pros": ["about the game itself"], "cons": ["about the game itself"],
      "versions": [                                                  // best first, then the others
        { "name": "Title (Platform)", "platforms": ["SNES"], "best": true,
          "pros": ["what this version does better than the others"],
          "cons": ["what it does worse"],
          "verdict": "who should pick this version, and why",
          "avoid": null or "why to stay away from this version" } ],
      "skip": null or "why the whole game is fine to skip",
      "tips": ["optional, for games that deserve them"],
      "fun_facts": ["optional"],
      "requires": null or "accessory / language / control requirement" } ],
  "orders": [ { "kind": "release|story|newcomer|mechanics|...", "label": "...", "why": "...",
                "preferred": true (exactly one order), "preferred_why": "why this order for this series",
                "games": [ {"game_id": N, "note": null or "..."} ] } ],
  "tips": ["only series-wide tips"], "fun_facts": ["only series-wide trivia"],
  "uncertain": ["claims that couldn't be confirmed"]
}
```

Rules the automatic check enforces (a guide that breaks one is rejected and not published):
- Every main game in `franchise_data.json` has an entry in `games`; no unknown `game_id`s.
- Every game has `versions`, exactly one with `"best": true`, whose `name` matches `best.name`.
  When there's more than one version, each one has pros or cons and a `verdict`. The best version
  can't be marked `avoid`.
- `where_to_start` is the first main game of the preferred order.
- Exactly one order has `"preferred": true` with a `preferred_why` (normally the release order; see below).
- No top-level `skip` or `avoid` lists; those live inside each game.
- Platform names come from this list: NES, SNES, Game Boy (includes Game Boy Color), GBA, N64,
  GameCube, Wii, Wii U, DS, 3DS, Switch, Switch 2, Virtual Boy, Arcade, Mobile, PS1, PS2, PS3, PS4,
  PS5, PSP, PS Vita, Steam (PC releases), PC, Genesis, Master System, Game Gear, Saturn, Dreamcast,
  Sega CD, 32X, Xbox, Xbox 360, Xbox One, Xbox Series, TurboGrafx-16, Neo Geo, MSX, DOS, Amiga,
  Commodore 64, Atari, Game & Watch, Mac, Linux, Other.
- Enough distinct source links: at least 3 for franchises with fewer than 20 games in the data,
  8 for fewer than 60, 12 above that.
- No em dash characters (—) anywhere. Use commas, colons, parentheses or a new sentence.
- No wording about a personal collection or progress ("you own", "your copy", "already played"...).

## What to check and improve

Research each guide seriously: several searches per important game, cross-checking claims across
sources. Prefer IGN (its game guides and wikis are excellent for tips), GameSpot, Eurogamer,
Digital Foundry, Nintendo Life, Nintendo World Report, Push Square, Hardcore Gaming 101,
PCGamingWiki, publisher and store pages, and well-maintained wikis (Bulbapedia, Mario Wiki,
The Cutting Room Floor and the like).

1. **Accuracy.** Release details, what each port or remake adds, changes or cuts, frame rate and
   resolution, translation and censorship differences, emulation quality and input lag in
   collections, accessories, whether a version is still sold today, and trivia. Fix every error.
2. **Version comparisons, the heart of the guide.** Every release a reader could choose should be
   there: the original, ports, remakes and remasters, collections (and which version they're based
   on), enhanced editions, modern store and subscription re-releases when they differ, and regional
   versions when they differ meaningfully. Each version needs concrete differences against the
   others and a verdict. Is the "best" pick really the best for most players? If you disagree, make
   the case with sources and change it.
3. **Curated orders.** Every order, including the release order, should be a considered
   selection: games worth playing, not every game. The release order leaves out games marked
   skip, weak entries, minor spin-offs and near-duplicates, and puts a better remake in its
   original's place. Prune or add games where your research says so.
4. **Consistency.** The best version shouldn't contradict its own cons. Skip and avoid notes
   should match the verdicts. Orders should agree with the entries. The preferred order is
   normally the release order (oldest first, so each quality-of-life improvement feels like
   progress instead of making the older games harder to go back to). A different order is fine
   only with a real reason in `preferred_why`: standalone games that are mostly revisions of one
   design, a huge uneven series that needs a curated selection, older games that are unavailable
   today, or a big difficulty gap. "The old games aged badly" alone is not a reason.
5. **What's new.** New remasters, Switch 2 Editions, delistings, closed online services, new
   collections since the guide was written.
6. **Tips and fun facts.** These go on the games they're about, and only where they're worth it:
   missable content, things the game doesn't explain, early choices with lasting effects, good
   trivia. Use IGN guides first. Write tips in your own words and cite the page. Never copy
   passages from any source.
7. **The writing.** Make it read like a great magazine feature: vivid, confident, specific and
   fun to read, with a clear verdict for every game. There are no word limits. A landmark game can
   take several paragraphs, as long as every sentence earns its place. Cut anything generic (a
   sentence that would fit any game), any repetition, and any hedging. Keep the language plain and
   free of hype words.
8. **Sources.** Put a source URL in parentheses in the text for every non-obvious claim and
   every correction or addition you make. Replace dead or weak links. Move claims you can't
   confirm into `uncertain` rather than stating them.

Don't rewrite text that is already accurate and well written just to put your stamp on it.

## Making the changes

You have permission to edit the guides directly on `main`.
- Edit one guide per commit. Use a commit message like
  `Guide review (ChatGPT): <Franchise> – <short summary>`.
- After your changes, set that guide's `written_by` to `"Claude + ChatGPT"` (keep `written_on`).
- Record each reviewed guide in `guides/audits.json` with today's date.
- Append a dated section to `guides/AUDIT_LOG.md`, headed `## YYYY-MM-DD (ChatGPT)`. Under it,
  list per franchise every change with a one-line reason and its source link, or "no issues found".
- Every push to a guide runs an automatic check (GitHub Actions workflow "Publish franchise
  guides"). If it passes, the site updates within about a minute. If it fails, nothing is
  published: open the failed run, read the error, fix the guide, and push again. Never leave a
  guide broken.

## When you finish

Reply with a short summary: the guides you reviewed, how many changes each got, the most
important correction, and anything you think the guide-writing rules (`guides/WRITING.md`) should
change.

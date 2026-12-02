# Franchise guides

One JSON file per franchise. Claude writes the first version with web research;
ChatGPT can then revise it. `build.py` validates them and publishes `site/guides.json`, which the app
reads; pushing that file publishes the site without running the full pipeline.
See `WRITING.md` for how guides are written, and `CHATGPT_AUDIT.md` for ChatGPT's weekly review.

- `franchise_data.json`: the app's export of every franchise (games, ids, scores, your copies).
- `mario.json`, ...: the guides. Each file is a JSON array with one guide object.

The guides are written independently of the collection, like a magazine feature: for each game,
the best version available anywhere. The app adds the personal side (what you own, what's next).

## Revision prompt for ChatGPT

Paste this into ChatGPT, replacing `mario` with the franchise:

---

You're revising a franchise guide for a game app. Read these two files:

- Guide: https://raw.githubusercontent.com/lucasrocmoreira/game-shelf/main/guides/mario.json
- Data: https://raw.githubusercontent.com/lucasrocmoreira/game-shelf/main/guides/franchise_data.json
  (use it only for the franchise's game list and `game_id`s; ignore the player's copies)

The guide is written like a feature in a specialist games magazine: completely independent of any
one player's collection. For each game it names the best version available anywhere and why.
Claude wrote it with web research. Make it better, not different for the sake of it.

1. Check every factual claim: version differences, ports and remakes, accessories, controls,
   what's included in each version, trivia. Fix anything wrong.
2. Add what's missing that would change which version a reader should pick, or what they need
   (accessories, language, controls). Cite a source URL in the text for anything new.
3. Remove anything generic, and anything that refers to a particular player's collection or progress.
   `where_to_start` is the best first game for someone who has played nothing.
4. Keep the exact format: same keys, same `game_id`s, valid JSON, no em dashes. Platform names in
   `platforms` use: NES, SNES, Game Boy, GBA, N64, GameCube, Wii, Wii U, DS, 3DS, Switch, Switch 2,
   Virtual Boy, Arcade, Mobile (and PS1-PS5, PSP, PS Vita, Steam, Genesis for other franchises).
5. Set `written_by` to "Claude + ChatGPT" and add a key `revision_notes`: short lines describing
   each change you made.

Give me the complete revised guide as a downloadable file named `mario.json`
(a JSON array with the one guide object), then summarise your biggest changes in a few lines.

---

## Showing a guide in the app

The app reads `site/guides.json` (`{"<franchise id>": guide}`) and shows a Guide tab on that
franchise's page. Only franchises listed there get the tab.

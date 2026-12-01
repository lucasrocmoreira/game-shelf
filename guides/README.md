# Franchise guides (draft, not used by the app yet)

One JSON file per franchise. Claude writes the first version with web research;
ChatGPT then revises it. Nothing in `site/` reads these files yet.

- `franchise_data.json`: the app's export of every franchise (games, ids, scores, your copies).
- `mario.json`, ...: the guides. Each file is a JSON array with one guide object.

Note: the export lists each game's copies but not every collection. For example, it shows
Super Mario 64, Sunshine and Galaxy without saying they're from your Super Mario 3D All-Stars;
the guides use your full library where that matters.

## Revision prompt for ChatGPT

Paste this into ChatGPT, replacing `mario` with the franchise:

---

You're revising a franchise guide for my personal game app. Read these two files:

- Guide: https://raw.githubusercontent.com/lucasrocmoreira/game-shelf/main/guides/mario.json
- Data: https://raw.githubusercontent.com/lucasrocmoreira/game-shelf/main/guides/franchise_data.json
  (find the franchise with the same `id`; `player` explains how I play)

Claude wrote the guide with web research. Your job is to make it better, not to rewrite it for the sake of it.

1. Check every factual claim: port differences, accessories, controls, what's included in each version,
   trivia. Fix anything wrong, and say what you fixed.
2. Add what's missing that would change what I play or how: better version choices, requirements
   (accessories, language, controls), important tips. Cite a source URL in the text for anything new.
3. Remove or rewrite anything generic (a sentence that would fit any game).
4. Write the guide so it never goes stale: don't mention what I've played or am playing.
   `where_to_start` is the best first game for someone who has played nothing in the series.
   (The app shows my own next game live, with this guide's version advice attached.)
5. Keep the exact format: same keys, same `game_id`s from the data file, valid JSON, no em dashes.
   Don't drop owned games from `versions`. Order kinds may include extra ones like `rpg`.
6. Set `written_by` to "Claude + ChatGPT" and add a key `revision_notes`: a list of short lines
   describing each change you made.

Give me the complete revised guide as a downloadable file named `mario.json`
(a JSON array with the one guide object), then summarise your biggest changes in a few lines.

---

## Showing a guide in the app

The app reads `site/guides.json` (`{"<franchise id>": guide}`) and shows a Guide tab on that
franchise's page. Only franchises listed there get the tab.

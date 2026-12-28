# BBScalc

Shows your hive of Bee Swarm Simulator. **Collect data** plays a macro in the game that reads every bee,
with its numbers, beequip and hive combo. You can also fill in a hive yourself: click a slot, or the
tab Edit on the card of a bee. Character > Honey shows your total honey over time.

[Download the newest version](https://github.com/bartm6/BSScalc/releases/latest/download/BBScalc.zip),
open the zip and start BBScalc.exe. After that it finds new versions by itself.


## Commands

Use these in a terminal in this folder. They need Git and Node.js, and nothing else.

| Command | What it does |
| --- | --- |
| `npm run deploy` | Publishes what is in this folder as the next version |
| `npm run return` | Lists the versions you can go back to |
| `npm run return 0.05` | Puts version 0.05 back in this folder. `last` and `previous` work too |
| `npm run check` | Looks for mistakes, without publishing anything |
| `npm run dev` | Starts BBScalc from these files. Needs Python 3.13 from python.org |
| `npm run build` | Makes dist/BBScalc.exe. Needs Python 3.13 from python.org |

**The first time** you only need `npm run deploy`. It connects the folder to this repository by itself.

**What deploy does:** it counts the version up (0.01, 0.02 ... 0.99, 0.100), saves the files on GitHub, and
then GitHub checks the code, makes BBScalc.exe and tries it. Only when all of that works, the version is
published and gets its tag. When it doesn't, nobody gets it. Fix it and run `npm run deploy` again.

**Going back:** `npm run return 0.05` only changes this folder, so you can try it first. `npm run deploy`
then publishes it as a new version. Changes that you didn't save are put aside with `git stash`.

The branch [activity-log](https://github.com/bartm6/BSScalc/tree/activity-log/log) says what happened and when.


## Updates

BBScalc looks at the releases page when it starts, and every half hour after that. When there is a newer
version, a button at the top downloads it and starts it. That only works while this repository is public.
The version and its date are in app-version.json. Only `npm run deploy` changes that file.


## What is where

| File | What it is |
| --- | --- |
| bbscalc/window.py | The window: the tabs, the messages and Collect data |
| bbscalc/theme.py | The colours and fonts, measured on the menus of the game |
| bbscalc/widgets.py | Frames, buttons, tabs, counters and the red and blue messages, like in the game |
| bbscalc/hive.py | Draws the hive and its combos |
| bbscalc/side.py | What is next to the hive: a card, or a list to choose from |
| bbscalc/cards.py | The card of a bee and of a beequip |
| bbscalc/pickers.py | The lists of bees, mutations and beequips |
| bbscalc/combos.py | Collectables > Hive combos: how a card of a combo looks |
| bbscalc/grid.py | Cards that are equally big, open under the mouse and stay open after a click |
| bbscalc/combos.json | All hive combos: name, bees, mutation, what they do and the reward |
| bbscalc/pictures/combos/ | The icons of the hive combos |
| bbscalc/pictures/rewards/ | The icons of the rewards |
| bbscalc/honey_tab.py | Character > Honey |
| bbscalc/honey.py | Reads your honey and keeps the readings |
| bbscalc/overlay.py | What you see on top of the game while the macro runs |
| bbscalc/facts.py | What the program knows about bees, mutations and beequips |
| bbscalc/runner.py | Plays the macro in the background |
| bbscalc/macro.py | Checks the macro and runs it |
| bbscalc/tools.py | Every word a macro can use |
| bbscalc/reader.py | Reads text and faces from the screen |
| bbscalc/comb.py | Finds the hive on the screen, and which slots are unlocked |
| bbscalc/game.py | The Roblox window, keys and mouse |
| bbscalc/update.py | Finds and installs a newer version |
| macros/ | The macro |
| build/ | Makes BBScalc.exe |
| scripts/release/ | The commands deploy and return, and the activity log |
| tests/ | What gets checked before a version is published |

What it remembers is in `%LOCALAPPDATA%\BBScalc`: your hive, your honey, log.txt and photos of what went
wrong. None of that is in this repository.


## Hive combos

One combo in combos.json looks like this. Leave `mutation` out when the bees don't need one.

```json
{"name": "Rock Star", "bees": ["Gifted Vector", "Gifted Spicy", "Gifted Buoyant", "Gifted Music", "Gifted Music"],
 "mutation": "Critical Chance", "does": ["Melody grants +25% Super-Crit Power"], "reward": "Star Jelly", "amount": 1}
```

The icons are png files with the name of the combo or the reward, but without signs such as `'` and `!`. So
"Frog's Farewell" is `Frogs Farewell.png`. On the icons of the combos one bee is always 64 pixels high, so that
the bees are equally big on every card.


## The macro

`macros/Read my hive.txt` looks like Python, but only has the words from tools.py. It can press keys, move the
mouse and look at the Roblox window, and nothing else.

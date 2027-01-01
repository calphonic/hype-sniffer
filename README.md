# HypeSniffer
*Something smells sponsored.* 🐸

**Picks. Pics. Prices. No BS.**

## What it does
Finds what to buy. It checks real owner experience, long-term failures, safety
and paid influence, then gives up to 5 picks with a photo, store prices and
research links, or tells you not to buy.

There are two versions: **[Claude](claude/)** and **[ChatGPT](chatgpt/)**. The research method is the same.

## Install in Claude
1. Turn on code execution: Settings > Capabilities, "Code execution and file
   creation". Then click [HypeSniffer.zip](claude/HypeSniffer.zip) and "Download raw
   file". Don't unzip it.
2. In Claude, open Plugins, choose Add, then Upload plugin, and pick the zip.
   If you see Customize instead: Customize > Skills > + > Create skill > Upload
   a skill. ([Claude's help page](https://support.claude.com/en/articles/12512180-use-skills-in-claude))
3. Start a new chat and say: sniff this: (what you want to buy)

For ChatGPT, follow [chatgpt/README.md](chatgpt/README.md).

## Commands
- sniff this / sniff this for me / check on a product for me
- sniff these: compare products
- sniff the market: find the best in a category
- /sniff followed by anything
- details / compare these / why this one?
- make it pretty: the same results as a card page (photos open as links)
- Or just ask in your own words: "what are the 5 best air fryers?"
- #quick: 5 to 8 sources, 3+ websites, up to 3 picks
- Normal: 9 to 15 sources, 5+ websites, up to 5 picks
- #deep: 15 to 30 sources, 7+ websites, up to 5 picks
- Options: #quick #deep #durability #value #budget $500

### /sniff in Claude Code
Copy the `claude/hype-sniffer` folder into `~/.claude/skills/`. Then create
`~/.claude/skills/sniff/SKILL.md` containing:

```markdown
---
name: sniff
description: Shortcut for the hype-sniffer skill.
argument-hint: what you want to buy
disable-model-invocation: true
---

Use the hype-sniffer skill for this request: $ARGUMENTS

If the request above is empty, reply only: What are we sniffing out today?
```

In the Claude and ChatGPT apps there is no custom `/sniff` command. Typing it
may open the app's own menu instead of sending it. Use "sniff this" there.

## Status
Version 3.5.1. Early release, check sources. Not yet tested inside the Claude or ChatGPT apps.
Photos, prices and links depend on what the app can open.

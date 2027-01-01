# HypeSniffer
*Something smells sponsored.* 🐸

**Picks. Pics. Prices. No BS.**

## What it does
Finds what to buy. It checks real owner experience, long-term failures, safety
and paid influence, then gives up to 5 picks with a photo, store prices and
research links, or tells you not to buy.

## Install in Claude
1. Turn on code execution: Settings > Capabilities, "Code execution and file
   creation". Then click [hype-sniffer.zip](hype-sniffer.zip) and "Download raw
   file". Don't unzip it.
2. In Claude, open Plugins, choose Add, then Upload plugin, and pick the zip.
   If you see Customize instead: Customize > Skills > + > Create skill > Upload
   a skill. ([Claude's help page](https://support.claude.com/en/articles/12512180-use-skills-in-claude))
3. Start a new chat and say: sniff this: (what you want to buy)

For ChatGPT, follow [CHATGPT.md](CHATGPT.md).

## Commands
- sniff this / sniff this for me / check on a product for me
- sniff these: compare products
- sniff the market: find the best in a category
- /sniff followed by anything
- details / compare these / why this one?
- Where code can run, results come as a card page with the photos built in; if a photo cannot be downloaded, it stays a link
- make it pretty: rebuild that card page
- Or just ask in your own words: "what are the 5 best air fryers?"
- Options: #quick #deep #durability #value #budget $500

### /sniff in Claude Code
Copy the `hype-sniffer` folder into `~/.claude/skills/`. Then create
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
Version 2.2.2. Early release, check sources. Not yet tested inside the Claude or ChatGPT apps.
Photos, prices and links depend on what the app can open.

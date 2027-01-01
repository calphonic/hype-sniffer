# HypeSniffer
**Something Smells Sponsored**

Product research that checks real owner experience, long-term failures and paid
influence, then gives up to 3 picks, or tells you not to buy.

## Install in Claude
1. Turn on code execution: Settings > Capabilities, "Code execution and file
   creation".
2. Click [HypeSniffer.zip](HypeSniffer.zip), then "Download raw file". Don't
   unzip it.
3. In Claude, open Plugins, choose Add, then Upload plugin, and pick the zip.
   If you see Customize instead: Customize > Skills > + > Create skill > Upload
   a skill. ([Claude's help page](https://support.claude.com/en/articles/12512180-use-skills-in-claude))
4. Start a new chat and say: sniff this: (product name)

## Install in ChatGPT
Follow [CHATGPT.md](CHATGPT.md).

## Commands
- sniff this: research a product
- sniff these: compare products
- sniff the market: find the best in a category
- Options: #quick #deep #durability #value #budget $500

"vett this", "vett these", "vett the market" and "check on a product for me"
work too.

## What's in this repo
You only need the zip (Claude) or CHATGPT.md (ChatGPT). The rest is source.

| File or folder | What it is |
| --- | --- |
| `HypeSniffer.zip` | The skill, ready to upload |
| `CHATGPT.md` | ChatGPT setup steps |
| `hypesniffer/` | The same skill, unzipped, for reading or editing |
| `tests/` | Checks for the scripts, for anyone changing them |

## Status
Early release, not yet tested inside Claude or ChatGPT. It can be wrong. Open
the sources before you buy.

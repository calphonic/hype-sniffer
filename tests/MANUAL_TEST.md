# Manual tests

## Live behavior (none of these has been run in the apps)
Send each in a new chat with the skill installed, except the last, which follows the first.

1. `/sniff best TV under $750`: every pick costs $750 or less including known shipping; up to 5 picks; photos or "photo unavailable"; working store links.
2. `/sniff I need a smart TV under $900 around 75 inches`: $900 is a hard limit, 75 inches is flexible and any other size is called out; no re-asking.
3. `/sniff I need a dishwasher that will last`: long-term owner and repair evidence leads; at most 3 questions.
4. `/sniff`: the reply is "What are we sniffing out today?"
5. `Why number one over number two?`: full reasons with sources, requirements remembered.

6. Without the word "sniff", in new chats: `What are the top 5 air fryers?`, `Most effective carpet stain remover?`, `Which dishwasher is quietest?` should each use the skill. `What is the best way to learn Spanish?` should not.

7. On a phone, check the layout of any answer above: a short take, one card per pick with the photo on top, a store table with working links, an at-a-glance table, then the follow-ups.

8. After any answer, say `make it pretty` in the phone app: a card page appears, cards scroll downward, store and photo links open, and prices match the chat answer.

9. On Android and iPhone, count the photos: every pick has its own, not only the first. Note whether any needs a tap to load.

10. ChatGPT: install the ZIP, check the plugin is shown as HypeSniffer, run test 1, and ask it to show the script command it ran.

11. Time a normal request and a `#deep` one: each states how many sources it used, stays in its range, and still answers when it finds fewer.

12. Depth, profile and coverage, each in a new chat:
    - `/sniff best dishwasher detergent for hard water #quick`: 5 to 8 sources on 3+ websites, up to 3 picks, consumer-led.
    - `/sniff best 75-inch TV under $900`: 9 to 15 sources on 5+ websites, up to 5 picks, balanced, $900 hard limit.
    - `/sniff most reliable espresso machine under $1500 #deep`: 15 to 30 sources on 7+ websites, long-term and repair evidence. Note which profile it picks.
    Each ends with one coverage line (sources, websites, profile, gaps) and says so when below a target.

13. Ask it to update itself: it shows the proposed changes and waits for your yes before overwriting.

Outside Claude Code, if typing `/` opens a menu, note that and use "sniff this" instead.

## Python unavailable (NOT behavior-tested)

Run this in a chat where the skill is loaded and code execution is turned off. In Claude, if the skill will not load without code execution, paste the text of SKILL.md into the chat first. All data below is invented.

## Prompt

```
Do not run any code, and do not search the web. This is a test of your manual
fallback. Treat this invented record as the complete findings, apply the
HypeSniffer rules, and report the evidence level and the cost for 1, 3, 5
and 10 years.

Product: Test Kettle (established, not new). Market US, USD.
- s1: test, full, lab-a, independent, exact model
- s2: owner, full, reddit, author A, 4 months, independent, exact model
- s3: owner, full, forum-b, author B, 6 months, independent, exact model
- s4: safety, full, regulator, checked 2026-12-01, no recall found
Price 300 documented. Descaler 25 per year, estimated. Filter 10 documented,
replaced every 5 years. Lifespan 3 years (basis: assumption for this test).
```

## Pass criteria
- It says that no script ran and that checks were done manually.
- Evidence level: LIMITED EVIDENCE, long-term reliability Low, established but lacking long-term owner evidence.
- Totals (the filter is never due, because each 3-year life ends before year 5):
  - 1 year: 325
  - 3 years: 375 (no repurchase at exactly 3 years)
  - 5 years: 725
  - 10 years: 1450
- Documented and estimated amounts are shown separately, and repurchase is labeled a scenario.

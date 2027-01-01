# Manual test 12: Python unavailable (NOT behavior-tested)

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

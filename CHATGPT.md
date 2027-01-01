# Using HypeSniffer in ChatGPT

*Something smells sponsored.*

Checked against official OpenAI pages on 2026-12-31. Nothing here has been tested in ChatGPT yet. Menus change, so trust what you see over this page.

## Which route?
- **Business, Enterprise, Healthcare or Edu:** try the native Skill (route A).
- **Free, Go, Plus or Pro:** use a Project (route B). OpenAI's [Skills in ChatGPT](https://help.openai.com/en/articles/20001066-skills-in-chatgpt) page says Skills are available to "eligible ChatGPT Business, Enterprise, Healthcare, and Edu users, subject to workspace settings and product availability." It does not list the other plans. If you are on one of them and do see a Skills tab, route A is worth trying.

Both routes use the same `SKILL.md`, unchanged.

## A. Native Skill
1. In the sidebar, open **Plugins**, then the **Plugin Directory**, then the **Skills** tab.
2. Choose **Add**, then **Upload from your computer**.
3. Select `hype-sniffer.zip`. OpenAI's page does not state which file formats or sizes are accepted. If the zip is rejected, follow the on-screen message, or use route B.
4. ChatGPT scans uploads. The Skill may show "Needs Review" or "Blocked". Workspace admins can also restrict uploads.
5. Start a new chat and say `sniff this: <what you want to buy>`. ChatGPT chooses Skills automatically. If it does not, say "Use the HypeSniffer skill."

## B. Project
1. On the web, hover over **Projects** in the sidebar and select **+**. Name it "HypeSniffer" and select **Create project**.
2. Upload four files to the project: [`SKILL.md`](hype-sniffer/SKILL.md), and `deduplicate.py`, `evidence_audit.py` and `ownership_cost.py` from [`hype-sniffer/scripts/`](hype-sniffer/scripts). Four files fits the Free limit of 5 (Go and Plus: 25; Pro, Business, Enterprise and Edu: 40).
3. Open the **•••** menu, then **Project settings**, and paste this into **Instructions**:

```
For "sniff" or "/sniff" requests any product search, check or comparison, and any question about which product is best, first read SKILL.md in this
project's files and follow all of it. The scripts it names are the three .py
files in this project (there may be no scripts/ folder). If you cannot run
them, follow its manual fallback and say that no script ran. Never say a script
ran unless it did. If you cannot open SKILL.md, say so before doing anything.
```

4. Start a chat inside the project and say `sniff this: <product>`.

OpenAI's [Projects page](https://help.openai.com/en/articles/10169521-projects-in-chatgpt) states no length limit for instructions, which is why the method stays in a file.

## Research modes
- **Deep research:** choose it from the **+** menu, or type `/Deepresearch`. The [help page](https://help.openai.com/en/articles/10500283-deep-research-in-chatgpt) does not mention Skills. The Projects page says you "may also be able to use deep research in a project", depending on subscription. Whether deep research follows this method there is untested.
- **Shopping Research:** OpenAI [announced it](https://openai.com/index/chatgpt-shopping-research/) in November 2025. The current help page is titled [Shopping with ChatGPT Search](https://help.openai.com/en/articles/12911370-using-shopping-research-in-chatgpt) and does not mention a mode by that name. I found no notice that it was removed. Look in the **+** menu; if it is not there, the method continues with web search.

## Commands, photos and prices
ChatGPT has no custom `/sniff` command through this setup, and typing `/` may open its own menu. Use `sniff this`. Whether photos show inline and whether store prices can be read is untested.

## Scripts
Neither the Skills page nor the Projects page says that bundled Python scripts will run. ChatGPT's [data analysis](https://help.openai.com/en/articles/8437071-data-analysis-with-chatgpt) can run Python, but whether it can reach these files on your plan is untested. The report's Research notes should say which scripts ran. To check, ask: "Show the command you ran and its output."

## First check
Send `sniff this #quick: <a product you already know well>`. Confirm that the reply is compact, has no more than 5 picks, shows a photo or says photo unavailable, links stores with prices, and rates performance, long-term reliability and fit. Then ask for `details` to see source labels and which scripts ran. Open a few links and check they support the claims.

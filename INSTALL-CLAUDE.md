# Installing HypeSniffer in Claude

*Something Smells Sponsored*

Checked against [Claude's help page](https://support.claude.com/en/articles/12512180-use-skills-in-claude) on 2026-12-31. Not yet tested in Claude.

1. Turn on code execution: **Settings > Capabilities**, "Code execution and file creation".
2. Download `HypeSniffer.zip` from this repository. Don't unzip it.
3. In Claude, open **Plugins**, choose **Add**, then **Upload plugin**, and select the zip. If your sidebar shows **Customize** instead, go to **Customize > Skills**, select **+**, **+ Create skill**, then **Upload a skill**.
4. Start a new chat and say `sniff this: <product>`.

Check that the reply puts the verdict first, labels its sources, and says which scripts ran. Open a few links to make sure they support the claims.

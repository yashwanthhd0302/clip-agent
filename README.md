# clip-agent

Step 1: finds open Content Rewards campaigns that pay per 1,000 views on YouTube and need no link clicks or signups.

- Runs every 6 hours in GitHub Actions. Open the latest "Check campaigns" run to see the matches.
- Change the minimum rate, minimum budget or platform in `config.json`.
- A red run means the site changed or refused access, so the reader needs fixing.

Always read a campaign's own rules before posting. The filter works on wording and can miss things.

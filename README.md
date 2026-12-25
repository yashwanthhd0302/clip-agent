# clip-agent

Step 1: finds open Content Rewards campaigns that pay per 1,000 views on YouTube and need no link clicks or signups.

- Runs every 6 hours in GitHub Actions. Open the latest "Check campaigns" run to see the matches.
- Change the minimum rate, minimum budget or platform in `config.json`.
- A red run means the site changed or refused access, so the reader needs fixing.

Always read a campaign's own rules before posting. The filter works on wording and can miss things.

## Step 2: make a clip

Actions tab > "Make a clip" > Run workflow. Give it the source video link (Google Drive shared with anyone who has the link, or a direct file; not YouTube), the campaign page, and any rules you only saw after joining.

It writes the captions, finds the moment, cuts a 1080x1920 clip, and checks it against the campaign's rules. Download the clip from the bottom of the run page. Files are kept for 3 days. Because this repo is public, anyone signed in to GitHub can download them too.

Nothing is posted to YouTube by this step. Needs the `GROQ_API_KEY` secret.

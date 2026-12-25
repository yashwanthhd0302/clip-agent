# clip-agent

Step 1: finds open Content Rewards campaigns that pay per 1,000 views on YouTube and need no link clicks or signups.

- Runs every 6 hours in GitHub Actions. The matches are saved in `CAMPAIGNS.md` after every run.
- Change the minimum rate, minimum budget or platform in `config.json`.
- A red run means the site changed or refused access, so the reader needs fixing.

Always read a campaign's own rules before posting. The filter works on wording and can miss things.

## Step 2: make a clip

Actions tab > "Make a clip" > Run workflow. Give it the source video link (Google Drive shared with anyone who has the link, or a direct file; not YouTube), the campaign page, and any rules you only saw after joining.

It writes the captions, finds the moment, cuts a 1080x1920 clip, and checks it against the campaign's rules. Download the clip from the bottom of the run page. Files are kept for 3 days. Because this repo is public, anyone signed in to GitHub can download them too.

Nothing is posted to YouTube by this step. Needs the `GROQ_API_KEY` secret.

## Step 3: Telegram

- After each check, the AI scores new campaigns against `looking_for` in `config.json` and saves the good ones in `queue.json`.
- The bot sends one campaign at a time. Join it, then send all its links in one message, or send "skip".
- The next campaign comes after the clip is made or skipped.
- The bot looks for messages about every 10 minutes (GitHub can be late). Links you send are not printed in the public logs.

Needs the `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` secrets. Links you send on Telegram are not printed in the public logs.

## Step 4: YouTube

Each clip that passes its checks is uploaded to your channel as **private**, with the title, description and paid promotion label filled in. The bot sends you the link to check it and make it public. Needs the three `YOUTUBE_` secrets.

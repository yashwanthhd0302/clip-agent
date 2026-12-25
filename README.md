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

- After each check, the AI scores the new campaigns against `looking_for` in `config.json`, and the bot sends up to 5 that fit. Change that text to change what you get.
- Join one on the site, then reply to its message with every link the campaign gives you. The AI sorts them into rules, footage and examples, and its report says how it sorted them.
- The bot looks for replies about every 10 minutes (GitHub can be late), makes the clip and sends it back.

Needs the `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` secrets. Links you send on Telegram are not printed in the public logs.

## Step 4: YouTube

Each clip that passes its checks is uploaded to your channel as **private**, with the title, description and paid promotion label filled in. The bot sends you the link to check it and make it public. Needs the three `YOUTUBE_` secrets.

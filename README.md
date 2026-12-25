# clip-agent

Finds paid clipping campaigns on [Content Rewards](https://contentrewards.com), turns their long videos into vertical clips with captions, and uploads them to the owner's YouTube channel. It runs on GitHub Actions and is controlled from Telegram.

**Starting a new chat with Claude?** Connect this repo and say: "Read the README of clip-agent and continue from there." This file describes how everything works, what was decided and why, and what is still open.

## What the owner does

1. The Telegram bot sends **one** campaign.
2. Join it on Content Rewards. This can't be automated.
3. Send the bot **all** the links the campaign gives, in one message. No need to use Reply. If the video is also on YouTube, add that link too, or the best moment, like `peak 12:34`.
4. The bot makes up to three clips from different moments, uploads them to YouTube as **private**, and sends the links with a good posting time for each.
5. Check each clip and the "Check yourself" points, schedule it in YouTube Studio, and submit its YouTube link on the campaign page once it is public.

If Google pauses a file because too many people downloaded it, the bot sets that campaign aside, moves on, and tries again by itself after about a day, up to three times. For other failures, send `Retry`. While clips are being made, one Telegram message keeps showing the current step. Send `Skip` to pass on a campaign. The next one comes after a clip is made or a campaign is skipped. The bot looks for messages about every 10 minutes, and GitHub can be late. To hurry it, open Actions > Telegram clips > Run workflow.

## How it works

| Step | File | Plain code or AI |
|---|---|---|
| Read all public campaign pages and filter them | `check_campaigns.py` | Code |
| Score what's left against the owner's taste, save the list | `bot.py queue` | AI |
| Talk on Telegram | `bot.py fetch`, `work`, `next` | Code |
| Open links, list Drive folders, read rule documents | `sources.py` | Code; AI tells footage from example clips |
| Read the rules, pick the moment, choose the ending, write hook, title, description | `make_clip.py` | AI, then code checks the result |
| Transcribe, cut, make vertical, burn in captions | `make_clip.py` (faster-whisper, ffmpeg) | Code |
| Upload | `youtube.py` | Code |

**Workflows** (`.github/workflows`)
- `check-campaigns.yml`: every 6 hours. Writes `CAMPAIGNS.md` (everything that passed the filter) and `queue.json` (scored list). Its commit also stops GitHub from switching schedules off after 60 quiet days.
- `telegram.yml`: every 10 minutes. Reads messages, makes clips, sends the next campaign, and saves `progress.json`.
- `make-clip.yml`: by hand only. Makes a clip without Telegram or YouTube. Its result can be downloaded by any GitHub user for 3 days.

`queue.json` is only written by the campaign check and `progress.json` only by the Telegram run, so they can't overwrite each other. To see a campaign again, remove its address from `done` in `progress.json`.

## Settings: `config.json`

- `looking_for`: what the owner wants, in plain words. Change this text to get different campaigns. `min_fit` (0-10) sets how strict the AI is.
- `min_rate_per_1k_usd`, `min_budget_left_usd`, `max_creators`, `max_age_months`, `max_views_before_first_payout`, `skip_topics`: the plain filter.
- `post_times_us_eastern`, `owner_timezone`: the suggested posting times.
- `clip`: number of clips per campaign, AI models, clip length limits, and Groq's per-minute limits.

## Secrets

In Settings > Secrets and variables > Actions. Never put their values in code, logs or chats: this repo is public.

`GROQ_API_KEY`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, `YOUTUBE_REFRESH_TOKEN`

The refresh token comes from a one-time Google sign-in with the `youtube.upload` permission only. If uploads fail with "sign-in has expired", sign in again and update that secret. The Google Cloud app is in production, so the token should not expire weekly. `docs/` holds its home and privacy pages, published with GitHub Pages.

## Decisions, and why

- **Plain code wherever possible.** AI only where wording or taste is involved, and code checks its answers.
- **Taste:** one person telling their own story and what it taught them (the model was a NASA astronaut interview), then motivation, business and founder podcasts. No toys, games or product demos.
- **Clips:** one idea, no forced length (15-58 seconds), open on the strongest line, end when the story feels complete, end tight so it loops. The hook asks what the ending answers.
- **Three clips per campaign, spread over the day** at US morning, afternoon and evening, all in one niche. A second or third clip is only made if its moment scores well enough.
- **Look:** hook on screen the whole time as plain white text on a darkened blurred background, no box. Captions of up to 3 words with the spoken word in yellow. The first frame carries the hook, so it works as the thumbnail.
- **Moment:** YouTube's "most replayed" graph when a YouTube link is given and the lengths match. Otherwise the transcript. Without talking, the busiest stretches are shown to a vision model.
- **Big files:** when the replay graph (or a typed `peak`) can be used, only a few minutes around each peak are fetched. The whole file is downloaded only if that isn't possible.
- **Waking the bot:** cron-job.org starts `telegram.yml` every 5 minutes with a token that can only use Actions on this repo. GitHub's own schedule is the backup, and it is often late.
- **Private uploads:** the AI can misread rules, and a wrong public post can cost payouts or the account. Going public stays a human step for now.
- **Every readable document counts as rules.** In a test the AI once dropped the rules file, so it no longer decides that.
- **No downloading from YouTube:** it is against YouTube's terms. Footage comes from the campaign's own links.
- **Groq limits:** calls are spaced to stay under 10 requests and 8,000 tokens a minute, and clips are made one at a time. The daily limit is 100 requests.
- **Privacy:** links and rules sent on Telegram are never printed in the public logs or committed.

## Content Rewards rules to remember

18 or older, one account per person, no bought or fake views. Paid clips need a disclosure at the start of the video and in the description; the clip maker adds both and sets YouTube's paid promotion label. Many campaigns hide rules and footage until you join, including which countries' viewers count.

## Not proven yet

- No real campaign clip has been made from start to finish. Listing a public Google Drive folder worked in a test, but downloading campaign footage from Drive has not been tried.
- Whether a clip made public in YouTube Studio stays public. Google may restrict apps it hasn't reviewed.
- YouTube can block the "most replayed" graph at any time. The clip is then made from the transcript.

## Ideas for later

Automatic publishing at good hours for US and UK viewers, a first comment on each video, choosing a striking face for the first frame, TikTok and Instagram.

## Changing the code

Run `python3 -m unittest discover tests` before pushing. Test on a branch first: `main` is what runs. Python 3.12; ffmpeg and the Montserrat font are installed by the workflows.

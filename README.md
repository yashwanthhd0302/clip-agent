# clip-agent

Finds paid clipping campaigns on [Content Rewards](https://contentrewards.com), turns their long videos into vertical clips with captions, and uploads them to the owner's YouTube channel. It runs on GitHub Actions and is controlled from Telegram.

**Starting a new chat with Claude?** Connect this repo and say: "Read the README of clip-agent and continue from there." This file describes how everything works, what was decided and why, and what is still open.

## What the owner does

1. The Telegram bot sends **one** campaign.
2. Join it on Content Rewards. This can't be automated.
3. Send the bot **all** the links the campaign gives, and the text shown there (Brief, Content requirements, Creator requirements), in as many messages as you like. Then send `Go`. If the video is also on YouTube, add that link too, or the best moment, like `peak 12:34`.
4. The bot makes up to three clips from different moments and uploads them to YouTube. Each one is set to go public by itself, at least three hours later.
5. Watch each clip before its time, along with the "Check yourself" points. To stop one, set it to Private or delete it in YouTube Studio.
6. When a clip is public, the bot sends its link. Submit it on the campaign page.

If Google pauses a file because too many people downloaded it, the bot sets that campaign aside, moves on, and tries again by itself after about a day, up to three times. After `Go` the bot decides whether it can do the campaign. If it can't (only YouTube or Instagram links, private files, filming needed), it says why and moves on to the next one by itself. A file found later can still be sent as a reply to the old campaign message. Commands: `Go` starts (or starts again) with everything sent so far, `Stop` stops a running job and keeps what you sent, `Clear` forgets what you sent, `Skip` passes on the campaign, `Status` shows what is waiting. While clips are being made, one Telegram message keeps showing the current step. The next campaign comes after a clip is made or a campaign is skipped. The bot looks for messages about every 5 minutes. To hurry it, open Actions > Telegram clips > Run workflow.

## How it works

| Step | File | Plain code or AI |
|---|---|---|
| Read all public campaign pages and filter them | `check_campaigns.py` | Code |
| Score what's left against the owner's taste, save the list | `bot.py queue` | AI |
| Talk on Telegram | `bot.py fetch`, `work`, `next` | Code |
| Open links, list Drive folders, read rule documents | `sources.py` | Code; AI tells footage from example clips |
| Explore what the campaign handed out: open links, read documents, follow links inside them, check videos, choose the footage | `agent.py` | AI agent with tools; code checks its plan |
| Read the rules, pick the moment, choose the ending, write hook, title, description | `make_clip.py` | AI, then code checks the result |
| Find moments in a transcript the campaign supplies | `transcripts.py` | Code; AI picks |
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
- `auto_schedule`, `hours_to_check`, `post_times_us_eastern`, `owner_timezone`: when clips go public.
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
- **Big files:** the bot looks for moments in this order: a typed `peak`, times the campaign recommends, YouTube's replay graph, the campaign's own transcript. Then it fetches and listens to only those few minutes. The whole file is downloaded and transcribed only if none of these work, which takes long.
- **Waking the bot:** cron-job.org starts `telegram.yml` every 5 minutes with a token that can only use Actions on this repo. GitHub's own schedule is the backup, and it is often late.
- **Automatic publishing**, chosen by the owner after checking the first real clips. The bot leaves a clip private if a link couldn't be opened, the campaign has requirements hidden until you join and none were pasted, the rules were too long to read, or there were no rules. Set `auto_schedule` to `false` to turn it off.
- **Every readable document counts as rules.** In a test the AI once dropped the rules file, so it no longer decides that.
- **The agent** (`agent.py`) decides step by step, up to `agent_turns` steps. What it knows about how campaigns work is in `PRACTICES`; add to that text when a new kind of campaign appears. It can't drop rules, publish, or open ordinary websites. If it fails, the simpler fixed way is used.
- **Campaign libraries:** Drive folders are read with all their subfolders. A document only counts for videos in its own folder or below it, so one person's rules never land on another's clip. Transcripts are not rules.
- **Watermarks:** when the rules mention one, the campaign's image (a file named watermark or logo) or text is put at the top right of the picture. If it is required and missing, the clip stays private.
- **No downloading from YouTube:** it is against YouTube's terms. Footage comes from the campaign's own links.
- **Groq limits:** calls are spaced to stay under 10 requests and 8,000 tokens a minute, and clips are made one at a time. The daily limit is 100 requests.
- **Privacy:** links and rules sent on Telegram are never printed in the public logs or committed.

## Content Rewards rules to remember

18 or older, one account per person, no bought or fake views. Paid clips need a disclosure at the start of the video and in the description; the clip maker adds both and sets YouTube's paid promotion label. Many campaigns hide rules and footage until you join, including which countries' viewers count.

## Not proven yet

- The agent has been tried on a made-up campaign (footage links, sample clip, recommended moments and watermark hidden in one document) and got it right. It has not finished a real campaign yet.
- The first real campaign (Wellwithall, 25 December 2026) produced three clips from a Google Drive link in under five minutes. None has been approved or paid yet.
- Automatic publishing has only been tested offline. Google may keep uploads from an app it hasn't reviewed private; the bot checks and says so.
- YouTube can block the "most replayed" graph at any time. The clip is then made from the transcript.

- At most three clips a day are posted, so one campaign a day is the natural pace. More campaigns simply push clips to later days.
- Groq limits each model separately. When one has used its daily allowance, the next in `backup_models` takes over. When all are used up, the bot says until when it waits and then carries on with the same campaign by itself. Testing uses the same allowance.
- The cron-job.org token for GitHub expires (after a year at most). If the bot stops waking up, make a new one.

## Ideas for later

A first comment on each video, choosing a striking face for the first frame, TikTok and Instagram.

## Changing the code

Run `python3 -m unittest discover tests` before pushing. Test on a branch first: `main` is what runs. Python 3.12; ffmpeg and the Montserrat font are installed by the workflows.

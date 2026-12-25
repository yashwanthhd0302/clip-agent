import json, os, sys, urllib.error, urllib.parse, urllib.request
def call(method, **data):
    url = f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN'].strip()}/{method}"
    try:
        with urllib.request.urlopen(url, urllib.parse.urlencode(data).encode(), timeout=40) as r:
            return json.load(r)["result"]
    except urllib.error.HTTPError as e:  # never print the address: it holds the token
        sys.exit(f"Telegram said {e.code}: {json.load(e).get('description')}")
import time
if sys.argv[1:] == ["name"]:
    me = call("getMe"); print("NAME", me["username"], "|", me["first_name"]); sys.exit()
chats, stop = set(), time.time() + 1500
while not chats and time.time() < stop:
    chats = {m["chat"]["id"] for u in call("getUpdates", timeout=20) if (m := u.get("message")) and m["chat"]["type"] == "private"}
print("People who messaged the bot:", len(chats))
if len(chats) != 1:
    sys.exit("Need exactly one person.")
chat = chats.pop()
call("sendMessage", chat_id=chat, text=f"Hi Yashwanth! Clip Money is connected.\n\nYour chat ID is {chat}. Save it in GitHub Secrets as TELEGRAM_CHAT_ID, so I only ever talk to you.")
print("Message sent")

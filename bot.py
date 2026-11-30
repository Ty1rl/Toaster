import os
import re
import time
from pathlib import Path

import aiohttp
import discord

# Any OpenAI-compatible endpoint; defaults to the local llama-server
URL = os.getenv("API_URL", "http://127.0.0.1:8080/v1").rstrip("/") + "/chat/completions"
HEADERS = {"Authorization": f"Bearer {os.getenv('API_KEY', '')}"}
MODEL = os.getenv("API_MODEL", "local") # ignored by the local server
HISTORY = 60 # recent channel messages sent as context
FOLLOWUP = 0 # seconds after a reply during which that user's messages count as addressed to the bot
PROMPT = Path(os.getenv("PROMPT_FILE", "prompt.md"))  # persona system prompt
# Mechanical rules, appended to every persona
RULES = (
    "\n\n---\nChat format: user messages arrive prefixed with the sender's name (\"Name: text\"); "
    "never prefix your own replies that way. Keep each reply under 2000 characters."
)


def system():
    return PROMPT.read_text().strip() + RULES


system()  # fail fast at startup if the prompt file is missing

intents = discord.Intents.default()
intents.message_content = True
client = discord.Client(intents=intents, allowed_mentions=discord.AllowedMentions.none())
last_reply = {}  # (channel_id, user_id) -> time of the bot's last reply


def addressed(msg):
    if isinstance(msg.channel, discord.DMChannel) or client.user in msg.mentions:
        return True
    ref = msg.reference.resolved if msg.reference else None
    if isinstance(ref, discord.Message):  # a reply: only counts if it's to the bot
        return ref.author == client.user
    if re.search(rf"\b{re.escape(client.user.name)}\b", msg.content, re.I):
        return True
    return time.time() - last_reply.get((msg.channel.id, msg.author.id), 0) < FOLLOWUP


async def ask(msg):
    chat = [{"role": "system", "content": system()}]
    history = [m async for m in msg.channel.history(limit=HISTORY)]  # newest first, includes msg
    for m in reversed(history):
        if text := m.clean_content:
            if m.author == client.user:
                chat.append({"role": "assistant", "content": text})
            else:
                chat.append({"role": "user", "content": f"{m.author.display_name}: {text}"})
    payload = {"model": MODEL, "messages": chat, "max_tokens": 1000}
    async with aiohttp.ClientSession(headers=HEADERS) as s, s.post(URL, json=payload, timeout=aiohttp.ClientTimeout(total=300)) as r:
        r.raise_for_status()
        out = (await r.json())["choices"][0]["message"]["content"] or ""
    return re.sub(r"<think>.*?(</think>|$)", "", out, flags=re.S).strip()  # drop reasoning blocks


@client.event
async def on_message(msg):
    if msg.author.bot or not addressed(msg):
        return
    async with msg.channel.typing():
        try:
            reply = await ask(msg)
        except Exception as e:
            print(repr(e))
            reply = "Sorry, I couldn't reach my brain right now."
    await msg.reply(reply[:2000] or "...")
    last_reply[(msg.channel.id, msg.author.id)] = time.time()


client.run(os.environ["DISCORD_TOKEN"])

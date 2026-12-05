"""Discord channel → webhook relay.

Listens to one Discord channel over the Gateway and, when a person (not a bot)
posts there, calls a webhook so the demo bot wakes up right away instead of
polling. Bursts of messages are folded into one call (quiet period + max wait).

Env:
  DISCORD_TOKEN       bot token (Gateway login)
  DISCORD_CHANNEL_ID  channel to watch
  RELAY_WEBHOOK_URL   URL to POST to (if empty, events are only logged)
  QUIET_SECONDS       fire after this long without a new message (default 15)
  MAX_WAIT_SECONDS    never hold a burst longer than this (default 45)

While a reply is pending the bot shows "is typing..." in the channel: from a
human message that @mentions the bot (the bot only answers those), refreshed
every TYPING_EVERY seconds, until the bot itself posts there or TYPING_CAP
seconds pass after the last such message. Unmentioned messages still fire the
webhook (the bot side filters) but never start or extend the indicator.
"""
import asyncio
import json
import os
import random
import time
import urllib.request

import websockets

TOKEN = os.environ["DISCORD_TOKEN"]
CHANNEL = os.environ["DISCORD_CHANNEL_ID"]
WEBHOOK = os.environ.get("RELAY_WEBHOOK_URL", "").strip()
QUIET = float(os.environ.get("QUIET_SECONDS", "15"))
MAX_WAIT = float(os.environ.get("MAX_WAIT_SECONDS", "45"))
GATEWAY = "wss://gateway.discord.gg/?v=10&encoding=json"
INTENTS = (1 << 0) | (1 << 9)  # GUILDS | GUILD_MESSAGES (content not needed)
TYPING_URL = f"https://discord.com/api/v10/channels/{CHANNEL}/typing"
TYPING_EVERY = 8   # Discord shows the indicator for ~10s per call
TYPING_CAP = 90    # stop this long after the last human message


def log(*a):
    print(time.strftime("%Y-%m-%dT%H:%M:%S"), *a, flush=True)


class Batcher:
    """Fold a burst of messages into one webhook call."""

    def __init__(self):
        self.first = None
        self.last = None
        self.count = 0
        self.last_id = None
        self.wake = asyncio.Event()

    def add(self, msg_id):
        now = time.monotonic()
        self.first = self.first or now
        self.last = now
        self.count += 1
        self.last_id = msg_id
        self.wake.set()

    async def run(self):
        while True:
            await self.wake.wait()
            self.wake.clear()
            while self.count:
                now = time.monotonic()
                due = min(self.last + QUIET, self.first + MAX_WAIT)
                if now >= due:
                    count, last_id = self.count, self.last_id
                    self.first = self.last = None
                    self.count = 0
                    await asyncio.to_thread(fire, count, last_id)
                    break
                try:
                    await asyncio.wait_for(self.wake.wait(), timeout=due - now)
                    self.wake.clear()
                except asyncio.TimeoutError:
                    pass


def send_typing():
    req = urllib.request.Request(TYPING_URL, data=b"", method="POST",
                                 headers={"Authorization": f"Bot {TOKEN}",
                                          # Discord's edge rejects the default
                                          # Python-urllib agent (403, code 1010)
                                          "User-Agent": "DiscordBot (https://github.com/manamana32321/equipment-monitoring-demo, 1.0)"})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            log("typing ->", r.status)
    except Exception as e:  # cosmetic only; never let it affect the relay
        body = ""
        if hasattr(e, "read"):  # HTTPError: show Discord/Cloudflare's reason
            try:
                body = e.read()[:300].decode(errors="replace").strip()
            except Exception:
                pass
        log("typing failed:", e, body)


class Typer:
    """Keep "is typing..." visible until the bot replies or the cap runs out."""

    def __init__(self):
        self.until = 0.0
        self.task = None

    def start(self):
        self.until = time.monotonic() + TYPING_CAP
        if self.task is None or self.task.done():
            self.task = asyncio.create_task(self.loop())

    def stop(self):
        if self.task and not self.task.done():
            self.task.cancel()
            log("typing stopped (bot replied)")
        self.task = None

    async def loop(self):
        while (left := self.until - time.monotonic()) > 0:
            await asyncio.to_thread(send_typing)
            await asyncio.sleep(min(TYPING_EVERY, max(left, 0)))
        log("typing stopped (cap)")


def mentions_me(d, me):
    """True if the message @mentions the bot (mentions array, or <@id> in content)."""
    if not me:
        return False
    if any(u.get("id") == me for u in d.get("mentions") or []):
        return True
    content = d.get("content") or ""
    return f"<@{me}>" in content or f"<@!{me}>" in content


def fire(count, last_id):
    body = {"source": "discord", "channel_id": CHANNEL, "message_id": last_id, "count": count}
    if not WEBHOOK:
        log("no RELAY_WEBHOOK_URL; would fire", body)
        return
    req = urllib.request.Request(WEBHOOK, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            log("fired", count, "message(s), last", last_id, "->", r.status)
    except Exception as e:  # keep running; next message will try again
        log("webhook failed:", e)


async def session(batcher, typer):
    async with websockets.connect(GATEWAY, max_size=2**22) as ws:
        hello = json.loads(await ws.recv())
        interval = hello["d"]["heartbeat_interval"] / 1000
        seq = None
        me = None

        async def heartbeat():
            await asyncio.sleep(interval * random.random())
            while True:
                await ws.send(json.dumps({"op": 1, "d": seq}))
                await asyncio.sleep(interval)

        hb = asyncio.create_task(heartbeat())
        try:
            await ws.send(json.dumps({"op": 2, "d": {
                "token": TOKEN, "intents": INTENTS,
                "properties": {"os": "linux", "browser": "relay", "device": "relay"},
            }}))
            async for raw in ws:
                ev = json.loads(raw)
                if ev.get("s") is not None:
                    seq = ev["s"]
                op, t, d = ev.get("op"), ev.get("t"), ev.get("d")
                if op == 0 and t == "READY":
                    me = d["user"]["id"]
                    log("connected as", d["user"]["username"], "watching channel", CHANNEL)
                elif op == 0 and t == "MESSAGE_CREATE" and d.get("channel_id") == CHANNEL:
                    author = d.get("author", {})
                    if author.get("id") == me:
                        typer.stop()
                    elif not author.get("bot"):
                        mentioned = mentions_me(d, me)
                        log("message", d["id"], "from", author.get("id"),
                            "(mention)" if mentioned else "")
                        if mentioned:
                            typer.start()
                        batcher.add(d["id"])
                elif op == 1:
                    await ws.send(json.dumps({"op": 1, "d": seq}))
                elif op in (7, 9):  # reconnect / invalid session: start over
                    log("gateway asked to reconnect (op", op, ")")
                    return
        finally:
            hb.cancel()


async def main():
    batcher = Batcher()
    typer = Typer()
    asyncio.create_task(batcher.run())
    backoff = 1
    while True:
        started = time.monotonic()
        try:
            await session(batcher, typer)
        except Exception as e:
            log("gateway error:", repr(e))
        backoff = 1 if time.monotonic() - started > 60 else min(backoff * 2, 60)
        await asyncio.sleep(backoff + random.random() * 4)


if __name__ == "__main__":
    asyncio.run(main())

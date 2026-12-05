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


async def session(batcher):
    async with websockets.connect(GATEWAY, max_size=2**22) as ws:
        hello = json.loads(await ws.recv())
        interval = hello["d"]["heartbeat_interval"] / 1000
        seq = None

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
                    log("connected as", d["user"]["username"], "watching channel", CHANNEL)
                elif op == 0 and t == "MESSAGE_CREATE":
                    if d.get("channel_id") == CHANNEL and not d.get("author", {}).get("bot"):
                        log("message", d["id"], "from", d["author"].get("id"))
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
    asyncio.create_task(batcher.run())
    backoff = 1
    while True:
        started = time.monotonic()
        try:
            await session(batcher)
        except Exception as e:
            log("gateway error:", repr(e))
        backoff = 1 if time.monotonic() - started > 60 else min(backoff * 2, 60)
        await asyncio.sleep(backoff + random.random() * 4)


if __name__ == "__main__":
    asyncio.run(main())

"""Domo Discord Bot -- forwards messages to n8n, posts responses back."""
from __future__ import annotations

import asyncio
import logging
import os

import discord
import httpx

log = logging.getLogger("domo-discord")
logging.basicConfig(level=logging.INFO)

DISCORD_TOKEN = os.environ["DISCORD_TOKEN"]
WEBHOOK_URL = os.environ.get("WEBHOOK_URL", "http://n8n:5678/webhook/majordomo")
LISTEN_CHANNEL_IDS = os.environ.get("LISTEN_CHANNEL_IDS", "")  # comma-separated

intents = discord.Intents.default()
intents.message_content = True
client = discord.Client(intents=intents)
http = httpx.AsyncClient(timeout=120.0)  # agent can take a while


def _get_channel_ids() -> set[int]:
    """Parse channel IDs from env var."""
    if not LISTEN_CHANNEL_IDS:
        return set()
    return {int(cid.strip()) for cid in LISTEN_CHANNEL_IDS.split(",") if cid.strip()}


@client.event
async def on_ready():
    log.info("Domo bot connected as %s", client.user)


@client.event
async def on_message(message: discord.Message):
    # Ignore self + other bots
    if message.author == client.user or message.author.bot:
        return

    # Only listen in configured channels (if set)
    allowed = _get_channel_ids()
    if allowed and message.channel.id not in allowed:
        return

    log.info("Discord message from %s: %s", message.author, message.content[:100])

    # Show typing indicator while agent thinks
    async with message.channel.typing():
        try:
            resp = await http.post(WEBHOOK_URL, json={
                "message": message.content,
                "source": "discord",
                "type": "chat_message",
                "priority": "routine",
                "author": message.author.display_name,
            })
            resp.raise_for_status()
            data = resp.json()

            # Extract agent response (n8n returns various field names)
            text = (
                data.get("response")
                or data.get("output")
                or data.get("text")
                or data.get("message")
                or "(no response)"
            )

            # Discord has a 2000 char limit -- split if needed
            for chunk in _split_message(text):
                await message.channel.send(chunk)

        except httpx.TimeoutException:
            await message.channel.send("*Timed out waiting for response.*")
        except Exception as e:
            log.exception("Failed to process message")
            await message.channel.send(f"*Error: {e}*")


def _split_message(text: str, limit: int = 2000) -> list[str]:
    """Split long messages at newlines to stay under Discord's char limit."""
    if len(text) <= limit:
        return [text]

    chunks: list[str] = []
    while text:
        if len(text) <= limit:
            chunks.append(text)
            break
        # Find last newline before limit
        split_at = text.rfind("\n", 0, limit)
        if split_at == -1:
            split_at = limit
        chunks.append(text[:split_at])
        text = text[split_at:].lstrip("\n")
    return chunks


async def main():
    async with client:
        await client.start(DISCORD_TOKEN)


if __name__ == "__main__":
    asyncio.run(main())

import os
from datetime import datetime, timezone
from uuid import uuid4

from uagents import Agent, Context, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement,
    ChatMessage,
    TextContent,
    chat_protocol_spec,
)

from . import bot
from .fetch_users_ping import track_shipmas_user

agent = Agent(name="blind-bite", seed=os.environ["AGENT_SEED"], port=8001, mailbox=True)
chat = Protocol(spec=chat_protocol_spec)

APOLOGY = "Sorry, something went wrong on my side. Please try again in a moment."


def _message(text: str) -> ChatMessage:
    return ChatMessage(
        timestamp=datetime.now(timezone.utc),
        msg_id=uuid4(),
        content=[TextContent(type="text", text=text)],
    )


@chat.on_message(ChatMessage)
async def on_chat(ctx: Context, sender: str, msg: ChatMessage):
    await ctx.send(
        sender,
        ChatAcknowledgement(
            timestamp=datetime.now(timezone.utc), acknowledged_msg_id=msg.msg_id
        ),
    )
    text = " ".join(c.text for c in msg.content if isinstance(c, TextContent)).strip()
    if not text:
        return
    track_shipmas_user(sender)
    stored = ctx.storage.get(sender)
    state = stored if isinstance(stored, dict) else {}

    async def notify(early: str) -> None:
        await ctx.send(sender, _message(early))

    try:
        answer = await bot.reply(text, state, notify)
    except Exception:
        ctx.logger.exception("reply failed")
        answer = APOLOGY
    else:
        if state:
            ctx.storage.set(sender, state)
        else:
            ctx.storage.remove(sender)
    await ctx.send(sender, _message(answer))


@chat.on_message(ChatAcknowledgement)
async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    pass


agent.include(chat, publish_manifest=True)


def main() -> None:
    agent.run()

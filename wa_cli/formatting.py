import json
from datetime import datetime
from typing import Any

import click


def emit_json(data: Any) -> None:
    click.echo(json.dumps(data, ensure_ascii=False, indent=2, default=str))


def message_text(message: dict) -> str:
    content = message.get("message") or {}
    if "conversation" in content:
        return content["conversation"]
    if "extendedTextMessage" in content:
        return content["extendedTextMessage"].get("text", "")
    for media in ("imageMessage", "videoMessage", "documentMessage"):
        if media in content:
            caption = content[media].get("caption") or ""
            return f"[{media.removesuffix('Message')}] {caption}".strip()
    if "audioMessage" in content:
        return "[áudio]"
    if "stickerMessage" in content:
        return "[figurinha]"
    return f"[{message.get('messageType', 'desconhecido')}]"


def format_timestamp(value: Any) -> str:
    if value in (None, ""):
        return "-"
    if isinstance(value, (int, float)) or str(value).isdigit():
        return datetime.fromtimestamp(int(value)).strftime("%d/%m %H:%M")
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed.astimezone().strftime("%d/%m %H:%M")
    except ValueError:
        return str(value)


def simplify_message(message: dict) -> dict:
    key = message.get("key") or {}
    return {
        "id": key.get("id"),
        "fromMe": key.get("fromMe", False),
        "remoteJid": key.get("remoteJid"),
        "pushName": message.get("pushName"),
        "type": message.get("messageType"),
        "when": format_timestamp(message.get("messageTimestamp")),
        "timestamp": message.get("messageTimestamp"),
        "text": message_text(message),
    }


def simplify_chat(chat: dict) -> dict:
    last = chat.get("lastMessage") or {}
    return {
        "jid": chat.get("remoteJid"),
        "name": chat.get("pushName") or chat.get("name"),
        "unread": chat.get("unreadCount") or 0,
        "updatedAt": format_timestamp(chat.get("updatedAt")),
        "lastFromMe": (last.get("key") or {}).get("fromMe"),
        "lastText": message_text(last) if last else "",
    }

import base64
import mimetypes
from pathlib import Path
from typing import Any

import httpx

from .config import Settings


class EvolutionError(Exception):
    def __init__(self, status: int, detail: Any):
        super().__init__(f"Evolution API respondeu {status}: {detail}")
        self.status = status
        self.detail = detail


def to_number(target: str) -> str:
    return target if "@" in target else "".join(ch for ch in target if ch.isdigit())


def apply_mentions(text: str, mentions: tuple[str, ...]) -> tuple[str, list[str]]:
    """WhatsApp só marca quem aparece como "@<id>" no texto E na lista mentioned.

    Aceita número (qualquer formato) ou JID; grupos novos usam @lid, que vai inteiro.
    Quem não estiver no texto entra no começo, na ordem dada.
    """
    ids = [m if "@" in m else to_number(m) for m in mentions]
    missing = [f"@{i.split('@')[0]}" for i in ids if f"@{i.split('@')[0]}" not in text]
    return (" ".join(missing) + " " + text if missing else text), ids


def media_type_for(mimetype: str) -> str:
    """WhatsApp shows image/video inline; anything else (PDF, zip, audio file) goes as document."""
    kind = mimetype.split("/", 1)[0]
    return kind if kind in ("image", "video") else "document"


def to_jid(target: str) -> str:
    """Accepts a phone number in any format, or a full JID (groups/@lid) untouched."""
    if "@" in target:
        return target
    digits = "".join(ch for ch in target if ch.isdigit())
    return f"{digits}@s.whatsapp.net"


class EvolutionClient:
    def __init__(self, settings: Settings, timeout: float = 30.0):
        self.instance = settings.instance
        self._http = httpx.Client(
            base_url=settings.base_url,
            headers={"apikey": settings.api_key},
            timeout=timeout,
        )

    def _request(self, method: str, path: str, body: dict | None = None) -> Any:
        try:
            response = self._http.request(method, path, json=body)
        except httpx.ConnectError as error:
            raise EvolutionError(0, "API inacessível — o docker compose está de pé?") from error
        if response.status_code >= 400:
            try:
                detail = response.json()
            except ValueError:
                detail = response.text
            raise EvolutionError(response.status_code, detail)
        return response.json() if response.content else None

    # instance
    def create_instance(self) -> Any:
        return self._request("POST", "/instance/create", {
            "instanceName": self.instance,
            "qrcode": True,
            "integration": "WHATSAPP-BAILEYS",
        })

    def connect(self) -> Any:
        return self._request("GET", f"/instance/connect/{self.instance}")

    def connection_state(self) -> Any:
        return self._request("GET", f"/instance/connectionState/{self.instance}")

    def logout(self) -> Any:
        return self._request("DELETE", f"/instance/logout/{self.instance}")

    # chat
    def find_chats(self) -> list[dict]:
        return self._request("POST", f"/chat/findChats/{self.instance}", {"where": {}})

    def find_messages(self, jid: str, limit: int) -> list[dict]:
        result = self._request("POST", f"/chat/findMessages/{self.instance}", {
            "where": {"key": {"remoteJid": jid}},
            "page": 1,
            "offset": limit,
        })
        return result.get("messages", {}).get("records", [])

    def find_message(self, message_id: str) -> dict | None:
        result = self._request("POST", f"/chat/findMessages/{self.instance}", {
            "where": {"key": {"id": message_id}},
        })
        records = result.get("messages", {}).get("records", [])
        return records[0] if records else None

    def find_contacts(self) -> list[dict]:
        return self._request("POST", f"/chat/findContacts/{self.instance}", {"where": {}})

    def mark_read(self, jid: str, message_ids: list[str]) -> Any:
        return self._request("POST", f"/chat/markMessageAsRead/{self.instance}", {
            "readMessages": [{"remoteJid": jid, "fromMe": False, "id": mid} for mid in message_ids],
        })

    def get_media(self, message_id: str) -> dict:
        """Returns {"base64", "mimetype", ...} for an image/audio/video/document message."""
        return self._request("POST", f"/chat/getBase64FromMediaMessage/{self.instance}", {
            "message": {"key": {"id": message_id}},
            "convertToMp4": False,
        })

    # message
    def send_text(self, target: str, text: str, mentioned: list[str] | None = None) -> Any:
        body: dict[str, Any] = {"number": to_number(target), "text": text}
        if mentioned:
            body["mentioned"] = mentioned
        return self._request("POST", f"/message/sendText/{self.instance}", body)

    def send_reaction(self, key: dict, emoji: str) -> Any:
        """Reage a uma mensagem; emoji vazio remove a reação. A key precisa de remoteJid, fromMe e id."""
        return self._request("POST", f"/message/sendReaction/{self.instance}", {
            "key": {"remoteJid": key["remoteJid"], "fromMe": bool(key.get("fromMe")), "id": key["id"]},
            "reaction": emoji,
        })

    def group_participants(self, group_jid: str) -> list[dict]:
        result = self._request("GET", f"/group/participants/{self.instance}?groupJid={group_jid}")
        return result.get("participants", []) if isinstance(result, dict) else result

    def send_file(self, target: str, path: Path, caption: str = "") -> Any:
        """Sends a local file as base64: the API runs in Docker and can't reach host URLs."""
        mimetype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        return self._request("POST", f"/message/sendMedia/{self.instance}", {
            "number": to_number(target),
            "mediatype": media_type_for(mimetype),
            "mimetype": mimetype,
            "fileName": path.name,
            "caption": caption,
            "media": base64.b64encode(path.read_bytes()).decode(),
        })

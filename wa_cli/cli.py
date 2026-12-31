import base64
import subprocess
import sys
from pathlib import Path

import click

from .client import EvolutionClient, EvolutionError, apply_mentions, to_jid
from .config import PROJECT_ROOT, ConfigError, load_settings
from .formatting import emit_json, simplify_chat, simplify_message
from .media_files import free_path, media_file_name
from .transcription import TranscriptionError, WhisperCppTranscriber


class Context:
    def __init__(self, as_json: bool):
        self.as_json = as_json
        settings = load_settings()
        self.client = EvolutionClient(settings)
        self.transcriber = WhisperCppTranscriber(settings.whisper_model)

    def transcribe_message(self, message_id: str) -> str:
        media = self.client.get_media(message_id)
        try:
            return self.transcriber.transcribe(base64.b64decode(media["base64"]))
        except TranscriptionError as error:
            raise click.ClickException(str(error)) from error

    def out(self, data, render) -> None:
        if self.as_json:
            emit_json(data)
        else:
            render(data)


@click.group()
@click.option("--json", "as_json", is_flag=True, help="Saída JSON (para agentes).")
@click.pass_context
def cli(ctx: click.Context, as_json: bool) -> None:
    """Controla um WhatsApp pessoal via Evolution API local."""
    try:
        ctx.obj = Context(as_json)
    except ConfigError as error:
        raise click.ClickException(str(error)) from error


@cli.command()
@click.pass_obj
def status(obj: Context) -> None:
    """Estado da conexão da instância."""
    obj.out(obj.client.connection_state(),
            lambda d: click.echo(f"{obj.client.instance}: {d['instance']['state']}"))


@cli.command()
@click.pass_obj
def connect(obj: Context) -> None:
    """Cria a instância (se preciso) e abre o QR code para parear."""
    try:
        result = obj.client.create_instance()
        qr = result.get("qrcode") or {}
    except EvolutionError as error:
        if error.status not in (400, 403, 409):
            raise
        qr = obj.client.connect()
    if not qr.get("base64"):
        obj.out(qr, lambda d: click.echo(f"Sem QR (já conectado?): {d}"))
        return
    path = PROJECT_ROOT / "qrcode.png"
    path.write_bytes(base64.b64decode(qr["base64"].split(",", 1)[1]))
    if sys.platform == "darwin":
        subprocess.run(["open", str(path)], check=False)
    obj.out({"qrcodePath": str(path), "pairingCode": qr.get("pairingCode")},
            lambda d: click.echo(f"QR salvo em {d['qrcodePath']} — WhatsApp > Aparelhos conectados > Conectar."))


@cli.command()
@click.confirmation_option(prompt="Desconectar o WhatsApp desta instância?")
@click.pass_obj
def logout(obj: Context) -> None:
    """Desconecta o aparelho."""
    obj.out(obj.client.logout(), lambda d: click.echo("Desconectado."))


def _render_chats(chats: list[dict]) -> None:
    for chat in chats:
        arrow = "→" if chat["lastFromMe"] else "←"
        unread = f" ({chat['unread']})" if chat["unread"] else ""
        click.echo(f"{chat['updatedAt']}  {chat['name'] or '-'}{unread}  [{chat['jid']}]")
        click.echo(f"    {arrow} {chat['lastText'][:100]}")


def _sorted_chats(obj: Context) -> list[dict]:
    raw = sorted(obj.client.find_chats(), key=lambda c: str(c.get("updatedAt") or ""), reverse=True)
    # Chats come back without pushName in v2.3.x; contacts carry it.
    names = {c.get("remoteJid"): c.get("pushName") for c in obj.client.find_contacts()}
    chats = [simplify_chat(c) for c in raw]
    for chat in chats:
        chat["name"] = chat["name"] or names.get(chat["jid"])
    return chats


@cli.command()
@click.option("--limit", default=20, show_default=True)
@click.option("--unread", is_flag=True, help="Só conversas com não lidas.")
@click.option("--groups/--no-groups", default=False, show_default=True)
@click.pass_obj
def chats(obj: Context, limit: int, unread: bool, groups: bool) -> None:
    """Conversas mais recentes."""
    items = _sorted_chats(obj)
    if not groups:
        items = [c for c in items if not (c["jid"] or "").endswith("@g.us")]
    if unread:
        items = [c for c in items if c["unread"]]
    obj.out(items[:limit], _render_chats)


@cli.command()
@click.option("--limit", default=15, show_default=True)
@click.pass_obj
def inbox(obj: Context, limit: int) -> None:
    """Conversas individuais cuja última mensagem é do contato (aguardando resposta)."""
    items = [c for c in _sorted_chats(obj)
             if (c["jid"] or "").endswith(("@s.whatsapp.net", "@lid"))
             and c["lastFromMe"] is False]
    obj.out(items[:limit], _render_chats)


@cli.command()
@click.argument("target")
@click.option("--limit", default=20, show_default=True)
@click.option("--mark-read", is_flag=True, help="Marca as mensagens recebidas como lidas.")
@click.option("--transcribe", is_flag=True, help="Transcreve os áudios com Whisper local.")
@click.pass_obj
def read(obj: Context, target: str, limit: int, mark_read: bool, transcribe: bool) -> None:
    """Histórico de uma conversa (número ou JID)."""
    jid = to_jid(target)
    # findMessages returns the same message twice (history sync + live upsert); keep one per id.
    unique = {}
    for raw in obj.client.find_messages(jid, limit * 2):
        message = simplify_message(raw)
        unique.setdefault(message["id"] or id(raw), message)
    messages = sorted(unique.values(), key=lambda m: int(m["timestamp"] or 0))[-limit:]
    if transcribe:
        for message in messages:
            if message["type"] == "audioMessage" and message["id"]:
                message["text"] = f"[áudio] {obj.transcribe_message(message['id'])}"
    if mark_read:
        incoming = [m["id"] for m in messages if not m["fromMe"] and m["id"]]
        if incoming:
            obj.client.mark_read(jid, incoming)

    def render(items: list[dict]) -> None:
        for m in items:
            who = "eu" if m["fromMe"] else (m["pushName"] or "contato")
            click.echo(f"{m['when']}  {who}: {m['text']}")

    obj.out(messages, render)


@cli.command()
@click.argument("message_id")
@click.pass_obj
def transcribe(obj: Context, message_id: str) -> None:
    """Transcreve um áudio pelo id da mensagem (veja com `wa --json read`)."""
    text = obj.transcribe_message(message_id)
    obj.out({"id": message_id, "text": text}, lambda d: click.echo(d["text"]))


@cli.command()
@click.argument("message_id")
@click.option("--dir", "folder", default=".", show_default=True,
              type=click.Path(file_okay=False, path_type=Path), help="Pasta de destino.")
@click.pass_obj
def download(obj: Context, message_id: str, folder: Path) -> None:
    """Baixa documento, imagem, vídeo ou áudio pelo id da mensagem (veja com `wa --json read`)."""
    message = obj.client.find_message(message_id)
    if message is None:
        raise click.ClickException(f"Mensagem {message_id} não encontrada.")
    media = obj.client.get_media(message_id)
    if not media.get("base64"):
        raise click.ClickException(f"Mensagem {message_id} não tem mídia para baixar.")
    folder.mkdir(parents=True, exist_ok=True)
    target = free_path(folder, media_file_name(message, message_id, media.get("mimetype")))
    target.write_bytes(base64.b64decode(media["base64"]))
    obj.out({"id": message_id, "path": str(target), "bytes": target.stat().st_size},
            lambda d: click.echo(f"{d['path']} ({d['bytes']} bytes)"))


@cli.command()
@click.option("--search", default="", help="Filtra por nome ou número.")
@click.option("--limit", default=30, show_default=True)
@click.pass_obj
def contacts(obj: Context, search: str, limit: int) -> None:
    """Lista contatos."""
    needle = search.lower()
    items = [{"jid": c.get("remoteJid") or c.get("id"), "name": c.get("pushName")}
             for c in obj.client.find_contacts()]
    items = [c for c in items
             if needle in (c["name"] or "").lower() or needle in (c["jid"] or "")]
    obj.out(items[:limit], lambda d: [click.echo(f"{c['name'] or '-'}  [{c['jid']}]") for c in d])


@cli.command()
@click.argument("target")
@click.argument("text")
@click.option("--mention", "mentions", multiple=True,
              help="Marca alguém no grupo (número ou JID, veja `wa members`). Repetível.")
@click.option("--yes", is_flag=True, help="Não pede confirmação.")
@click.pass_obj
def send(obj: Context, target: str, text: str, mentions: tuple[str, ...], yes: bool) -> None:
    """Envia texto para um número (DDI+DDD+número) ou JID."""
    text, mentioned = apply_mentions(text, mentions)
    if not yes:
        click.confirm(f"Enviar para {target}:\n---\n{text}\n---\nConfirmar?", abort=True)
    result = obj.client.send_text(target, text, mentioned)
    obj.out(result, lambda d: click.echo(f"Enviado ({(d.get('key') or {}).get('id')})."))


@cli.command()
@click.argument("message_id")
@click.argument("emoji", default="👍")
@click.option("--remove", is_flag=True, help="Remove a reação.")
@click.pass_obj
def react(obj: Context, message_id: str, emoji: str, remove: bool) -> None:
    """Reage a uma mensagem pelo id (veja com `wa --json read`). Padrão: 👍."""
    message = obj.client.find_message(message_id)
    if message is None or not (message.get("key") or {}).get("remoteJid"):
        raise click.ClickException(f"Mensagem {message_id} não encontrada.")
    reaction = "" if remove else emoji
    result = obj.client.send_reaction(message["key"], reaction)
    obj.out(result, lambda d: click.echo("Reação removida." if remove else f"Reagi {reaction}."))


@cli.command()
@click.argument("group")
@click.pass_obj
def members(obj: Context, group: str) -> None:
    """Participantes de um grupo, com o id para usar em `send --mention`."""
    contacts = {c.get("remoteJid"): c.get("pushName") for c in obj.client.find_contacts()}
    items = [{
        "id": p.get("id"),
        "phone": (p.get("phoneNumber") or "").split("@")[0] or None,
        "name": p.get("name") or contacts.get(p.get("phoneNumber")) or contacts.get(p.get("id")),
        "admin": p.get("admin"),
    } for p in obj.client.group_participants(group)]
    obj.out(items, lambda d: [click.echo(
        f"{m['name'] or '-'}  {m['phone'] or ''}  [{m['id']}]{'  admin' if m['admin'] else ''}") for m in d])


@cli.command("send-file")
@click.argument("target")
@click.argument("path", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--caption", default="", help="Legenda enviada junto com o arquivo.")
@click.option("--yes", is_flag=True, help="Não pede confirmação.")
@click.pass_obj
def send_file(obj: Context, target: str, path: Path, caption: str, yes: bool) -> None:
    """Envia um arquivo (PDF, imagem, vídeo, etc.) para um número ou JID."""
    if not yes:
        legenda = f"\nLegenda: {caption}" if caption else ""
        click.confirm(f"Enviar {path.name} para {target}?{legenda}", abort=True)
    result = obj.client.send_file(target, path, caption)
    obj.out(result, lambda d: click.echo(f"Enviado ({(d.get('key') or {}).get('id')})."))


def main() -> None:
    try:
        cli(standalone_mode=True)
    except EvolutionError as error:
        click.echo(f"Erro: {error}", err=True)
        sys.exit(1)


if __name__ == "__main__":
    main()

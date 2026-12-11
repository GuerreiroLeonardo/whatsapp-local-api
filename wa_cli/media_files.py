import mimetypes
from pathlib import Path

_MEDIA_KEYS = ("documentMessage", "imageMessage", "videoMessage", "audioMessage", "stickerMessage")


def media_payload(message: dict) -> dict:
    """The media part of a raw Evolution message, unwrapping a document sent with a caption."""
    content = message.get("message") or {}
    wrapped = (content.get("documentWithCaptionMessage") or {}).get("message") or {}
    for source in (content, wrapped):
        for key in _MEDIA_KEYS:
            if source.get(key):
                return source[key]
    return {}


def media_file_name(message: dict, message_id: str, mimetype: str | None) -> str:
    """Sender's file name when there is one, else the message id with an extension from the mimetype.
    The name comes from the other phone: keep only its last path part so it can't leave the folder."""
    original = Path(str(media_payload(message).get("fileName") or "").replace("\\", "/")).name
    if original not in ("", ".", ".."):
        return original
    extension = mimetypes.guess_extension((mimetype or "").split(";")[0].strip()) or ".bin"
    return f"{message_id}{extension}"


def free_path(folder: Path, name: str) -> Path:
    """Never overwrites: `planilha.xlsx` becomes `planilha (1).xlsx`, `(2)`... when taken."""
    candidate = folder / name
    stem, suffix = Path(name).stem, Path(name).suffix
    counter = 1
    while candidate.exists():
        candidate = folder / f"{stem} ({counter}){suffix}"
        counter += 1
    return candidate

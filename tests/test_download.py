import base64

from click.testing import CliRunner

from wa_cli import cli as cli_module
from wa_cli.media_files import free_path, media_file_name, media_payload


def doc_message(file_name):
    return {"key": {"id": "DOC1"}, "message": {"documentMessage": {"fileName": file_name}}}


def test_media_payload_unwraps_document_with_caption():
    message = {"message": {"documentWithCaptionMessage": {"message": {"documentMessage": {"fileName": "a.pdf"}}}}}
    assert media_payload(message) == {"fileName": "a.pdf"}


def test_file_name_keeps_sender_name_but_never_a_path():
    assert media_file_name(doc_message("Planilha 2026.xlsx"), "DOC1", None) == "Planilha 2026.xlsx"
    assert media_file_name(doc_message("../../etc/passwd"), "DOC1", None) == "passwd"
    assert media_file_name(doc_message("..\\..\\x.txt"), "DOC1", None) == "x.txt"


def test_file_name_falls_back_to_id_and_mimetype():
    image = {"message": {"imageMessage": {}}}
    assert media_file_name(image, "IMG1", "image/png") == "IMG1.png"
    assert media_file_name(doc_message(".."), "DOC1", "application/pdf") == "DOC1.pdf"
    assert media_file_name({}, "X", None) == "X.bin"


def test_free_path_does_not_overwrite(tmp_path):
    (tmp_path / "a.xlsx").write_bytes(b"old")
    (tmp_path / "a (1).xlsx").write_bytes(b"old")
    assert free_path(tmp_path, "a.xlsx") == tmp_path / "a (2).xlsx"
    assert free_path(tmp_path, "b.xlsx") == tmp_path / "b.xlsx"


class MediaClient:
    def __init__(self, message, media):
        self.message, self.media = message, media

    def find_message(self, message_id):
        return self.message

    def get_media(self, message_id):
        return self.media


def run_download(monkeypatch, client, *args):
    def fake_init(self, as_json):
        self.as_json = as_json
        self.client = client

    monkeypatch.setattr(cli_module.Context, "__init__", fake_init)
    return CliRunner().invoke(cli_module.cli, ["download", "DOC1", *args])


def test_download_writes_the_document(tmp_path, monkeypatch):
    media = {"base64": base64.b64encode(b"conteudo").decode(), "mimetype": "application/pdf"}
    result = run_download(monkeypatch, MediaClient(doc_message("extrato.pdf"), media), "--dir", str(tmp_path))

    assert result.exit_code == 0, result.output
    assert (tmp_path / "extrato.pdf").read_bytes() == b"conteudo"


def test_download_fails_clearly_without_message_or_media(tmp_path, monkeypatch):
    missing = run_download(monkeypatch, MediaClient(None, {}), "--dir", str(tmp_path))
    assert missing.exit_code == 1 and "não encontrada" in missing.output

    text_only = run_download(monkeypatch, MediaClient({"message": {"conversation": "oi"}}, {}), "--dir", str(tmp_path))
    assert text_only.exit_code == 1 and "não tem mídia" in text_only.output

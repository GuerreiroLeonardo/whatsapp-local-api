import base64

import pytest
from click.testing import CliRunner

from wa_cli import cli as cli_module
from wa_cli.client import EvolutionClient, media_type_for


class RecordingClient(EvolutionClient):
    instance = "teste"

    def __init__(self):
        self.calls = []

    def _request(self, method, path, body=None):
        self.calls.append((method, path, body))
        return {"key": {"id": "MSG1"}}


@pytest.mark.parametrize("mimetype, expected", [
    ("application/pdf", "document"),
    ("image/png", "image"),
    ("video/mp4", "video"),
    ("audio/mpeg", "document"),
])
def test_media_type_for(mimetype, expected):
    assert media_type_for(mimetype) == expected


def test_send_file_posts_pdf_as_base64_document(tmp_path):
    pdf = tmp_path / "contrato.pdf"
    pdf.write_bytes(b"%PDF-1.4 fake")
    client = RecordingClient()

    client.send_file("+55 (11) 99999-0000", pdf, "segue")

    method, path, body = client.calls[0]
    assert (method, path) == ("POST", "/message/sendMedia/teste")
    assert body == {
        "number": "5511999990000",
        "mediatype": "document",
        "mimetype": "application/pdf",
        "fileName": "contrato.pdf",
        "caption": "segue",
        "media": base64.b64encode(b"%PDF-1.4 fake").decode(),
    }


def test_send_file_command_sends_after_yes(tmp_path, monkeypatch):
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(b"x")
    client = RecordingClient()

    def fake_init(self, as_json):
        self.as_json = as_json
        self.client = client

    monkeypatch.setattr(cli_module.Context, "__init__", fake_init)
    result = CliRunner().invoke(cli_module.cli, ["send-file", "5511", str(pdf), "--yes"])

    assert result.exit_code == 0, result.output
    assert "Enviado (MSG1)" in result.output
    assert client.calls[0][2]["fileName"] == "a.pdf"


def test_send_file_command_aborts_without_confirmation(tmp_path, monkeypatch):
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(b"x")
    client = RecordingClient()
    monkeypatch.setattr(cli_module.Context, "__init__",
                        lambda self, as_json: setattr(self, "client", client))

    result = CliRunner().invoke(cli_module.cli, ["send-file", "5511", str(pdf)], input="n\n")

    assert result.exit_code == 1
    assert client.calls == []

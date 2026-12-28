from click.testing import CliRunner

from wa_cli import cli as cli_module
from wa_cli.client import apply_mentions
from tests.test_send_file import RecordingClient


def test_mention_by_number_is_prefixed_when_missing():
    text, ids = apply_mentions("tudo certo?", ("+55 (11) 99999-0000",))
    assert text == "@5511999990000 tudo certo?"
    assert ids == ["5511999990000"]


def test_mention_by_lid_already_in_text_is_kept():
    text, ids = apply_mentions("oi @123456789012345, olha isso", ("123456789012345@lid",))
    assert text == "oi @123456789012345, olha isso"
    assert ids == ["123456789012345@lid"]


def test_send_command_posts_mentioned(monkeypatch):
    client = RecordingClient()

    def fake_init(self, as_json):
        self.as_json = as_json
        self.client = client

    monkeypatch.setattr(cli_module.Context, "__init__", fake_init)
    result = CliRunner().invoke(
        cli_module.cli, ["send", "120363000000000000@g.us", "oi", "--mention", "123456789012345@lid", "--yes"])

    assert result.exit_code == 0, result.output
    method, path, body = client.calls[0]
    assert (method, path) == ("POST", "/message/sendText/teste")
    assert body == {
        "number": "120363000000000000@g.us",
        "text": "@123456789012345 oi",
        "mentioned": ["123456789012345@lid"],
    }


def test_send_without_mention_keeps_old_body(monkeypatch):
    client = RecordingClient()
    client.send_text("5511", "oi")
    assert client.calls[0][2] == {"number": "5511", "text": "oi"}

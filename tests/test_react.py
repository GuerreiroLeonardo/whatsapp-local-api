from click.testing import CliRunner

from wa_cli import cli as cli_module
from tests.test_send_file import RecordingClient


class ReactClient(RecordingClient):
    def find_message(self, message_id):
        if message_id == "NOPE":
            return None
        return {"key": {"remoteJid": "123456789012345@lid", "fromMe": False, "id": message_id}}


def run(monkeypatch, *args):
    client = ReactClient()

    def fake_init(self, as_json):
        self.as_json = as_json
        self.client = client

    monkeypatch.setattr(cli_module.Context, "__init__", fake_init)
    return client, CliRunner().invoke(cli_module.cli, ["react", *args])


def test_react_defaults_to_thumbs_up(monkeypatch):
    client, result = run(monkeypatch, "ABC")
    assert result.exit_code == 0, result.output
    assert client.calls == [("POST", "/message/sendReaction/teste", {
        "key": {"remoteJid": "123456789012345@lid", "fromMe": False, "id": "ABC"},
        "reaction": "👍",
    })]


def test_react_remove_sends_empty_reaction(monkeypatch):
    client, result = run(monkeypatch, "ABC", "--remove")
    assert result.exit_code == 0, result.output
    assert client.calls[0][2]["reaction"] == ""


def test_react_unknown_message_fails_without_request(monkeypatch):
    client, result = run(monkeypatch, "NOPE")
    assert result.exit_code != 0
    assert client.calls == []

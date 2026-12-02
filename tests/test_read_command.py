import json

import pytest
from click.testing import CliRunner

from wa_cli import cli as cli_module
from wa_cli.client import to_jid


def raw_message(message_id: str, ts: int, content: dict, message_type: str, from_me=False):
    return {
        "key": {"id": message_id, "fromMe": from_me, "remoteJid": "5511@s.whatsapp.net"},
        "messageTimestamp": ts,
        "messageType": message_type,
        "message": content,
    }


class FakeClient:
    instance = "teste"

    def __init__(self, records):
        self.records = records
        self.media_requests = []

    def find_messages(self, jid, limit):
        return self.records

    def get_media(self, message_id):
        self.media_requests.append(message_id)
        return {"base64": "b3B1cw=="}


class FakeTranscriber:
    def transcribe(self, audio: bytes) -> str:
        assert audio == b"opus"
        return "tô indo pra casa"


@pytest.fixture
def run_cli(monkeypatch):
    def run(records, *args):
        client = FakeClient(records)

        def fake_init(self, as_json):
            self.as_json = as_json
            self.client = client
            self.transcriber = FakeTranscriber()

        monkeypatch.setattr(cli_module.Context, "__init__", fake_init)
        result = CliRunner().invoke(cli_module.cli, ["--json", "read", "5511", *args])
        assert result.exit_code == 0, result.output
        return json.loads(result.output), client
    return run


TEXT = raw_message("A", 2, {"conversation": "oi"}, "conversation")
AUDIO = raw_message("B", 1, {"audioMessage": {}}, "audioMessage")


def test_duplicated_records_are_shown_once_in_time_order(run_cli):
    messages, _ = run_cli([TEXT, AUDIO, TEXT, AUDIO])

    assert [m["id"] for m in messages] == ["B", "A"]


def test_transcribe_replaces_only_audio_text(run_cli):
    messages, client = run_cli([TEXT, AUDIO], "--transcribe")

    assert [m["text"] for m in messages] == ["[áudio] tô indo pra casa", "oi"]
    assert client.media_requests == ["B"]


def test_without_flag_audio_is_not_downloaded(run_cli):
    messages, client = run_cli([AUDIO])

    assert messages[0]["text"] == "[áudio]"
    assert client.media_requests == []


@pytest.mark.parametrize("target, expected", [
    ("+55 (11) 99999-9999", "5511999999999@s.whatsapp.net"),
    ("120363@g.us", "120363@g.us"),
    ("70983041945673@lid", "70983041945673@lid"),
])
def test_to_jid(target, expected):
    assert to_jid(target) == expected

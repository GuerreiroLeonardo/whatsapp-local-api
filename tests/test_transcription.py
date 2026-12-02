from pathlib import Path
from types import SimpleNamespace

import pytest

from wa_cli.transcription import TranscriptionError, WhisperCppTranscriber


def fake_run(outputs: dict[str, SimpleNamespace], calls: list):
    def run(command, **_):
        calls.append(command)
        return outputs[command[0]]
    return run


def ok(stdout: str = "") -> SimpleNamespace:
    return SimpleNamespace(returncode=0, stdout=stdout, stderr="")


@pytest.fixture
def model(tmp_path: Path) -> Path:
    path = tmp_path / "model.bin"
    path.write_bytes(b"x")
    return path


def test_converts_to_16k_wav_then_joins_whisper_lines(model):
    calls = []
    run = fake_run({"ffmpeg": ok(), "whisper-cli": ok("\n Bom dia,\n tudo certo.\n\n")}, calls)

    text = WhisperCppTranscriber(model, run=run).transcribe(b"opus")

    assert text == "Bom dia, tudo certo."
    ffmpeg, whisper = calls
    assert ffmpeg[ffmpeg.index("-ar") + 1] == "16000"
    assert whisper[whisper.index("-l") + 1] == "pt"
    assert whisper[whisper.index("-m") + 1] == str(model)


def test_missing_model_fails_before_running_anything(tmp_path):
    calls = []
    transcriber = WhisperCppTranscriber(tmp_path / "nope.bin", run=fake_run({}, calls))

    with pytest.raises(TranscriptionError, match="Modelo"):
        transcriber.transcribe(b"opus")
    assert calls == []


def test_tool_failure_surfaces_stderr(model):
    failed = SimpleNamespace(returncode=1, stdout="", stderr="Invalid data found")
    run = fake_run({"ffmpeg": failed}, [])

    with pytest.raises(TranscriptionError, match="ffmpeg falhou: Invalid data found"):
        WhisperCppTranscriber(model, run=run).transcribe(b"lixo")


def test_missing_binary_is_reported(model):
    def run(command, **_):
        raise FileNotFoundError(command[0])

    with pytest.raises(TranscriptionError, match="ffmpeg não está instalado"):
        WhisperCppTranscriber(model, run=run).transcribe(b"opus")

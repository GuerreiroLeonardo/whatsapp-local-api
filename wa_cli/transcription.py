import subprocess
import tempfile
from pathlib import Path
from typing import Protocol


class TranscriptionError(Exception):
    pass


class Transcriber(Protocol):
    def transcribe(self, audio: bytes) -> str: ...


class WhisperCppTranscriber:
    """Local whisper.cpp (Metal on Apple Silicon). Audio never leaves the machine."""

    def __init__(self, model_path: Path, language: str = "pt", binary: str = "whisper-cli",
                 run=subprocess.run):
        self.model_path = model_path
        self.language = language
        self.binary = binary
        self._run = run

    def transcribe(self, audio: bytes) -> str:
        if not self.model_path.exists():
            raise TranscriptionError(f"Modelo do Whisper não encontrado em {self.model_path}")
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "audio.ogg"
            wav = Path(tmp) / "audio.wav"
            source.write_bytes(audio)
            # whisper.cpp only reads 16 kHz mono WAV; WhatsApp voice notes are Opus.
            self._exec(["ffmpeg", "-loglevel", "error", "-y", "-i", str(source),
                        "-ar", "16000", "-ac", "1", str(wav)])
            output = self._exec([self.binary, "-m", str(self.model_path), "-f", str(wav),
                                 "-l", self.language, "-nt", "-np"])
        return " ".join(line.strip() for line in output.splitlines() if line.strip())

    def _exec(self, command: list[str]) -> str:
        try:
            result = self._run(command, capture_output=True, text=True, check=False)
        except FileNotFoundError as error:
            raise TranscriptionError(f"{command[0]} não está instalado") from error
        if result.returncode != 0:
            raise TranscriptionError(f"{command[0]} falhou: {result.stderr.strip()[-300:]}")
        return result.stdout

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    base_url: str
    api_key: str
    instance: str
    whisper_model: Path


DEFAULT_WHISPER_MODEL = Path.home() / ".cache/whisper-cpp/ggml-large-v3-turbo-q5_0.bin"


class ConfigError(Exception):
    pass


def load_settings() -> Settings:
    load_dotenv(PROJECT_ROOT / ".env")
    api_key = os.getenv("EVOLUTION_API_KEY")
    if not api_key:
        raise ConfigError(f"EVOLUTION_API_KEY ausente (esperado em {PROJECT_ROOT / '.env'})")
    return Settings(
        base_url=os.getenv("EVOLUTION_URL", "http://127.0.0.1:8091").rstrip("/"),
        api_key=api_key,
        instance=os.getenv("EVOLUTION_INSTANCE", "pessoal"),
        whisper_model=Path(os.getenv("WHISPER_MODEL", str(DEFAULT_WHISPER_MODEL))).expanduser(),
    )

from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values


def local_configuration() -> dict[str, str | None]:
    return dotenv_values(Path.home() / "AppData" / "Local" / "Vaani" / ".env", interpolate=False)


@dataclass(frozen=True)
class Settings:
    gemini_api_key: str = field(default="", repr=False)
    sarvam_api_key: str = field(default="", repr=False)
    approval_secret: str = field(default="", repr=False)
    origins: frozenset[str] = frozenset({
        "http://localhost:5173", "http://127.0.0.1:5173",
    })

    @classmethod
    def from_environment(cls) -> "Settings":
        local = local_configuration()

        def value(name: str) -> str:
            return (local.get(name) or "").strip()

        return cls(
            gemini_api_key=value("GEMINI_API_KEY"),
            sarvam_api_key=value("SARVAM_API_KEY"),
            approval_secret=value("VAANI_DEMO_APPROVAL_SECRET"),
        )

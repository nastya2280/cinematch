import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    database_url: str = ""
    cors_origins: tuple[str, ...] = ("http://localhost:3000", "http://localhost:5173")

    @classmethod
    def from_env(cls):
        origins = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:5173")
        return cls(os.getenv("DATABASE_URL", ""), tuple(s.strip() for s in origins.split(",") if s.strip()))

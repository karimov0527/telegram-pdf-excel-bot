from __future__ import annotations

import sys
from dataclasses import dataclass
from os import getenv
from pathlib import Path

from dotenv import load_dotenv


@dataclass(slots=True)
class Settings:
    bot_token: str
    input_dir: Path
    output_dir: Path
    db_path: Path


def get_settings() -> Settings:
    base_dir = _resolve_base_dir()
    env_path = _resolve_env_path(base_dir)
    load_dotenv(dotenv_path=env_path)

    bot_token = getenv('BOT_TOKEN', '').strip()
    if not bot_token:
        raise ValueError(f'BOT_TOKEN is not set. Add it to the .env file: {env_path}')

    input_dir = base_dir / 'data' / 'input'
    output_dir = base_dir / 'data' / 'output'
    db_path = base_dir / 'data' / 'bot.sqlite3'
    input_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    return Settings(
        bot_token=bot_token,
        input_dir=input_dir,
        output_dir=output_dir,
        db_path=db_path,
    )


def _resolve_base_dir() -> Path:
    if getattr(sys, 'frozen', False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def _resolve_env_path(base_dir: Path) -> Path:
    candidates = [base_dir / '.env', Path.cwd() / '.env']
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return base_dir / '.env'

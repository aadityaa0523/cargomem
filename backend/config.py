from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from dotenv import load_dotenv
from pydantic import BaseModel

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")


class Settings(BaseModel):
    hindsight_api_key: str = os.getenv("HINDSIGHT_API_KEY", "")
    hindsight_base_url: str = os.getenv("HINDSIGHT_BASE_URL", "https://api.hindsight.vectorize.io")
    groq_api_key: str = os.getenv("GROQ_API_KEY", "")
    groq_extraction_model: str = os.getenv("GROQ_EXTRACTION_MODEL", "qwen/qwen3-32b")
    groq_adjudication_model: str = os.getenv("GROQ_ADJUDICATION_MODEL", "openai/gpt-oss-120b")
    allow_fallback: bool = os.getenv("CARGOMEM_ALLOW_FALLBACK", "1").lower() in ("1", "true", "yes")

    kb_bank_id: str = "carrier-contracts-kb"
    day1_bank_id: str = "claims-day1"
    day30_bank_id: str = "claims-day30"

    data_dir: Path = ROOT_DIR / "data"
    contracts_dir: Path = ROOT_DIR / "data" / "contracts"
    scenarios_dir: Path = ROOT_DIR / "data" / "scenarios"
    images_dir: Path = ROOT_DIR / "data" / "scenarios" / "images"
    benchmark_path: Path = ROOT_DIR / "data" / "benchmark_results.json"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    load_dotenv(ROOT_DIR / ".env", override=True)
    return Settings(
        hindsight_api_key=os.getenv("HINDSIGHT_API_KEY", ""),
        hindsight_base_url=os.getenv("HINDSIGHT_BASE_URL", "https://api.hindsight.vectorize.io"),
        groq_api_key=os.getenv("GROQ_API_KEY", ""),
        groq_extraction_model=os.getenv("GROQ_EXTRACTION_MODEL", "qwen/qwen3-32b"),
        groq_adjudication_model=os.getenv("GROQ_ADJUDICATION_MODEL", "openai/gpt-oss-120b"),
        allow_fallback=os.getenv("CARGOMEM_ALLOW_FALLBACK", "1").lower() in ("1", "true", "yes"),
    )

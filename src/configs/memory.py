"""Configuration for the DreamRAG view supplied to the agent."""
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field
from yaml import safe_load


class MemoryConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    max_full_view_bytes: int = Field(ge=4096, le=65536)
    top_k: int = Field(ge=1, le=256)


def load_memory_config() -> MemoryConfig:
    package = Path(__file__).resolve().parent
    packaged = package / "memory.yaml"
    path = packaged if packaged.is_file() else package.parents[1] / "configs" / "memory.yaml"
    return MemoryConfig.model_validate(safe_load(path.read_text(encoding="utf-8")))

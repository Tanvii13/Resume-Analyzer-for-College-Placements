from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ContactData(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    email: str | None = None
    phone: str | None = None
    links: list[str] = Field(default_factory=list)


class ExtractionData(BaseModel):
    model_config = ConfigDict(extra="forbid")

    skills: list[str] = Field(...)
    education: list[Any] = Field(...)
    projects: list[Any] = Field(...)
    experience: list[Any] = Field(...)
    contact: ContactData | None = None
    word_count: int | None = None
    pages: int | None = None


class SkillExtractionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    technical_skills: list[str] = Field(default_factory=list)
    soft_skills: list[str] = Field(default_factory=list)
    total_count: int = Field(ge=0)

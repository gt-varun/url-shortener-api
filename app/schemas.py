"""Pydantic request/response models (the public API contract)."""

from datetime import datetime

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field


class ShortenRequest(BaseModel):
    """Body of POST /shorten."""

    url: AnyHttpUrl = Field(
        ..., description="The long URL to shorten. Must be a valid http(s) URL."
    )
    custom_code: str | None = Field(
        default=None,
        min_length=3,
        max_length=16,
        pattern=r"^[A-Za-z0-9_-]+$",
        description="Optional custom short code instead of a generated one.",
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {"url": "https://www.example.com/some/very/long/path"}
        }
    )


class ShortenResponse(BaseModel):
    """Response returned after creating (or reusing) a short link."""

    short_code: str
    short_url: str
    original_url: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class URLStats(ShortenResponse):
    """Short link details including how many times it has been resolved."""

    visit_count: int

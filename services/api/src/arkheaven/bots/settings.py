import re
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field

Language = Literal["english", "hindi", "hinglish"]


def clean_domain(value: str) -> str:
    """Turn what owners paste, such as https://www.cafe.in/menu, into www.cafe.in."""
    domain = value.strip().lower()
    domain = re.sub(r"^https?://", "", domain).split("/")[0].split(":")[0]
    # This ends up in a security header, so allow nothing but a plain domain name.
    if len(domain) > 253 or not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", domain):
        raise ValueError("Enter a domain such as www.example.com")
    return domain


class ModelChoice(BaseModel):
    provider: str
    id: str


class BotSettings(BaseModel):
    """Everything an owner can change about a bot. Every field has a default."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(default="My assistant", min_length=1, max_length=80)
    welcome_message: str = Field(default="Hi! How can I help you?", min_length=1, max_length=300)
    tone: Literal["friendly", "professional", "short"] = "friendly"
    instructions: str = Field(default="", max_length=4000)
    languages: list[Language] = Field(
        default=["english", "hindi", "hinglish"], min_length=1, max_length=3
    )
    model: ModelChoice | None = None  # None means we choose
    colour: str = Field(default="#1f2937", pattern=r"^#[0-9a-fA-F]{6}$")
    allowed_domains: list[Annotated[str, AfterValidator(clean_domain)]] = Field(
        default=[], max_length=20
    )
    alert_email: EmailStr | None = None

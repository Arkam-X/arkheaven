"""Visitors do not log in. A signed token ties them to one bot and one conversation."""

from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID, uuid4

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ValidationError

from arkheaven.core.errors import Unauthorized
from arkheaven.core.keys import derive_key

LIFETIME = timedelta(hours=24)
AUDIENCE = "visitor"
KEY = derive_key("visitor sessions")

bearer = HTTPBearer(auto_error=False)


class Session(BaseModel):
    bot: str  # the bot's public ID
    channel: Literal["link", "widget"]
    conversation_id: UUID


def create_token(bot: str, channel: Literal["link", "widget"]) -> str:
    session = Session(bot=bot, channel=channel, conversation_id=uuid4())
    expires = datetime.now(UTC) + LIFETIME
    claims = {**session.model_dump(mode="json"), "aud": AUDIENCE, "exp": expires}
    return jwt.encode(claims, KEY, algorithm="HS256")


def current_session(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> Session:
    if credentials is None:
        raise Unauthorized("Start a new chat")
    try:
        claims = jwt.decode(
            credentials.credentials,
            KEY,
            algorithms=["HS256"],
            audience=AUDIENCE,
            options={"require": ["exp"]},
        )
        return Session.model_validate(claims)
    except (jwt.PyJWTError, ValidationError) as exc:
        raise Unauthorized("This chat has ended. Start a new one.") from exc


CurrentSession = Annotated[Session, Depends(current_session)]

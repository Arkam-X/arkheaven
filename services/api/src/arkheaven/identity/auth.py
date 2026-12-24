from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ValidationError

from arkheaven.core.errors import Unauthorized
from arkheaven.core.settings import settings

ISSUER = f"{settings.supabase_url}/auth/v1"

jwks = jwt.PyJWKClient(f"{ISSUER}/.well-known/jwks.json", timeout=5)
bearer = HTTPBearer(auto_error=False)


class User(BaseModel):
    id: UUID
    email: str


def current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> User:
    # Not async: fetching the signing keys blocks, so FastAPI runs this in a thread.
    if credentials is None:
        raise Unauthorized("Log in to continue")
    token = credentials.credentials
    try:
        claims = jwt.decode(
            token,
            jwks.get_signing_key_from_jwt(token),
            algorithms=["ES256", "RS256"],
            audience="authenticated",
            issuer=ISSUER,
            # The login service's clock can run ahead of ours, which makes new tokens look
            # like they were issued in the future. Expiry is still checked.
            options={"require": ["exp", "sub"], "verify_iat": False},
        )
        return User(id=claims["sub"], email=claims.get("email", ""))
    except jwt.PyJWKClientConnectionError:
        raise  # The login service is down; that is not the user's fault.
    except (jwt.PyJWTError, ValidationError) as exc:
        raise Unauthorized("Your login is invalid or has expired") from exc

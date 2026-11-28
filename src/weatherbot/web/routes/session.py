# src/weatherbot/web/routes/session.py
"""Exchange a LAN credential for a browser session and clear it on logout."""

from typing import cast

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, SecretStr

from weatherbot.services.lan import SESSION_COOKIE, SESSION_MAX_AGE, LanAuth
from weatherbot.web.guards import (
    SESSION_PATH,
    clear_session,
    lan_peer,
    retry_response,
    unauthorized,
)

router = APIRouter()


class SessionRequest(BaseModel):
    """A LAN token submitted in the request body."""

    token: SecretStr


@router.post(SESSION_PATH, status_code=204, responses={401: {}, 404: {}, 429: {}})
async def start_session(request: Request, body: SessionRequest) -> Response:
    """Set a 30-day, HTTP-only LAN session cookie after checking the token."""
    lan = cast("LanAuth | None", request.app.state.lan)
    if lan is None:
        return Response(status_code=404)
    peer = lan_peer(request.scope)
    if wait := lan.failures.retry_after(peer):
        return retry_response(wait)
    if not lan.matches(body.token.get_secret_value()):
        if wait := lan.failures.record(peer):
            return retry_response(wait)
        return unauthorized()
    response = Response(status_code=204)
    response.set_cookie(
        SESSION_COOKIE,
        lan.sessions.issue(),
        max_age=SESSION_MAX_AGE,
        httponly=True,
        samesite="strict",
    )
    return response


@router.delete(SESSION_PATH, status_code=204)
async def end_session() -> Response:
    """Clear the browser's LAN session cookie."""
    response = Response(status_code=204)
    clear_session(response)
    return response

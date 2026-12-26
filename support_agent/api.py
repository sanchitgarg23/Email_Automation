"""HTTP API. Everything except the health check needs the bearer token from API_TOKEN."""

import secrets
from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .config import Settings
from .log import EmailLog
from .models import MailboxError, ModelError, Result
from .service import SupportService, gmail_service, log_path

MIN_TOKEN_CHARS = 24


def create_app(
    settings: Settings, make_service: Callable[[Settings], SupportService] = gmail_service
) -> FastAPI:
    if len(settings.api_token) < MIN_TOKEN_CHARS:
        raise ValueError(
            f"Set API_TOKEN to a random value of at least {MIN_TOKEN_CHARS} characters before starting the API."
        )
    bearer = HTTPBearer(auto_error=False)

    def require_token(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> None:
        given = credentials.credentials if credentials else ""
        if not secrets.compare_digest(given.encode(), settings.api_token.encode()):
            raise HTTPException(401, "Missing or wrong token", {"WWW-Authenticate": "Bearer"})

    app = FastAPI(title="Support agent API")
    log = EmailLog(log_path(settings, demo=False))
    protected = [Depends(require_token)]

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.post("/inbox/scan", dependencies=protected)
    def scan() -> list[Result]:
        try:
            return make_service(settings).process_inbox()
        except (MailboxError, ModelError) as error:
            raise HTTPException(502, str(error)) from error

    @app.get("/emails", dependencies=protected)
    def emails(limit: Annotated[int, Query(ge=1, le=200)] = 50) -> list[Result]:
        return log.recent(limit)

    @app.get("/stats", dependencies=protected)
    def stats() -> dict[str, int]:
        return log.counts()

    return app

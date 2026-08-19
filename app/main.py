"""FastAPI application: a minimal URL shortener backed by PostgreSQL."""

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Path, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app import crud
from app.config import Settings, get_settings
from app.database import Base, engine, get_db
from app.schemas import ShortenRequest, ShortenResponse, URLStats

API_DESCRIPTION = """
A small URL shortener service.

* **POST /shorten** - turn a long URL into a short link.
* **GET /{short_code}** - redirect to the original URL.
* **GET /api/stats/{short_code}** - inspect a short link without following it.
"""


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Create tables on startup.

    Good enough for an assignment-sized project; a production deployment would
    use Alembic migrations instead.
    """
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="URL Shortener API",
    description=API_DESCRIPTION,
    version="1.0.0",
    lifespan=lifespan,
)


def build_short_url(settings: Settings, short_code: str) -> str:
    """Join the configured base URL with a short code."""
    return f"{settings.base_url.rstrip('/')}/{short_code}"


def to_response(settings: Settings, url) -> ShortenResponse:
    """Convert an ORM row into the public response shape."""
    return ShortenResponse(
        short_code=url.short_code,
        short_url=build_short_url(settings, url.short_code),
        original_url=url.original_url,
        created_at=url.created_at,
    )


@app.get("/health", tags=["meta"], summary="Liveness probe")
def health() -> dict[str, str]:
    """Return a static payload so orchestrators can check the service is up."""
    return {"status": "ok"}


@app.post(
    "/shorten",
    response_model=ShortenResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["links"],
    summary="Create a short link",
)
def shorten_url(
    payload: ShortenRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ShortenResponse:
    """Accept a long URL and return its shortened form.

    Requesting the same URL twice without a custom code returns the existing
    short link rather than creating a duplicate row.
    """
    original_url = str(payload.url)

    if payload.custom_code is None:
        existing = crud.get_by_original_url(db, original_url)
        if existing is not None:
            return to_response(settings, existing)

    try:
        url = crud.create_url(
            db,
            original_url=original_url,
            code_length=settings.short_code_length,
            custom_code=payload.custom_code,
        )
    except crud.ShortCodeTaken:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Short code '{payload.custom_code}' is already in use.",
        ) from None

    return to_response(settings, url)


@app.get(
    "/api/stats/{short_code}",
    response_model=URLStats,
    tags=["links"],
    summary="Look up a short link",
)
def get_stats(
    short_code: str = Path(..., description="The short code to inspect"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> URLStats:
    """Return the target URL and visit count without performing a redirect."""
    url = crud.get_by_short_code(db, short_code)
    if url is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Short code not found."
        )

    return URLStats(
        short_code=url.short_code,
        short_url=build_short_url(settings, url.short_code),
        original_url=url.original_url,
        created_at=url.created_at,
        visit_count=url.visit_count,
    )


@app.get(
    "/{short_code}",
    status_code=status.HTTP_307_TEMPORARY_REDIRECT,
    response_class=RedirectResponse,
    tags=["links"],
    summary="Redirect to the original URL",
    responses={
        307: {"description": "Redirect to the original URL"},
        404: {"description": "Short code not found"},
    },
)
def redirect_to_original(
    short_code: str = Path(..., description="The short code to resolve"),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    """Resolve a short code and redirect the client to the original URL.

    A temporary redirect is used on purpose: a permanent (301) redirect would be
    cached by browsers and later visits would never reach the API, breaking both
    visit counting and any future change to the target.
    """
    url = crud.get_by_short_code(db, short_code)
    if url is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Short code not found."
        )

    crud.increment_visit_count(db, short_code)
    return RedirectResponse(
        url=url.original_url, status_code=status.HTTP_307_TEMPORARY_REDIRECT
    )

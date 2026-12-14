import re
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, Optional
from urllib.parse import urlparse

from fastapi import BackgroundTasks, Depends, FastAPI, Form, HTTPException, Query, Request, status
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from app.analytics import is_preview_bot, parse_device_type, parse_referer
from app.auth import (
    SESSION_COOKIE_NAME,
    create_session_token,
    get_authenticated_user,
    verify_credentials,
)
from app.config import RESERVED_SLUGS, settings
from app.database import (
    check_db_health,
    create_link,
    delete_link,
    get_link_analytics,
    get_link_by_slug,
    init_db,
    list_links,
    record_click,
    update_link,
)
from app.qr import build_qr_bytes

BASE_DIR = Path(__file__).resolve().parent
SLUG_REGEX = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="go.hryalabs.web.id", docs_url=None, redoc_url=None, lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


class LinkCreatePayload(BaseModel):
    target_url: str
    slug: Optional[str] = None
    title: str = ""
    expires_at: Optional[str] = None


class LinkUpdatePayload(BaseModel):
    target_url: Optional[str] = None
    slug: Optional[str] = None
    title: Optional[str] = None
    is_active: Optional[bool] = None
    expires_at: Optional[str] = None


def _validate_target_url(raw_url: str) -> str:
    url = raw_url.strip()
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="URL tujuan wajib diawali http:// atau https:// dan memiliki domain yang valid.",
        )
    host = (parsed.hostname or "").lower()
    if settings.base_host and host == settings.base_host:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="URL tujuan tidak boleh mengarah ke domain shortlink sendiri.",
        )
    return url


def _validate_slug(raw_slug: Optional[str]) -> Optional[str]:
    if raw_slug is None:
        return None
    cleaned = raw_slug.strip().lstrip("/").lower()
    if not cleaned:
        return None
    if not SLUG_REGEX.match(cleaned):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Slug hanya boleh berisi huruf, angka, tanda hubung (-), atau garis bawah (_), maksimal 64 karakter.",
        )
    if cleaned in RESERVED_SLUGS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Slug '{cleaned}' dipakai oleh sistem dan tidak bisa digunakan.",
        )
    return cleaned


def _normalize_expires_at(raw_value: Optional[str]) -> Optional[str]:
    if raw_value is None:
        return None
    cleaned = raw_value.strip()
    if not cleaned:
        return None
    try:
        parsed = datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Format tanggal kedaluwarsa tidak valid.",
        ) from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def require_admin_api(request: Request) -> str:
    user = get_authenticated_user(request)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sesi berakhir. Silakan login kembali.",
        )
    return user


@app.get("/health", response_class=JSONResponse)
def health_check() -> dict[str, str]:
    if not check_db_health():
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Database unavailable")
    return {"status": "ok"}


@app.get("/manifest.webmanifest")
def web_manifest() -> FileResponse:
    return FileResponse(
        path=str(BASE_DIR / "static" / "manifest.webmanifest"),
        media_type="application/manifest+json",
    )


@app.get("/sw.js")
def service_worker() -> FileResponse:
    return FileResponse(
        path=str(BASE_DIR / "static" / "sw.js"),
        media_type="application/javascript",
        headers={"Service-Worker-Allowed": "/", "Cache-Control": "no-cache"},
    )


@app.get("/", response_class=HTMLResponse)
def admin_dashboard(request: Request):
    user = get_authenticated_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)
    return templates.TemplateResponse(
        request=request,
        name="admin.html",
        context={
            "user": user,
            "base_url": settings.base_url,
            "base_host": settings.base_host or "go.hryalabs.web.id",
        },
    )


@app.get("/admin")
def legacy_admin_redirect() -> RedirectResponse:
    return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    if get_authenticated_user(request):
        return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={"error": None, "username": "", "base_url": settings.base_url},
    )


@app.post("/login", response_class=HTMLResponse)
def login_submit(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
):
    if not verify_credentials(username.strip(), password):
        return templates.TemplateResponse(
            request=request,
            name="login.html",
            context={
                "error": "Username atau password tidak cocok.",
                "username": username.strip(),
                "base_url": settings.base_url,
            },
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    token = create_session_token(username.strip())
    response = RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=settings.session_max_age,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
    )
    return response


@app.post("/logout")
def logout_submit() -> RedirectResponse:
    response = RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)
    response.delete_cookie(key=SESSION_COOKIE_NAME, httponly=True, samesite="lax")
    return response


@app.get("/api/links")
def api_list_links(
    q: str = Query(default=""),
    link_status: Literal["all", "active", "inactive", "expired"] = Query(default="all", alias="status"),
    _: str = Depends(require_admin_api),
):
    return list_links(search=q, status=link_status)


@app.post("/api/links", status_code=status.HTTP_201_CREATED)
def api_create_link(payload: LinkCreatePayload, _: str = Depends(require_admin_api)):
    target_url = _validate_target_url(payload.target_url)
    slug = _validate_slug(payload.slug)
    expires_at = _normalize_expires_at(payload.expires_at)
    try:
        return create_link(
            target_url=target_url,
            slug=slug,
            title=payload.title,
            expires_at=expires_at,
        )
    except sqlite3.IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Slug '{slug}' sudah dipakai. Pilih slug lain atau kosongkan agar dibuat otomatis.",
        ) from exc


@app.patch("/api/links/{link_id}")
def api_update_link(link_id: int, payload: LinkUpdatePayload, _: str = Depends(require_admin_api)):
    fields = payload.model_fields_set
    target_url = _validate_target_url(payload.target_url) if "target_url" in fields and payload.target_url is not None else None
    slug = _validate_slug(payload.slug) if "slug" in fields and payload.slug is not None else None
    if "slug" in fields and slug is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Slug tidak boleh dikosongkan saat mengedit tautan.",
        )

    clear_expires = "expires_at" in fields and (payload.expires_at is None or payload.expires_at.strip() == "")
    expires_at = None if clear_expires else (_normalize_expires_at(payload.expires_at) if "expires_at" in fields else None)

    try:
        updated = update_link(
            link_id,
            slug=slug,
            target_url=target_url,
            title=payload.title if "title" in fields else None,
            is_active=payload.is_active if "is_active" in fields else None,
            expires_at=expires_at,
            clear_expires_at=clear_expires,
        )
    except sqlite3.IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Slug '{slug}' sudah dipakai tautan lain.",
        ) from exc

    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tautan tidak ditemukan.")
    return updated


@app.delete("/api/links/{link_id}", status_code=status.HTTP_204_NO_CONTENT)
def api_delete_link(link_id: int, _: str = Depends(require_admin_api)) -> Response:
    if not delete_link(link_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tautan tidak ditemukan.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get("/api/links/{link_id}/analytics")
def api_link_analytics(link_id: int, _: str = Depends(require_admin_api)):
    data = get_link_analytics(link_id)
    if not data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tautan tidak ditemukan.")
    return data


@app.get("/api/qr/{slug}")
def api_generate_qr(
    slug: str,
    fmt: Literal["svg", "png"] = Query(default="svg", alias="format"),
    scale: int = Query(default=10, ge=2, le=20),
    download: bool = Query(default=False),
    _: str = Depends(require_admin_api),
):
    link = get_link_by_slug(slug)
    if not link:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Slug tidak ditemukan.")

    payload, media_type = build_qr_bytes(link["short_url"], fmt=fmt, scale=scale)
    headers = {"Cache-Control": "no-store"}
    if download:
        headers["Content-Disposition"] = f'attachment; filename="qr-{link["slug"]}.{fmt}"'
    return Response(content=payload, media_type=media_type, headers=headers)


@app.get("/{slug}")
def redirect_slug(slug: str, request: Request, background_tasks: BackgroundTasks):
    link = get_link_by_slug(slug)
    if not link:
        return templates.TemplateResponse(
            request=request,
            name="error.html",
            context={
                "code": 404,
                "heading": "Tautan tidak ditemukan",
                "message": f"Slug /{slug} belum terdaftar atau sudah dihapus.",
                "home_url": settings.root_redirect_url or "/",
            },
            status_code=status.HTTP_404_NOT_FOUND,
        )

    if link["is_expired"]:
        return templates.TemplateResponse(
            request=request,
            name="error.html",
            context={
                "code": 410,
                "heading": "Tautan sudah kedaluwarsa",
                "message": f"Masa aktif untuk /{link['slug']} telah berakhir.",
                "home_url": settings.root_redirect_url or "/",
            },
            status_code=status.HTTP_410_GONE,
        )

    if not link["is_active"]:
        return templates.TemplateResponse(
            request=request,
            name="error.html",
            context={
                "code": 410,
                "heading": "Tautan sedang nonaktif",
                "message": f"Pemilik tautan menonaktifkan /{link['slug']} untuk sementara.",
                "home_url": settings.root_redirect_url or "/",
            },
            status_code=status.HTTP_410_GONE,
        )

    user_agent = request.headers.get("user-agent", "")
    # Skip link-preview crawlers so messaging apps do not inflate click counts.
    if not is_preview_bot(user_agent):
        referer = parse_referer(request.headers.get("referer", ""))
        device_type = parse_device_type(user_agent)
        background_tasks.add_task(record_click, link["id"], referer, device_type)

    return RedirectResponse(
        url=link["target_url"],
        status_code=status.HTTP_307_TEMPORARY_REDIRECT,
        headers={"Cache-Control": "no-store"},
    )

from __future__ import annotations

import hmac
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List, Optional

from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, Header, HTTPException, Query, Response, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func
from sqlalchemy.orm import Session

from .past_orders import past_orders_router
from .pagination import PageNumber, PAGE_SIZE, page_rows
from .catalogue import catalogue_router, seed_products
from .config import Settings, get_settings
from .database import SessionLocal, create_tables, get_db
from .email_service import QuoteMailError, deliver_quote_email, mail_is_configured, send_inquiry_emails_task, smtp_is_configured
from .models import Inquiry, InquirySource, MediaAsset
from .schemas import ALLOWED_SECTIONS, InquiryCreate, InquiryOut, InquiryResponse, LeadSource, MediaAssetOut
from .seed import seed_default_media
from .storage import delete_stored_file, resolve_public_url, save_upload


def require_admin_key(
    x_admin_key: Optional[str] = Header(default=None, alias="X-Admin-Key"),
    settings: Settings = Depends(get_settings),
) -> None:
    if settings.admin_api_key in ("", "change-this-admin-key"):
        raise HTTPException(503, "Configure a private ADMIN_API_KEY on the server.")
    if not x_admin_key or not hmac.compare_digest(x_admin_key.encode(), settings.admin_api_key.encode()):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-Admin-Key header.",
        )


def serialize_media(asset: MediaAsset, settings: Settings) -> MediaAssetOut:
    return MediaAssetOut(
        id=asset.id,
        section=asset.section,
        slot_key=asset.slot_key,
        title=asset.title,
        alt_text=asset.alt_text,
        storage_backend=asset.storage_backend,
        storage_key=asset.storage_key,
        url=resolve_public_url(asset.public_url, settings),
        mime_type=asset.mime_type,
        size_bytes=asset.size_bytes,
        sort_order=asset.sort_order,
        updated_at=asset.updated_at,
    )


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    Path(settings.upload_dir).resolve().mkdir(parents=True, exist_ok=True)
    create_tables()
    db = SessionLocal()
    try:
        seed_default_media(db, settings)
        seed_products(db)
    finally:
        db.close()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    upload_root = Path(settings.upload_dir).resolve()
    upload_root.mkdir(parents=True, exist_ok=True)

    application = FastAPI(
        title="Crown Carbon Brush API",
        version="1.0.0",
        description="Backend API for product/site media storage and technical contact inquiries.",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_origin_regex=settings.cors_origin_regex.strip() or None,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.mount("/uploads", StaticFiles(directory=str(upload_root)), name="uploads")

    @application.get("/api/health")
    def health_check() -> dict:
        return {
            "status": "ok",
            "storage_backend": settings.storage_backend,
            "smtp_configured": smtp_is_configured(settings),
            "email_configured": mail_is_configured(settings),
        }

    @application.get("/api/media", response_model=List[MediaAssetOut])
    def list_media(
        section: Optional[str] = Query(default=None),
        slot_key: Optional[str] = Query(default=None, max_length=80),
        page: PageNumber = 1,
        db: Session = Depends(get_db),
    ) -> List[MediaAssetOut]:
        query = db.query(MediaAsset)
        if section:
            normalized = section.strip().lower()
            if normalized not in ALLOWED_SECTIONS:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid section '{section}'. Allowed: {', '.join(ALLOWED_SECTIONS)}",
                )
            query = query.filter(MediaAsset.section == normalized)

        if slot_key:
            query = query.filter(MediaAsset.slot_key == slot_key)
        assets = (query.order_by(MediaAsset.section, MediaAsset.sort_order, MediaAsset.id)
                  .offset(((page or 1) - 1) * PAGE_SIZE).limit(PAGE_SIZE).all())
        return [serialize_media(asset, settings) for asset in assets]

    @application.post(
        "/api/media/upload",
        response_model=MediaAssetOut,
        status_code=status.HTTP_201_CREATED,
        dependencies=[Depends(require_admin_key)],
    )
    async def upload_media(
        file: UploadFile = File(...),
        section: str = Form(...),
        slot_key: str = Form(...),
        title: str = Form(default=""),
        alt_text: str = Form(default=""),
        sort_order: int = Form(default=0),
        db: Session = Depends(get_db),
    ) -> MediaAssetOut:
        normalized_section = section.strip().lower()
        if normalized_section not in ALLOWED_SECTIONS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid section '{section}'. Allowed: {', '.join(ALLOWED_SECTIONS)}",
            )
        normalized_slot = slot_key.strip().lower()
        if not normalized_slot:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="slot_key is required.",
            )

        stored = await save_upload(file, normalized_section, normalized_slot, settings)

        existing = (
            db.query(MediaAsset)
            .filter(
                MediaAsset.section == normalized_section,
                MediaAsset.slot_key == normalized_slot,
            )
            .first()
        )

        if existing is not None:
            old_backend = existing.storage_backend
            old_key = existing.storage_key
            existing.title = title.strip() or existing.title
            existing.alt_text = alt_text.strip() or existing.alt_text
            existing.storage_backend = stored.storage_backend
            existing.storage_key = stored.storage_key
            existing.public_url = stored.public_url
            existing.mime_type = stored.mime_type
            existing.size_bytes = stored.size_bytes
            existing.sort_order = sort_order
            db.commit()
            db.refresh(existing)
            if old_key != stored.storage_key:
                delete_stored_file(old_backend, old_key, settings)
            return serialize_media(existing, settings)

        asset = MediaAsset(
            section=normalized_section,
            slot_key=normalized_slot,
            title=title.strip() or normalized_slot.replace("-", " ").title(),
            alt_text=alt_text.strip() or title.strip() or normalized_slot,
            storage_backend=stored.storage_backend,
            storage_key=stored.storage_key,
            public_url=stored.public_url,
            mime_type=stored.mime_type,
            size_bytes=stored.size_bytes,
            sort_order=sort_order,
        )
        db.add(asset)
        db.commit()
        db.refresh(asset)
        return serialize_media(asset, settings)

    @application.delete(
        "/api/media/{media_id}",
        status_code=status.HTTP_204_NO_CONTENT,
        dependencies=[Depends(require_admin_key)],
    )
    def delete_media(media_id: int, db: Session = Depends(get_db)) -> None:
        asset = db.query(MediaAsset).filter(MediaAsset.id == media_id).first()
        if asset is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media asset not found.")
        files = [(item.storage_backend, item.storage_key) for item in [asset, *asset.gallery]]
        db.delete(asset)
        db.commit()
        for backend, key in files:
            delete_stored_file(backend, key, settings)

    @application.post(
        "/api/inquiries",
        response_model=InquiryResponse,
        status_code=status.HTTP_201_CREATED,
    )
    def create_inquiry(
        payload: InquiryCreate,
        background_tasks: BackgroundTasks,
        db: Session = Depends(get_db),
    ) -> InquiryResponse:
        email_ready = mail_is_configured(settings)
        inquiry = Inquiry(
            name=payload.name,
            company=payload.company,
            email=str(payload.email),
            phone=payload.phone,
            category=payload.category,
            message=payload.message,
            email_sent=False,
            email_error=None if email_ready else "Email sender not configured; saved to database",
        )
        db.add(inquiry)
        if payload.attribution:
            db.flush()
            db.add(InquirySource(inquiry_id=inquiry.id, source=payload.attribution.source,
                                 notice_version=payload.attribution.notice_version))
        db.commit()
        db.refresh(inquiry)

        if email_ready:
            background_tasks.add_task(send_inquiry_emails_task, inquiry.id, settings)

        return InquiryResponse(
            id=inquiry.id,
            status="received",
            message="Inquiry received successfully.",
            email_queued=email_ready,
        )

    @application.post("/api/admin/inquiries/{inquiry_id}/confirmation", dependencies=[Depends(require_admin_key)])
    def send_missing_confirmation(inquiry_id: int, db: Session = Depends(get_db)) -> dict:
        if not mail_is_configured(settings):
            raise HTTPException(503, "Quote email sender is not configured.")
        try:
            result = deliver_quote_email(db, inquiry_id, "customer", settings)
        except QuoteMailError as exc:
            raise HTTPException(502, "The sender did not confirm acceptance.") from exc
        if result == "missing":
            raise HTTPException(404, "Quote request not found.")
        return {"id": inquiry_id, "status": result}

    @application.get("/api/admin/leads", dependencies=[Depends(require_admin_key)])
    def quote_leads(response: Response, page: PageNumber = 1, source: Optional[LeadSource] = None,
                    db: Session = Depends(get_db)):
        response.headers["Cache-Control"] = "private, no-store"
        query = db.query(Inquiry, InquirySource.source).outerjoin(InquirySource)
        if source:
            query = query.filter(InquirySource.source == source)
        rows, has_next = page_rows(query.order_by(Inquiry.created_at.desc(), Inquiry.id.desc()), page)
        items = []
        for inquiry, channel in rows:
            created = inquiry.created_at
            items.append(dict(id=inquiry.id, name=inquiry.name, company=inquiry.company,
                              email=inquiry.email, phone=inquiry.phone, message=inquiry.message,
                              category=inquiry.category, source=channel,
                              created_at=created if created.tzinfo else created.replace(tzinfo=timezone.utc)))
        result = {"items": items, "has_next": has_next}
        if page == 1:
            since = datetime.now(timezone.utc) - timedelta(days=30)
            counts = (db.query(InquirySource.source, func.count(Inquiry.id)).select_from(Inquiry)
                      .outerjoin(InquirySource).filter(Inquiry.created_at >= since)
                      .group_by(InquirySource.source).order_by(func.count(Inquiry.id).desc()).all())
            result["last_30_days"] = [{"source": channel, "count": count} for channel, count in counts]
        return result

    @application.get(
        "/api/inquiries",
        response_model=List[InquiryOut],
        dependencies=[Depends(require_admin_key)],
    )
    def list_inquiries(
        limit: int = Query(default=50, ge=1, le=200),
        db: Session = Depends(get_db),
    ) -> List[InquiryOut]:
        rows = db.query(Inquiry).order_by(Inquiry.created_at.desc(), Inquiry.id.desc()).limit(limit).all()
        return [InquiryOut.model_validate(row) for row in rows]

    application.include_router(past_orders_router(require_admin_key))
    application.include_router(catalogue_router(require_admin_key))
    return application


app = create_app()

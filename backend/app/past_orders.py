from datetime import datetime
import re
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from .config import get_settings
from .database import get_db
from .pagination import PageNumber, page_result, page_rows
from .models import MediaAsset, OrderGalleryItem, PastOrder, utc_now
from .schemas import ALLOWED_CATEGORIES
from .storage import delete_stored_file, resolve_public_url, save_upload


def serialize(asset, private=False):
    order = asset.past_order
    # Older deliveries stored a free-form caption, sometimes prefixed with quantity and month.
    size, month, caption = None, None, asset.alt_text
    if not order:
        fields = caption.split(" · ", 2)
        match = re.fullmatch(r"([\d,]+) pieces", fields[0])
        if match and len(fields) > 1:
            try:
                month = datetime.strptime(fields[1], "%B %Y").strftime("%Y-%m")
                size = int(match.group(1).replace(",", ""))
                caption = fields[2] if len(fields) > 2 else ""
            except ValueError:
                pass
    result = dict(id=asset.id, title=asset.title, image_url=resolve_public_url(asset.public_url, get_settings()),
                  category=order.category if order else None, description=order.description if order else caption,
                  batch_size=order.batch_size if order else size, dispatch_month=order.dispatch_month if order else month,
                  is_sample=asset.slot_key == "local-preview-carbon-brush-sample")
    result["media"] = [
        {"url": resolve_public_url(item.public_url, get_settings()),
         "kind": "video" if item.mime_type.startswith("video/") else "image"}
        for item in [asset, *asset.gallery]
    ]
    if private:
        result["revision"] = asset.updated_at.isoformat()
        result["user_id"] = order.user_id if order else None
    return result


def list_orders(db, page, private=False, category=""):
    rows = db.query(MediaAsset).options(joinedload(MediaAsset.past_order), selectinload(MediaAsset.gallery)).filter_by(section="delivery")
    if category:
        rows = rows.join(MediaAsset.past_order).filter(PastOrder.category == category)
    items, more = page_rows(rows.order_by(MediaAsset.updated_at.desc(), MediaAsset.id.desc()), page)
    return page_result([serialize(row, private) for row in items], more, page)


def past_orders_router(require_admin):
    router = APIRouter(prefix="/api")
    protected = [Depends(require_admin)]

    @router.get("/past-orders")
    def published(response: Response, page: PageNumber = None, category: str = "", db: Session = Depends(get_db)):
        response.headers["Cache-Control"] = "no-store"
        return list_orders(db, page, category=category)

    @router.get("/admin/past-orders", dependencies=protected)
    def managed(response: Response, page: PageNumber = None, db: Session = Depends(get_db)):
        response.headers["Cache-Control"] = "private, no-store"
        return list_orders(db, page, private=True)

    @router.post("/admin/past-orders/gallery", dependencies=protected, status_code=201)
    @router.post("/admin/past-orders", dependencies=protected, status_code=201)
    async def publish(request_id: UUID = Form(...), title: str = Form(..., max_length=160),
                      category: str = Form(...), batch_size: int = Form(..., ge=1, le=999999999),
                      dispatch_month: str = Form(..., pattern=r"^[0-9]{4}-(0[1-9]|1[0-2])$"),
                      description: str = Form("", max_length=2000), user_id: Optional[str] = Form(None, max_length=120),
                      file: List[UploadFile] = File(...), db: Session = Depends(get_db)):
        if not title.strip() or category not in ALLOWED_CATEGORIES:
            raise HTTPException(422, "Enter a title and choose a category.")
        if len(file) > 8:
            raise HTTPException(422, "Choose up to 8 photos or videos per order.")
        slot = str(request_id)
        def existing():
            return db.query(MediaAsset).filter_by(section="delivery", slot_key=slot).first()
        previous = existing()
        if previous:
            return serialize(previous, True)
        settings = get_settings()
        uploads = []
        try:
            for attachment in file:
                uploads.append(await save_upload(attachment, "delivery", slot, settings, gallery=True))
            cover, *remaining = uploads
            asset = MediaAsset(section="delivery", slot_key=slot, title=title.strip(), alt_text=title.strip(),
                               **vars(cover))
            asset.gallery = [OrderGalleryItem(**vars(item)) for item in remaining]
            asset.past_order = PastOrder(category=category, description=description.strip(), batch_size=batch_size,
                                         dispatch_month=dispatch_month, user_id=(user_id or "").strip() or None)
            db.add(asset)
            db.commit()
        except Exception as error:
            db.rollback()
            for stored in uploads:
                delete_stored_file(stored.storage_backend, stored.storage_key, settings)
            if isinstance(error, IntegrityError):
                winner = existing()
                if winner:
                    return serialize(winner, True)
            raise
        return serialize(asset, True)

    @router.put("/admin/past-orders/{order_id}", dependencies=protected)
    async def edit(order_id: int, revision: str = Form(...), title: str = Form(..., max_length=160),
                   category: str = Form(...), batch_size: int = Form(..., ge=1, le=999999999),
                   dispatch_month: str = Form(..., pattern=r"^[0-9]{4}-(0[1-9]|1[0-2])$"),
                   description: str = Form("", max_length=2000), user_id: str = Form("", max_length=120),
                   replace_gallery: bool = Form(False), file: List[UploadFile] = File(default=[]), db: Session = Depends(get_db)):
        asset = db.query(MediaAsset).filter_by(id=order_id, section="delivery").with_for_update().first()
        if asset is None:
            raise HTTPException(404, "Order no longer exists.")
        if asset.updated_at.isoformat() != revision:
            raise HTTPException(409, "This order changed. Refresh the list and reopen it to edit.")
        if not title.strip() or category not in ALLOWED_CATEGORIES:
            raise HTTPException(422, "Enter a title and choose a category.")
        if replace_gallery and not file:
            raise HTTPException(422, "Choose a new cover photo or video.")
        existing_count = 0 if replace_gallery else len(asset.gallery) + 1
        if len(file) + existing_count > 8:
            raise HTTPException(422, "An order can contain up to 8 photos or videos.")
        settings = get_settings()
        uploads = []
        replaced = []
        try:
            for attachment in file:
                uploads.append(await save_upload(attachment, "delivery", asset.slot_key, settings, gallery=True))
            remaining = uploads
            if replace_gallery:
                replaced = [(item.storage_backend, item.storage_key) for item in [asset, *asset.gallery]]
                cover, *remaining = uploads
                for name, value in vars(cover).items():
                    setattr(asset, name, value)
                asset.gallery.clear()
            asset.gallery.extend(OrderGalleryItem(**vars(item)) for item in remaining)
            asset.title = asset.alt_text = title.strip()
            asset.updated_at = utc_now()
            order = asset.past_order or PastOrder()
            order.category, order.batch_size, order.dispatch_month = category, batch_size, dispatch_month
            order.description, order.user_id = description.strip(), user_id.strip() or None
            asset.past_order = order
            db.commit()
        except Exception:
            db.rollback()
            for stored in uploads:
                delete_stored_file(stored.storage_backend, stored.storage_key, settings)
            raise
        for backend, key in replaced:
            delete_stored_file(backend, key, settings)
        return serialize(asset, True)

    return router

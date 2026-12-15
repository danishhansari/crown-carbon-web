from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint

from sqlalchemy.orm import relationship

from .database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class MediaAsset(Base):
    """Metadata and public URL reference for images stored in object storage or disk."""

    __tablename__ = "media_assets"
    __table_args__ = (
        UniqueConstraint("section", "slot_key", name="uq_media_section_slot"),
    )

    id = Column(Integer, primary_key=True, index=True)
    past_order = relationship("PastOrder", back_populates="asset", uselist=False, cascade="all, delete-orphan")
    gallery = relationship("OrderGalleryItem", order_by="OrderGalleryItem.id", cascade="all, delete-orphan")
    section = Column(String(40), nullable=False, index=True)  # product | hero | about
    slot_key = Column(String(80), nullable=False, index=True)
    title = Column(String(160), nullable=False, default="")
    alt_text = Column(String(240), nullable=False, default="")
    storage_backend = Column(String(20), nullable=False, default="local")
    storage_key = Column(String(255), nullable=False)
    public_url = Column(String(500), nullable=False)
    mime_type = Column(String(80), nullable=False, default="image/jpeg")
    size_bytes = Column(Integer, nullable=False, default=0)
    sort_order = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at = Column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )


class Inquiry(Base):
    """Customer technical inquiry submitted through the contact form."""

    __tablename__ = "inquiries"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    company = Column(String(160), nullable=True)
    email = Column(String(254), nullable=False, index=True)
    phone = Column(String(40), nullable=True)
    category = Column(String(80), nullable=False, default="carbon-brushes")
    message = Column(Text, nullable=False)
    email_sent = Column(Boolean, nullable=False, default=False)
    email_error = Column(String(500), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class InquirySource(Base):
    __tablename__ = "inquiry_sources"

    inquiry_id = Column(Integer, ForeignKey("inquiries.id", ondelete="CASCADE"), primary_key=True)
    source = Column(String(32), nullable=False, index=True)
    notice_version = Column(String(8), nullable=False)


class InquiryEmailReceipt(Base):
    __tablename__ = "inquiry_email_receipts"

    inquiry_id = Column(Integer, ForeignKey("inquiries.id", ondelete="CASCADE"), primary_key=True)
    recipient = Column(String(16), primary_key=True)
    accepted_at = Column(DateTime(timezone=True), nullable=False, default=utc_now)


class Product(Base):
    __tablename__ = "catalogue_products"

    id = Column(String(80), primary_key=True)
    category = Column(String(80), nullable=False)
    name = Column(String(160), nullable=False)
    description = Column(Text, nullable=False)
    specifications = Column(Text, nullable=False, default="")
    name_hi = Column(String(160), nullable=False, default="")
    description_hi = Column(Text, nullable=False, default="")
    specifications_hi = Column(Text, nullable=False, default="")
    published = Column(Boolean, nullable=False, default=False)
    image_url = Column(String(500), nullable=False)
    image_key = Column(String(255), nullable=False, default="")
    image_backend = Column(String(20), nullable=False, default="")
    position = Column(Integer, nullable=False, default=100)
    revision = Column(Integer, nullable=False, default=1)
    __mapper_args__ = {"version_id_col": revision}


class PastOrder(Base):
    """Structured dispatch details. The linked asset holds the title and image."""
    __tablename__ = "past_orders"

    id = Column(Integer, ForeignKey("media_assets.id", ondelete="CASCADE"), primary_key=True)
    user_id = Column(String(120), nullable=True)
    category = Column(String(80), nullable=False)
    description = Column(Text, nullable=False, default="")
    batch_size = Column(Integer, nullable=False)
    dispatch_month = Column(String(7), nullable=False)

    asset = relationship("MediaAsset", back_populates="past_order")

class OrderGalleryItem(Base):
    __tablename__ = "order_gallery_items"

    id = Column(Integer, primary_key=True)
    asset_id = Column(Integer, ForeignKey("media_assets.id", ondelete="CASCADE"), nullable=False, index=True)
    storage_backend = Column(String(20), nullable=False)
    storage_key = Column(String(255), nullable=False)
    public_url = Column(String(500), nullable=False)
    mime_type = Column(String(80), nullable=False)
    size_bytes = Column(Integer, nullable=False)

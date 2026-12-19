from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from typing import Dict, List, Optional, Tuple

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


async def _run_asgi_request(
    app,
    method: str,
    path: str,
    headers: Optional[Dict[str, str]] = None,
    body: bytes = b"",
    query_string: bytes = b"",
) -> Tuple[int, Dict[str, str], bytes]:
    """Minimal stdlib-only ASGI test caller so tests work without optional httpx."""
    raw_headers = [(b"host", b"testserver")]
    for key, val in (headers or {}).items():
        raw_headers.append((key.lower().encode("latin-1"), val.encode("latin-1")))

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method.upper(),
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("latin-1"),
        "query_string": query_string,
        "headers": raw_headers,
        "client": ("127.0.0.1", 50000),
        "server": ("testserver", 80),
    }

    sent_messages: List[dict] = []
    body_sent = False

    async def receive():
        nonlocal body_sent
        if not body_sent:
            body_sent = True
            return {"type": "http.request", "body": body, "more_body": False}
        return {"type": "http.disconnect"}

    async def send(message: dict):
        sent_messages.append(message)

    await app(scope, receive, send)

    status_code = 500
    resp_headers: Dict[str, str] = {}
    resp_chunks: List[bytes] = []
    for msg in sent_messages:
        if msg["type"] == "http.response.start":
            status_code = msg["status"]
            resp_headers = {
                k.decode("latin-1").lower(): v.decode("latin-1")
                for k, v in msg.get("headers", [])
            }
        elif msg["type"] == "http.response.body":
            resp_chunks.append(msg.get("body", b""))

    return status_code, resp_headers, b"".join(resp_chunks)


def _build_multipart_body(
    fields: Dict[str, str],
    file_field: str,
    filename: str,
    content_type: str,
    file_bytes: bytes,
) -> Tuple[bytes, str]:
    boundary = "----CrownCarbonTestBoundary7d9f1a"
    parts: List[bytes] = []
    for name, value in fields.items():
        parts.append(
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
            f"{value}\r\n".encode("utf-8")
        )
    parts.append(
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="{file_field}"; filename="{filename}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n".encode("utf-8")
        + file_bytes
        + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


class BackendApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        db_path = Path(self.tmp_dir.name) / "test.db"
        upload_dir = Path(self.tmp_dir.name) / "uploads"
        os.environ["DATABASE_URL"] = f"sqlite:///{db_path}"
        os.environ["UPLOAD_DIR"] = str(upload_dir)
        os.environ["ADMIN_API_KEY"] = "test-admin-secret"
        os.environ["SMTP_USER"] = ""
        os.environ["SMTP_PASS"] = ""

        from app.config import get_settings
        from app.database import SessionLocal, create_tables, reconfigure_engine
        from app.main import create_app
        from app.catalogue import seed_products
        from app.seed import seed_default_media

        get_settings.cache_clear()
        settings = get_settings()
        reconfigure_engine(settings.database_url)
        upload_dir.mkdir(parents=True, exist_ok=True)
        create_tables()
        db = SessionLocal()
        try:
            seed_default_media(db, settings)
            seed_products(db)
        finally:
            db.close()

        self.app = create_app()

    def tearDown(self) -> None:
        from app.database import engine

        engine.dispose()
        self.tmp_dir.cleanup()

    def request(
        self,
        method: str,
        path: str,
        headers: Optional[Dict[str, str]] = None,
        json_body: Optional[dict] = None,
        raw_body: bytes = b"",
        query_string: bytes = b"",
    ) -> Tuple[int, Dict[str, str], bytes]:
        req_headers = dict(headers or {})
        body = raw_body
        if json_body is not None:
            body = json.dumps(json_body).encode("utf-8")
            req_headers.setdefault("content-type", "application/json")
        return asyncio.run(
            _run_asgi_request(
                self.app,
                method=method,
                path=path,
                headers=req_headers,
                body=body,
                query_string=query_string,
            )
        )

    def test_health_and_seeded_media(self) -> None:
        status_code, _, body = self.request("GET", "/api/health")
        self.assertEqual(status_code, 200)
        self.assertEqual(json.loads(body)["status"], "ok")

        status_code, _, body = self.request(
            "GET", "/api/media", query_string=b"section=product"
        )
        self.assertEqual(status_code, 200)
        items = json.loads(body)
        self.assertGreaterEqual(len(items), 4)

    def test_cors_preflight_allows_local_ports_and_lan(self) -> None:
        for origin in (
            "http://localhost:3000",
            "http://localhost:3001",
            "http://127.0.0.1:3001",
            "http://192.168.1.50:3000",
        ):
            status_code, headers, _ = self.request(
                "OPTIONS",
                "/api/inquiries",
                headers={
                    "origin": origin,
                    "access-control-request-method": "POST",
                    "access-control-request-headers": "content-type",
                },
            )
            self.assertEqual(status_code, 200, f"Preflight failed for {origin}")
            self.assertEqual(headers.get("access-control-allow-origin"), origin)

    def test_inquiry_submission_and_admin_list(self) -> None:
        status_code, _, body = self.request(
            "POST",
            "/api/inquiries",
            json_body={
                "name": "Test Buyer",
                "company": "Industrial Motors Ltd",
                "email": "buyer@example.com",
                "phone": "+91 9999999999",
                "category": "carbon-brushes",
                "message": "Need quote for 200 EG251 carbon brushes.",
            },
        )
        self.assertEqual(status_code, 201)
        self.assertEqual(json.loads(body)["status"], "received")

        unauth_status, _, _ = self.request("GET", "/api/inquiries")
        self.assertEqual(unauth_status, 401)

        auth_status, _, auth_body = self.request(
            "GET",
            "/api/inquiries",
            headers={"X-Admin-Key": "test-admin-secret"},
        )
        self.assertEqual(auth_status, 200)
        rows = json.loads(auth_body)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["email"], "buyer@example.com")

    def test_private_lead_sources_require_an_affirmative_choice(self):
        quote = {"name": "Test Buyer", "email": "buyer@example.com", "message": "Please quote 200 EG224 brushes."}
        source = {"source": "google_business_profile", "consent": True, "notice_version": "v1"}
        admin = {"X-Admin-Key": "test-admin-secret"}
        for invalid in ({**source, "consent": False}, {**source, "source": "https://example.com/buyer"},
                        {**source, "notice_version": "unknown"}, {**source, "tracking_id": "abc"}):
            with self.subTest(invalid=invalid):
                self.assertEqual(self.request("POST", "/api/inquiries", json_body={**quote, "attribution": invalid})[0], 422)

        for _ in range(10):
            self.assertEqual(self.request("POST", "/api/inquiries", json_body=quote)[0], 201)
        status, _, body = self.request("POST", "/api/inquiries", json_body={**quote, "attribution": source})
        self.assertEqual(status, 201)
        self.assertNotIn("source", json.loads(body))
        self.assertEqual(self.request("GET", "/api/admin/leads")[0], 401)

        status, headers, data = self.request("GET", "/api/admin/leads", headers=admin)
        self.assertEqual(status, 200)
        self.assertIn("no-store", headers["cache-control"])
        page = json.loads(data)
        self.assertTrue(page["has_next"])
        self.assertEqual(len(page["items"]), 10)
        self.assertEqual(page["items"][0]["source"], "google_business_profile")
        self.assertEqual({row["source"]: row["count"] for row in page["last_30_days"]},
                         {None: 10, "google_business_profile": 1})
        last = json.loads(self.request("GET", "/api/admin/leads", headers=admin, query_string=b"page=2")[2])
        self.assertEqual(len(last["items"]), 1)
        self.assertIsNone(last["items"][0]["source"])
        self.assertFalse(last["has_next"])
        filtered = json.loads(self.request("GET", "/api/admin/leads", headers=admin,
                                           query_string=b"source=google_business_profile")[2])
        self.assertEqual([row["id"] for row in filtered["items"]], [json.loads(body)["id"]])

    def test_saved_quote_confirmation_can_be_recovered_once(self):
        from app.config import get_settings

        settings = get_settings()
        headers = {"X-Admin-Key": "test-admin-secret"}
        _, _, data = self.request("POST", "/api/inquiries", json_body={
            "name": "Test Buyer", "email": "buyer@example.com",
            "message": "Please quote 200 EG224 brushes.", "category": "carbon-brushes",
        })
        path = f"/api/admin/inquiries/{json.loads(data)['id']}/confirmation"
        with patch.object(settings, "quote_mail_url", "https://example.test/mail"), \
             patch.object(settings, "quote_mail_token", "test-token"), \
             patch("app.email_service.send_message") as mail:
            self.assertEqual(self.request("POST", path)[0], 401)
            mail.side_effect = RuntimeError("Sender unavailable")
            self.assertEqual(self.request("POST", path, headers=headers)[0], 502)
            mail.side_effect = None
            self.assertEqual(json.loads(self.request("POST", path, headers=headers)[2])["status"], "sent")
            self.assertEqual(json.loads(self.request("POST", path, headers=headers)[2])["status"], "already_sent")
            self.assertEqual(mail.call_count, 2)
            message = mail.call_args.args[0]
            self.assertEqual(message["To"], "buyer@example.com")
            self.assertIn("Please quote 200 EG224 brushes.", message.get_content())
            self.assertIn("Part: Carbon brushes", message.get_content())

    def test_structured_order_publishing(self):
        from uuid import uuid4
        headers = {"X-Admin-Key": "test-admin-secret"}
        fields = dict(request_id=str(uuid4()), title="Pump brush", category="carbon-brushes",
                      description="Replacement batch", user_id="private-reference",
                      batch_size="250", dispatch_month="2026-11")
        photo = (BACKEND_DIR.parent / "public/product-imgs/holder.jpeg").read_bytes()

        def publish(auth):
            data, mime = _build_multipart_body(fields, "file", "batch.jpg", "image/jpeg", photo)
            return self.request("POST", "/api/admin/past-orders",
                                headers={**auth, "content-type": mime}, raw_body=data)

        self.assertEqual(publish({})[0], 401)
        fields["batch_size"] = "0"
        self.assertEqual(publish(headers)[0], 422)
        fields["batch_size"] = "250"
        status, _, body = publish(headers)
        self.assertEqual(status, 201)
        order = json.loads(body)
        self.assertEqual(order["user_id"], "private-reference")
        self.assertEqual(json.loads(publish(headers)[2])["id"], order["id"])
        public = json.loads(self.request("GET", "/api/past-orders")[2])
        self.assertEqual(len(public), 1)
        self.assertEqual(public[0]["batch_size"], 250)
        self.assertEqual(public[0]["description"], "Replacement batch")
        self.assertNotIn("user_id", public[0])
        edit_path = "/api/admin/past-orders/" + str(order["id"])
        def edit(revision, replace=False):
            changes = dict(fields, revision=revision, title="EG-224", replace_gallery=str(replace))
            data, mime = _build_multipart_body(changes, "file", "second.jpg", "image/jpeg", photo)
            return self.request("PUT", edit_path, headers={**headers, "content-type": mime}, raw_body=data)

        status, _, body = edit(order["revision"])
        self.assertEqual(status, 200, body)
        edited = json.loads(body)
        self.assertEqual(edit(order["revision"])[0], 409)
        published = json.loads(self.request("GET", "/api/past-orders")[2])[0]
        self.assertEqual(published["title"], "EG-224")
        self.assertEqual(len(published["media"]), 2)
        self.assertEqual(published["media"][0]["url"], order["image_url"])
        status, _, body = edit(edited["revision"], replace=True)
        self.assertEqual(status, 200, body)
        self.assertEqual(len(json.loads(body)["media"]), 1)
        self.assertEqual(self.request("DELETE", "/api/media/" + str(order["id"]), headers=headers)[0], 204)
        self.assertEqual(json.loads(self.request("GET", "/api/past-orders")[2]), [])

    def test_catalogue_draft_publish_and_revision(self) -> None:
        from uuid import uuid4
        product_id = str(uuid4())
        path = "/api/admin/products/" + product_id
        details = dict(category="carbon-brushes", name="Example brush",
                       description="For sample matching", published=False)
        image = (BACKEND_DIR.parent / "public/product-imgs/holder.jpeg").read_bytes()
        headers = {"X-Admin-Key": "test-admin-secret"}
        def save(revision, authenticated=True):
            body, mime = _build_multipart_body(
                {"revision": str(revision), "details": json.dumps(details)},
                "photo", "sample.jpg", "image/jpeg", image)
            return self.request("PUT", path, headers={"content-type": mime,
                                **(headers if authenticated else {})}, raw_body=body)
        def public():
            return json.loads(self.request("GET", "/api/products")[2])

        self.assertEqual(len(public()), 4)
        self.assertEqual(save(0, False)[0], 401)
        self.assertEqual(save(0)[0], 200)
        self.assertNotIn(product_id, [p["id"] for p in public()])
        self.assertIn(product_id, [p["id"] for p in json.loads(
            self.request("GET", "/api/admin/products", headers=headers)[2])])
        details["published"] = True
        self.assertEqual(save(1)[0], 200)
        published = next(p for p in public() if p["id"] == product_id)
        self.assertEqual(published["name"], details["name"])
        self.assertEqual(published["revision"], 2)
        self.assertEqual(save(1)[0], 409)
        details["published"] = False
        self.assertEqual(save(2)[0], 200)
        self.assertNotIn(product_id, [p["id"] for p in public()])

    def test_catalogue_pages_and_public_discovery(self):
        from app.database import SessionLocal
        from app.models import Product

        with SessionLocal() as db:
            for i in range(102):
                db.add(Product(id=f"brush-{i:03}", category="carbon-brushes", name="Motor brush",
                               description="Made to size", image_url="/test.png", published=i != 101))
            db.commit()

        auth = {"X-Admin-Key": "test-admin-secret"}
        def get(path, query=b"", headers=None):
            status, _, body = self.request("GET", path, query_string=query, headers=headers)
            self.assertEqual(status, 200)
            return json.loads(body)

        self.assertEqual(len(get("/api/products")), 10)
        seen = []
        for page in range(1, 12):
            batch = get("/api/products", f"page={page}&category=carbon-brushes".encode())
            self.assertEqual(len(batch["items"]), 10 if page < 11 else 2)
            self.assertEqual(batch["has_next"], page < 11)
            seen.extend(row["id"] for row in batch["items"])
        self.assertEqual(len(set(seen)), 102)
        self.assertEqual(set(seen), set(get("/api/brush-ids")))
        self.assertEqual(get("/api/products/brush-100")["id"], "brush-100")
        self.assertEqual(self.request("GET", "/api/products/brush-101")[0], 404)
        self.assertEqual(len(get("/api/admin/products", b"page=2", auth)["items"]), 10)
        self.assertEqual(self.request("GET", "/api/admin/products", query_string=b"page=2")[0], 401)
        self.assertEqual(self.request("GET", "/api/products", query_string=b"page=0")[0], 422)

    def test_delivery_pages_and_targeted_hero(self):
        from app.database import SessionLocal
        from app.models import MediaAsset, PastOrder

        with SessionLocal() as db:
            for i in range(21):
                asset = MediaAsset(section="delivery", slot_key=str(i), title=f"Batch {i}",
                                   storage_key=f"test/{i}", public_url="/test.png")
                asset.past_order = PastOrder(category="springs" if i == 0 else "carbon-brushes",
                                             batch_size=10, dispatch_month="2026-10", user_id="private")
                db.add(asset)
            db.commit()

        def order_page(page, category="carbon-brushes", private=False):
            headers = {"X-Admin-Key": "test-admin-secret"} if private else {}
            path = "/api/admin/past-orders" if private else "/api/past-orders"
            status, _, body = self.request("GET", path, headers=headers,
                query_string=f"page={page}&category={category}".encode())
            self.assertEqual(status, 200)
            return json.loads(body)
        first, second = order_page(1), order_page(2)
        self.assertTrue(first["has_next"])
        self.assertFalse(second["has_next"])
        self.assertEqual(len({r["id"] for r in first["items"] + second["items"]}), 20)
        self.assertTrue(all("user_id" not in row for row in first["items"]))
        self.assertEqual(order_page(3)["items"], [])
        self.assertEqual(len(order_page(1, "springs")["items"]), 1)
        self.assertEqual(order_page(3, private=True)["items"][0]["user_id"], "private")
        self.assertEqual(len(json.loads(self.request("GET", "/api/media")[2])), 10)
        hero = json.loads(self.request("GET", "/api/media", query_string=b"section=hero&slot_key=hero-1")[2])
        self.assertEqual([image["slot_key"] for image in hero], ["hero-1"])

    def test_upload_and_delete_media(self) -> None:
        png_bytes = (BACKEND_DIR.parent / "public/product-imgs/slip_ring_unit.png").read_bytes()
        multipart_body, content_type = _build_multipart_body(
            fields={
                "section": "product",
                "slot_key": "carbon-brushes",
                "title": "Updated Carbon Brush",
                "alt_text": "Updated brush image",
                "sort_order": "1",
            },
            file_field="file",
            filename="brush.png",
            content_type="image/png",
            file_bytes=png_bytes,
        )
        upload_status, _, upload_body = self.request(
            "POST",
            "/api/media/upload",
            headers={
                "X-Admin-Key": "test-admin-secret",
                "content-type": content_type,
                "content-length": str(len(multipart_body)),
            },
            raw_body=multipart_body,
        )
        self.assertEqual(upload_status, 201, upload_body.decode("utf-8", "ignore"))
        uploaded = json.loads(upload_body)
        self.assertIn("/uploads/product/carbon-brushes-", uploaded["url"])
        from PIL import Image, ImageChops
        from io import BytesIO
        stored = Path(self.tmp_dir.name) / "uploads" / uploaded["storage_key"]
        with Image.open(BytesIO(png_bytes)) as original, Image.open(stored) as branded:
            self.assertEqual(original.size, branded.size)
            diff = ImageChops.difference(original.convert("RGB"), branded.convert("RGB")).getbbox()
            self.assertIsNotNone(diff)
            self.assertGreater(diff[0], original.width * 0.7)
            self.assertGreater(diff[1], original.height * 0.7)
        self.assertEqual(uploaded["size_bytes"], stored.stat().st_size)

        delete_status, _, _ = self.request(
            "DELETE",
            f"/api/media/{uploaded['id']}",
            headers={"X-Admin-Key": "test-admin-secret"},
        )
        self.assertEqual(delete_status, 204)


if __name__ == "__main__":
    unittest.main()

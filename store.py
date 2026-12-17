"""Talks to the Supabase database.

Every call runs as the signed-in staff member (their access token), so the
database's own rules decide what they may see and change.
"""
import os
import time
import uuid

import httpx
from supabase import ClientOptions, create_client

SUPABASE_URL = os.environ.get("SUPABASE_URL", "https://hvueuixrsqbxofmbhybf.supabase.co")
# The publishable key is meant to be public: access is enforced by database rules.
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "sb_publishable_tO6Lh0zQeCvVGhL_arXGDg_p0elVWIA")


PHOTO_BUCKET = "product-photos"
# One connection pool for the whole process: a fresh client per call meant a new
# TLS handshake to Supabase on every query. Tokens go in per-request headers, so sharing is safe.
_http = httpx.Client(timeout=120, follow_redirects=True)


class StoreError(Exception):
    """An error with a message that can be shown to staff (Thai)."""


def _friendly(err: Exception) -> StoreError:
    text = str(err)
    if "not_enough_stock" in text:
        return StoreError("สต็อกไม่พอ")
    if "not_staff" in text:
        return StoreError("บัญชีนี้ยังไม่ได้รับสิทธิ์")
    if "product_not_found" in text:
        return StoreError("ไม่พบสินค้านี้ อาจถูกลบไปแล้ว")
    if "count_not_found_or_applied" in text:
        return StoreError("รายการนี้อัปเดตสต็อกไปแล้ว")
    if "23505" in text or "duplicate key" in text:
        return StoreError("บาร์โค้ดนี้มีอยู่ในระบบแล้ว")
    return StoreError("เกิดข้อผิดพลาด ลองใหม่อีกครั้ง")


def _client():
    return create_client(
        SUPABASE_URL,
        SUPABASE_KEY,
        ClientOptions(auto_refresh_token=False, persist_session=False, httpx_client=_http),
    )


class SupabaseStore:
    # ---------- sign in ----------
    def sign_in(self, email: str, password: str) -> dict:
        try:
            res = _client().auth.sign_in_with_password({"email": email, "password": password})
        except Exception as err:  # wrong password, unconfirmed user, network
            if "Invalid login" in str(err):
                raise StoreError("อีเมลหรือรหัสผ่านไม่ถูกต้อง") from err
            raise StoreError("เข้าสู่ระบบไม่สำเร็จ ลองใหม่อีกครั้ง") from err
        return self._session_dict(res.session, res.user.email)

    def refresh(self, sess: dict) -> dict:
        res = _client().auth.refresh_session(sess["refresh_token"])
        return self._session_dict(res.session, sess["email"])

    @staticmethod
    def _session_dict(s, email) -> dict:
        return {
            "access_token": s.access_token,
            "refresh_token": s.refresh_token,
            "expires_at": s.expires_at or int(time.time()) + 3000,
            "email": email,
        }

    # ---------- data, as the signed-in user ----------
    def _db(self, token: str):
        c = _client()
        c.postgrest.auth(token)
        return c

    def is_staff(self, token: str) -> bool:
        return bool(self._db(token).rpc("is_staff").execute().data)

    def all_products(self, token: str) -> list[dict]:
        """Every product, fetched 1,000 at a time (the server's page limit)."""
        db, out, start = self._db(token), [], 0
        while True:
            page = (db.table("products").select("*").order("name").order("id")
                    .range(start, start + 999).execute().data)
            out.extend(page)
            if len(page) < 1000:
                return out
            start += 1000

    def stats(self, token: str) -> dict:
        rows = self._db(token).rpc("stock_stats").execute().data
        r = rows[0] if rows else {}
        return {"items": r.get("items", 0), "units": r.get("units", 0),
                "low": r.get("low", 0), "out": r.get("out_of_stock", 0)}

    def search(self, token: str, q: str, limit: int = 100) -> list[dict]:
        q = "".join(ch for ch in q if ch not in ',()"\\*%')[:100].strip()
        if not q:
            return []
        cond = ",".join(f'{col}.ilike."*{q}*"' for col in ("name", "barcode", "part_no", "brand", "location"))
        return (self._db(token).table("products").select("*").or_(cond)
                .order("name").limit(limit).execute().data)

    def low(self, token: str, limit: int = 200) -> list[dict]:
        return self._db(token).rpc("low_stock", {"p_limit": limit}).execute().data

    def recent(self, token: str, limit: int = 50) -> list[dict]:
        return (self._db(token).table("products").select("*")
                .order("updated_at", desc=True).limit(limit).execute().data)

    def product(self, token: str, pid: str) -> dict | None:
        rows = self._db(token).table("products").select("*").eq("id", pid).limit(1).execute().data
        return rows[0] if rows else None

    def find(self, token: str, code: str) -> dict | None:
        db = self._db(token)
        rows = db.table("products").select("*").eq("barcode", code).limit(1).execute().data
        if not rows:
            rows = db.table("products").select("*").ilike("part_no", code).limit(1).execute().data
        return rows[0] if rows else None

    def moves(self, token: str, pid: str | None = None, limit: int = 20) -> list[dict]:
        q = self._db(token).table("stock_moves").select(
            "change,qty_after,note,by_email,created_at,product_id,products(name)"
        )
        if pid:
            q = q.eq("product_id", pid)
        return q.order("created_at", desc=True).limit(limit).execute().data

    def create(self, token: str, data: dict, start_qty: int) -> dict:
        try:
            row = self._db(token).table("products").insert(data).execute().data[0]
            if start_qty > 0:
                row["qty"] = self.move(token, row["id"], start_qty, "สต็อกเริ่มต้น")
            return row
        except StoreError:
            raise
        except Exception as err:
            raise _friendly(err) from err

    def update(self, token: str, pid: str, data: dict) -> None:
        try:
            self._db(token).table("products").update(data).eq("id", pid).execute()
        except Exception as err:
            raise _friendly(err) from err

    def delete(self, token: str, pid: str) -> None:
        try:
            paths = [r["path"] for r in self._db(token).table("product_photos")
                     .select("path").eq("product_id", pid).execute().data]
            self._db(token).table("products").delete().eq("id", pid).execute()
            if paths:
                self._bucket(token).remove(paths)
        except Exception as err:
            raise _friendly(err) from err

    def move(self, token: str, pid: str, change: int, note: str) -> int:
        try:
            res = self._db(token).rpc(
                "move_stock", {"p_product": pid, "p_change": change, "p_note": note or None}
            ).execute()
            return int(res.data)
        except Exception as err:
            raise _friendly(err) from err

    # ---------- stock-count checklists ----------
    def counts(self, token: str, limit: int = 50) -> list[dict]:
        return (self._db(token).table("stock_counts")
                .select("*,stock_count_items(count)")
                .order("created_at", desc=True).limit(limit).execute().data)

    def count(self, token: str, cid: str) -> dict | None:
        rows = self._db(token).table("stock_counts").select("*").eq("id", cid).limit(1).execute().data
        return rows[0] if rows else None

    def count_items(self, token: str, cid: str) -> list[dict]:
        return (self._db(token).table("stock_count_items").select("*")
                .eq("count_id", cid).order("created_at").execute().data)

    def create_count(self, token: str, title: str) -> dict:
        try:
            return self._db(token).table("stock_counts").insert({"title": title}).execute().data[0]
        except Exception as err:
            raise _friendly(err) from err

    def update_count(self, token: str, cid: str, data: dict) -> None:
        try:
            self._db(token).table("stock_counts").update(data).eq("id", cid).execute()
        except Exception as err:
            raise _friendly(err) from err

    def delete_count(self, token: str, cid: str) -> None:
        try:
            self._db(token).table("stock_counts").delete().eq("id", cid).execute()
        except Exception as err:
            raise _friendly(err) from err

    def add_to_count(self, token: str, cid: str, p: dict) -> dict:
        """Add a product to the checklist, or add 1 if it is already there."""
        db = self._db(token)
        try:
            rows = (db.table("stock_count_items").select("*")
                    .eq("count_id", cid).eq("barcode", p["barcode"]).limit(1).execute().data)
            if rows:
                item = rows[0]
                db.table("stock_count_items").update({"counted": item["counted"] + 1}).eq("id", item["id"]).execute()
                item["counted"] += 1
                return item
            return db.table("stock_count_items").insert({
                "count_id": cid, "product_id": p["id"], "barcode": p["barcode"], "name": p["name"],
                "part_no": p.get("part_no"), "location": p.get("location"),
                "counted": 1, "system_qty": p["qty"],
            }).execute().data[0]
        except Exception as err:
            raise _friendly(err) from err

    def set_item(self, token: str, cid: str, item_id: int, counted: int) -> None:
        try:
            (self._db(token).table("stock_count_items").update({"counted": counted})
             .eq("id", item_id).eq("count_id", cid).execute())
        except Exception as err:
            raise _friendly(err) from err

    def remove_item(self, token: str, cid: str, item_id: int) -> None:
        try:
            self._db(token).table("stock_count_items").delete().eq("id", item_id).eq("count_id", cid).execute()
        except Exception as err:
            raise _friendly(err) from err

    def apply_count(self, token: str, cid: str) -> int:
        try:
            return int(self._db(token).rpc("apply_count", {"p_count": cid}).execute().data)
        except Exception as err:
            raise _friendly(err) from err

    # ---------- product photos (recognition) ----------
    def _bucket(self, token: str):
        c = create_client(SUPABASE_URL, SUPABASE_KEY, ClientOptions(
            auto_refresh_token=False, persist_session=False, httpx_client=_http,
            headers={"Authorization": f"Bearer {token}"}))
        return c.storage.from_(PHOTO_BUCKET)

    def _sign(self, token: str, rows: list[dict]) -> list[dict]:
        """Add a temporary link (url) to each row's photo; the bucket is private."""
        paths = [r["path"] for r in rows if r.get("path")]
        if paths:
            try:
                urls = {u["path"]: u["signedUrl"] for u in self._bucket(token).create_signed_urls(paths, 3600)}
            except Exception:
                urls = {}
            for r in rows:
                r["url"] = urls.get(r.get("path"))
        return rows

    def add_photo(self, token: str, pid: str, jpeg: bytes, embedding: list[float], source: str = "teach") -> None:
        path = f"{pid}/{uuid.uuid4().hex}.jpg"
        bucket = self._bucket(token)
        try:
            bucket.upload(path, jpeg, {"content-type": "image/jpeg"})
        except Exception as err:
            raise StoreError("อัปโหลดรูปไม่สำเร็จ ลองใหม่อีกครั้ง") from err
        try:
            self._db(token).table("product_photos").insert({
                "product_id": pid, "path": path, "source": source,
                "embedding": "[" + ",".join(map(str, embedding)) + "]",
            }).execute()
        except Exception as err:
            try:
                bucket.remove([path])
            except Exception:
                pass
            raise _friendly(err) from err

    def photos(self, token: str, pid: str) -> list[dict]:
        rows = (self._db(token).table("product_photos").select("id,path,source,by_email,created_at")
                .eq("product_id", pid).order("created_at", desc=True).execute().data)
        return self._sign(token, rows)

    def delete_photo(self, token: str, pid: str, photo_id: int) -> None:
        try:
            rows = (self._db(token).table("product_photos").delete()
                    .eq("id", photo_id).eq("product_id", pid).execute().data)
            if rows:
                self._bucket(token).remove([rows[0]["path"]])
        except Exception as err:
            raise _friendly(err) from err

    def match_photo(self, token: str, embedding: list[float], limit: int = 5, sign: bool = True) -> list[dict]:
        rows = self._db(token).rpc("match_photo", {
            "p_embedding": "[" + ",".join(map(str, embedding)) + "]", "p_limit": limit,
        }).execute().data
        return self._sign(token, rows) if sign else rows

    def photo_count(self, token: str) -> int:
        res = self._db(token).table("product_photos").select("id", count="exact").limit(1).execute()
        return res.count or 0

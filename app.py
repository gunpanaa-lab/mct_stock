"""MCT stock scanner: a small Flask web app for tracking parts by barcode.

Run locally:   python app.py          (then open http://localhost:5050)
Run on a host: gunicorn app:app
"""
import base64
import binascii
import csv
import io
import os
import secrets
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from functools import wraps

from flask import (Flask, Response, abort, flash, jsonify, redirect,
                   render_template, request, session, url_for)
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

import vision
from store import StoreError, SupabaseStore

app = Flask(__name__)
# Behind nginx: trust its X-Forwarded-* headers so links and cookies use https
from werkzeug.middleware.proxy_fix import ProxyFix  # noqa: E402
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
app.secret_key = os.environ.get("SECRET_KEY")
if not app.secret_key:
    if __name__ != "__main__":
        raise RuntimeError("Set the SECRET_KEY environment variable (any long random text).")
    app.secret_key = "dev-only-not-secret"
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "1") == "1",
    PERMANENT_SESSION_LIFETIME=timedelta(days=30),
    MAX_CONTENT_LENGTH=40 * 1024 * 1024,  # several phone photos at once
)
store = SupabaseStore()
BANGKOK = timezone(timedelta(hours=7))
THAI_MONTHS = ["ม.ค.", "ก.พ.", "มี.ค.", "เม.ย.", "พ.ค.", "มิ.ย.",
               "ก.ค.", "ส.ค.", "ก.ย.", "ต.ค.", "พ.ย.", "ธ.ค."]


# ---------- helpers ----------
@app.template_filter("when")
def when(ts: str) -> str:
    try:
        d = datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(BANGKOK)
    except (AttributeError, ValueError):
        return ""
    return f"{d.day} {THAI_MONTHS[d.month - 1]} {d:%H:%M}"


@app.template_filter("who")
def who(email) -> str:
    return (email or "").split("@")[0]


def is_low(p: dict) -> bool:
    return p["qty"] <= 0 or (p["min_qty"] > 0 and p["qty"] <= p["min_qty"])


app.jinja_env.globals["is_low"] = is_low

_pool = ThreadPoolExecutor(16)


def together(*calls):
    """Run independent database calls at the same time; each one waits on the network."""
    return [f.result() for f in [_pool.submit(c) for c in calls]]


def asset(filename: str) -> str:
    """Static file link that changes when the file changes, so phones never keep an old copy."""
    try:
        v = int(os.path.getmtime(os.path.join(app.static_folder, filename)))
    except OSError:
        v = 0
    return url_for("static", filename=filename, v=v)


app.jinja_env.globals["asset"] = asset


def to_int(value, default=0, minimum=0) -> int:
    try:
        return max(minimum, int(float(value)))
    except (TypeError, ValueError):
        return default


def clean(value):
    value = (value or "").strip()
    return value or None


@app.before_request
def csrf_protect():
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(32)
    if request.method == "POST" and request.form.get("csrf") != session["csrf"]:
        abort(400)


app.jinja_env.globals["csrf"] = lambda: session.get("csrf", "")


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        auth = session.get("auth")
        if not auth:
            return redirect(url_for("login"))
        if auth["expires_at"] - 60 < time.time():  # refresh the Supabase token
            try:
                session["auth"] = store.refresh(auth)
            except Exception:
                session.pop("auth", None)
                flash("กรุณาเข้าสู่ระบบอีกครั้ง")
                return redirect(url_for("login"))
        return view(session["auth"]["access_token"], *args, **kwargs)
    return wrapper


# ---------- sign in / out ----------
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        try:
            auth = store.sign_in(request.form.get("email", "").strip(), request.form.get("password", ""))
            if not store.is_staff(auth["access_token"]):
                raise StoreError("บัญชีนี้ยังไม่ได้รับสิทธิ์ใช้งาน กรุณาติดต่อเจ้าของร้าน")
        except StoreError as err:
            flash(str(err))
            return render_template("login.html"), 401
        session.clear()
        session.permanent = True
        session["auth"] = auth
        return redirect(url_for("index"))
    return render_template("login.html")


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# ---------- main screen ----------
@app.get("/")
@login_required
def index(token):
    q = request.args.get("q", "").strip()
    only_low = request.args.get("low") == "1"
    if q:
        listing = lambda: store.search(token, q)  # noqa: E731
    elif only_low:
        listing = lambda: store.low(token)  # noqa: E731
    else:
        listing = lambda: store.recent(token)  # noqa: E731
    shown, stats, moves = together(listing, lambda: store.stats(token), lambda: store.moves(token))
    if q and only_low:
        shown = [p for p in shown if is_low(p)]
    return render_template("index.html", products=shown, stats=stats, q=q,
                           only_low=only_low, moves=moves)


@app.get("/find")
@login_required
def find(token):
    code = request.args.get("code", "").strip()
    if not code:
        return redirect(url_for("index"))
    p = store.find(token, code)
    if p:
        return redirect(url_for("product", pid=p["id"]))
    return redirect(url_for("new_product", code=code))


# ---------- one part ----------
@app.get("/p/<pid>")
@login_required
def product(token, pid):
    p, moves, photos = together(lambda: store.product(token, pid), lambda: store.moves(token, pid, 10),
                                lambda: store.photos(token, pid))
    if not p:
        flash("ไม่พบสินค้านี้")
        return redirect(url_for("index"))
    return render_template("product.html", p=p, moves=moves, photos=photos)


@app.post("/p/<pid>/move")
@login_required
def move(token, pid):
    amount = to_int(request.form.get("amount"), 0)
    sign = 1 if request.form.get("direction") == "in" else -1
    if amount < 1:
        flash("กรุณาใส่จำนวนตั้งแต่ 1 ขึ้นไป")
    else:
        try:
            now = store.move(token, pid, sign * amount, clean(request.form.get("note")))
            flash(f"{'รับเข้า' if sign > 0 else 'เบิกออก'} {amount} ชิ้น คงเหลือ {now} ชิ้น")
        except StoreError as err:
            flash(str(err))
    return redirect(url_for("product", pid=pid))


def form_data():
    f = request.form
    return {
        "name": clean(f.get("name")),
        "part_no": clean(f.get("part_no")),
        "brand": clean(f.get("brand")),
        "location": clean(f.get("location")),
        "min_qty": to_int(f.get("min_qty")),
    }


@app.route("/new", methods=["GET", "POST"])
@login_required
def new_product(token):
    code = (request.values.get("code") or "").strip()
    if not code:
        return redirect(url_for("index"))
    if request.method == "POST":
        data = form_data()
        if not data["name"]:
            flash("กรุณาใส่ชื่อสินค้า")
        else:
            try:
                row = store.create(token, {**data, "barcode": code}, to_int(request.form.get("qty")))
                flash("บันทึกแล้ว")
                cid = request.form.get("count")
                if cid:
                    store.add_to_count(token, cid, row)
                    return redirect(url_for("count_view", cid=cid))
                return redirect(url_for("product", pid=row["id"]))
            except StoreError as err:
                flash(str(err))
    return render_template("form.html", p=None, code=code, count=request.values.get("count", ""))


@app.route("/p/<pid>/edit", methods=["GET", "POST"])
@login_required
def edit_product(token, pid):
    p = store.product(token, pid)
    if not p:
        return redirect(url_for("index"))
    if request.method == "POST":
        data = form_data()
        if not data["name"]:
            flash("กรุณาใส่ชื่อสินค้า")
        else:
            try:
                store.update(token, pid, data)
                flash("บันทึกแล้ว")
                return redirect(url_for("product", pid=pid))
            except StoreError as err:
                flash(str(err))
    return render_template("form.html", p=p, code=p["barcode"])


@app.post("/p/<pid>/delete")
@login_required
def delete_product(token, pid):
    if request.form.get("confirm") != "yes":
        flash("ติ๊กช่องยืนยันก่อนลบ")
        return redirect(url_for("edit_product", pid=pid))
    try:
        store.delete(token, pid)
        flash("ลบอะไหล่แล้ว")
    except StoreError as err:
        flash(str(err))
    return redirect(url_for("index"))


# ---------- recognise products from photos ----------
MAX_TEACH_PHOTOS = 10


def teach(token, pid, data: bytes, source="teach") -> None:
    img = vision.open_photo(data)
    store.add_photo(token, pid, vision.jpeg(img), vision.embed(img), source)


@app.post("/p/<pid>/photos")
@login_required
def add_photos(token, pid):
    files = [f for f in request.files.getlist("photos") if f and f.filename][:MAX_TEACH_PHOTOS]
    added = 0
    for f in files:
        try:
            teach(token, pid, f.read())
            added += 1
        except (vision.PhotoError, StoreError) as err:
            flash(str(err))
    if added:
        flash(f"เพิ่มรูปแล้ว {added} รูป ระบบจำสินค้านี้จากรูปได้แล้ว")
    elif not files:
        flash("ยังไม่ได้เลือกรูป")
    return redirect(url_for("product", pid=pid, _anchor="photos"))


@app.post("/p/<pid>/photos/<int:photo_id>/delete")
@login_required
def delete_photo(token, pid, photo_id):
    try:
        store.delete_photo(token, pid, photo_id)
        flash("ลบรูปแล้ว")
    except StoreError as err:
        flash(str(err))
    return redirect(url_for("product", pid=pid, _anchor="photos"))


def match_label(similarity: float) -> str:
    if similarity >= 0.80:
        return "ตรงมาก"
    if similarity >= 0.65:
        return "ใกล้เคียง"
    return "ไม่แน่ใจ"


app.jinja_env.globals["match_label"] = match_label


@app.post("/photo-search")
@login_required
def photo_search(token):
    cid = request.form.get("count", "")
    back = url_for("count_view", cid=cid) if cid else url_for("index")
    f = request.files.get("photo")
    if not f or not f.filename:
        flash("ยังไม่ได้ถ่ายรูป")
        return redirect(back)
    try:
        img = vision.open_photo(f.read())
        matches = store.match_photo(token, vision.embed(img), 5)
    except vision.PhotoError as err:
        flash(str(err))
        return redirect(back)
    if not matches:
        flash("ยังไม่มีรูปสินค้าในระบบ เปิดหน้าสินค้าแล้วกด ถ่ายรูปสอนระบบ ก่อน")
        return redirect(back)
    shot = base64.b64encode(vision.jpeg(img, 75)).decode()
    return render_template("photo_results.html", matches=matches, shot=shot, count=cid, back=back)


@app.post("/photo-search/live")
@login_required
def photo_live(token):
    """One frame from the live camera: return the closest products as JSON."""
    f = request.files.get("frame")
    if not f:
        return jsonify(ok=False, error="no frame"), 400
    try:
        img = vision.open_photo(f.read(), 448)
        rows = store.match_photo(token, vision.embed(img), 3, sign=False)
    except vision.PhotoError as err:
        return jsonify(ok=False, error=str(err)), 400
    return jsonify(ok=True, matches=[{
        "id": r["id"], "name": r["name"], "barcode": r["barcode"], "location": r.get("location"),
        "similarity": round(r["similarity"], 3), "label": match_label(r["similarity"]),
    } for r in rows])


@app.post("/photo-search/pick")
@login_required
def photo_pick(token):
    pid = request.form.get("pid", "")
    cid = request.form.get("count", "")
    p = store.product(token, pid)
    if not p:
        flash("ไม่พบสินค้านี้")
        return redirect(url_for("index"))
    if request.form.get("learn") == "1":  # keep the photo so the next search is better
        try:
            teach(token, pid, base64.b64decode(request.form.get("shot", ""), validate=True), "search")
        except (binascii.Error, vision.PhotoError, StoreError):
            pass
    if cid:
        return redirect(url_for("count_add", cid=cid, code=p["barcode"]))
    return redirect(url_for("product", pid=pid))


# ---------- stock-count checklists ----------
def thai_date(d: datetime) -> str:
    return f"{d.day} {THAI_MONTHS[d.month - 1]} {d.year + 543}"


@app.route("/counts", methods=["GET", "POST"])
@login_required
def counts(token):
    if request.method == "POST":
        title = clean(request.form.get("title")) or "ตรวจนับ " + thai_date(datetime.now(BANGKOK))
        try:
            c = store.create_count(token, title)
            return redirect(url_for("count_view", cid=c["id"]))
        except StoreError as err:
            flash(str(err))
    return render_template("counts.html", counts=store.counts(token),
                           default_title="ตรวจนับ " + thai_date(datetime.now(BANGKOK)))


def load_count(token, cid):
    c = store.count(token, cid)
    if not c:
        flash("ไม่พบรายการตรวจนับนี้")
    return c


@app.get("/counts/<cid>")
@login_required
def count_view(token, cid):
    c, items = together(lambda: store.count(token, cid), lambda: store.count_items(token, cid))
    if not c:
        flash("ไม่พบรายการตรวจนับนี้")
        return redirect(url_for("counts"))
    return render_template("count.html", c=c, items=items,
                           total=sum(i["counted"] for i in items),
                           now=thai_date(datetime.now(BANGKOK)) + datetime.now(BANGKOK).strftime(" %H:%M"))


@app.get("/counts/<cid>/add")
@login_required
def count_add(token, cid):
    code = request.args.get("code", "").strip()
    c = load_count(token, cid)
    if not c:
        return redirect(url_for("counts"))
    if not code:
        return redirect(url_for("count_view", cid=cid))
    if c["status"] != "open":
        flash("รายการนี้ปิดแล้ว เพิ่มสินค้าไม่ได้")
        return redirect(url_for("count_view", cid=cid))
    p = store.find(token, code)
    if not p:
        flash("บาร์โค้ดใหม่ เพิ่มข้อมูลอะไหล่ก่อน แล้วจะใส่ในรายการให้")
        return redirect(url_for("new_product", code=code, count=cid))
    try:
        item = store.add_to_count(token, cid, p)
    except StoreError as err:
        flash(str(err))
        return redirect(url_for("count_view", cid=cid))
    flash(f"เพิ่ม {p['name']} แล้ว (นับได้ {item['counted']})")
    return redirect(url_for("count_view", cid=cid, _anchor=f"i{item['id']}"))


@app.post("/counts/<cid>/items/<int:item_id>")
@login_required
def count_item_set(token, cid, item_id):
    counted = to_int(request.form.get("counted"), -1, -1)
    wants_json = request.headers.get("Accept") == "application/json"
    try:
        if request.form.get("remove") == "1":
            store.remove_item(token, cid, item_id)
        elif counted < 0:
            raise StoreError("จำนวนไม่ถูกต้อง")
        else:
            store.set_item(token, cid, item_id, counted)
    except StoreError as err:
        if wants_json:
            return jsonify(ok=False, error=str(err)), 400
        flash(str(err))
    if wants_json:
        return jsonify(ok=True)
    return redirect(url_for("count_view", cid=cid))


@app.post("/counts/<cid>/status")
@login_required
def count_status(token, cid):
    action = request.form.get("action")
    try:
        if action == "close":
            store.update_count(token, cid, {"status": "done", "finished_at": datetime.now(timezone.utc).isoformat()})
            flash("ปิดรายการแล้ว")
        elif action == "reopen":
            store.update_count(token, cid, {"status": "open", "finished_at": None})
            flash("เปิดรายการให้แก้ไขได้อีกครั้ง")
        elif action == "apply":
            if request.form.get("confirm") != "yes":
                flash("ติ๊กช่องยืนยันก่อนอัปเดตสต็อก")
            else:
                n = store.apply_count(token, cid)
                flash(f"อัปเดตสต็อกตามที่นับแล้ว ({n} รายการเปลี่ยน)")
        elif action == "delete":
            if request.form.get("confirm") != "yes":
                flash("ติ๊กช่องยืนยันก่อนลบ")
            else:
                store.delete_count(token, cid)
                flash("ลบรายการตรวจนับแล้ว")
                return redirect(url_for("counts"))
    except StoreError as err:
        flash(str(err))
    return redirect(url_for("count_view", cid=cid))


@app.get("/counts/<cid>.xlsx")
@login_required
def count_xlsx(token, cid):
    c = load_count(token, cid)
    if not c:
        return redirect(url_for("counts"))
    items = store.count_items(token, cid)
    wb = Workbook()
    ws = wb.active
    ws.title = "ตรวจนับ"
    ws.append([c["title"]])
    ws["A1"].font = Font(bold=True, size=14)
    created = datetime.fromisoformat(c["created_at"].replace("Z", "+00:00")).astimezone(BANGKOK)
    ws.append([f"วันที่ {thai_date(created)} {created:%H:%M}", f"ผู้สร้าง {who(c.get('created_by_email'))}"])
    ws.append([])
    head = ["ลำดับ", "บาร์โค้ด", "ชื่อสินค้า", "รหัสอะไหล่", "ชั้นวาง", "จำนวนที่นับ", "ในระบบตอนเพิ่ม", "ผลต่าง"]
    ws.append(head)
    for cell in ws[4]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="C8281E")
        cell.alignment = Alignment(horizontal="center")
    for n, i in enumerate(items, 1):
        sys_q = i["system_qty"]
        ws.append([n, i["barcode"], i["name"], i["part_no"] or "", i["location"] or "",
                   i["counted"], sys_q if sys_q is not None else "",
                   (i["counted"] - sys_q) if sys_q is not None else ""])
        ws.cell(row=ws.max_row, column=2).number_format = "@"  # keep leading zeros
    ws.append([])
    ws.append(["", "", "รวม", "", "", sum(i["counted"] for i in items)])
    ws.cell(row=ws.max_row, column=3).font = Font(bold=True)
    for col, width in zip("ABCDEFGH", (7, 18, 34, 16, 10, 12, 15, 9)):
        ws.column_dimensions[col].width = width
    buf = io.BytesIO()
    wb.save(buf)
    stamp = created.strftime("%Y-%m-%d")
    return Response(buf.getvalue(),
                    mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f"attachment; filename=stock-count-{stamp}.xlsx"})


# ---------- export ----------
@app.get("/export.csv")
@login_required
def export_csv(token):
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["บาร์โค้ด", "ชื่อสินค้า", "รหัสอะไหล่", "ยี่ห้อ", "ชั้นวาง", "จำนวน", "จุดสั่งซื้อ"])
    for p in store.all_products(token):
        w.writerow([p["barcode"], p["name"], p["part_no"] or "", p["brand"] or "",
                    p["location"] or "", p["qty"], p["min_qty"]])
    stamp = datetime.now(BANGKOK).strftime("%Y-%m-%d")
    return Response("﻿" + out.getvalue(), mimetype="text/csv",  # BOM so Excel shows Thai
                    headers={"Content-Disposition": f"attachment; filename=stock-{stamp}.csv"})


@app.get("/healthz")
def healthz():
    return "ok"


if __name__ == "__main__":
    os.environ.setdefault("COOKIE_SECURE", "0")
    app.config["SESSION_COOKIE_SECURE"] = False
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5050)), debug=False)

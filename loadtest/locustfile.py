"""Load test for the MCT stock app (Locust).

Pretends to be shop staff using their phones: open the home page, search,
scan barcodes, open products and stock-check lists. Read-only: it never
changes stock, products or lists, so it is safe to run against real data.

Setup (on the Mac, not on the server):
    pip install locust
    export MCT_EMAIL=staff@example.com MCT_PASSWORD='...'

Run with the web UI (open http://localhost:8089, pick users + ramp-up):
    locust -f loadtest/locustfile.py --host https://YOUR-SERVER StaffUser

Run without the UI, e.g. 20 staff for 3 minutes, CSV results in loadtest/out:
    locust -f loadtest/locustfile.py --host https://YOUR-SERVER StaffUser \
        --headless -u 20 -r 2 -t 3m --csv loadtest/out/u20

Photo search (heavy, runs the image model on the server) is a separate class.
Give it a real product photo and run it on its own with few users:
    MCT_PHOTO=~/Desktop/part.jpg locust -f loadtest/locustfile.py \
        --host https://YOUR-SERVER PhotoUser --headless -u 3 -r 1 -t 2m

It logs in ONCE and shares that session with every simulated user, because
Supabase limits how many sign-ins one address can make in a few minutes.
"""
import os
import random
import re

import requests
from locust import HttpUser, between, events, task

EMAIL = os.environ.get("MCT_EMAIL", "")
PASSWORD = os.environ.get("MCT_PASSWORD", "")
PHOTO = os.path.expanduser(os.environ.get("MCT_PHOTO", ""))

# Common words in part names, used for searches until real names are collected.
SEARCH_WORDS = ["ลูกปืน", "ซีล", "กรอง", "สายพาน", "ปะเก็น", "น็อต", "ไส้กรอง", "โอริง",
                "คูโบต้า", "ยันม่าร์", "ปั๊ม", "แหวน", "บูช", "สปริง", "ใบมีด"]

shared = {"cookies": None, "csrf": "", "pids": set(), "barcodes": set(), "counts": set(), "names": set()}

PID_RE = re.compile(r'href="/p/([^"/?#]+)"')
COUNT_RE = re.compile(r'href="/counts/([^"/?#.]+)"')
BARCODE_RE = re.compile(r"<small>(\d{6,14})</small>")
NAME_RE = re.compile(r"<strong>([^<]{3,80})</strong>")
CSRF_RE = re.compile(r'name="csrf" value="([^"]+)"')


def harvest(html: str) -> None:
    """Remember product ids, barcodes, names and list ids seen in a page."""
    shared["pids"].update(PID_RE.findall(html))
    shared["barcodes"].update(BARCODE_RE.findall(html))
    shared["counts"].update(c for c in COUNT_RE.findall(html) if c != "new")
    for name in NAME_RE.findall(html):
        words = [w for w in name.split() if len(w) >= 3]
        shared["names"].update(words[:2])


@events.test_start.add_listener
def login_once(environment, **_):
    try:
        _login(environment)
    except (Exception, SystemExit) as err:  # wrong address, server down, bad password: stop, don't fire 100 users at nothing
        print(f"\nSTOPPING: {err}\n")
        environment.runner.quit()


def _login(environment):
    if "your-domain" in (environment.host or "").lower():
        raise SystemExit("Replace YOUR-DOMAIN with the real address, e.g. https://mct.duckdns.org")
    if not EMAIL or not PASSWORD:
        raise SystemExit("Set MCT_EMAIL and MCT_PASSWORD (a staff login) before running.")
    host = environment.host.rstrip("/")
    s = requests.Session()
    page = s.get(host + "/login", timeout=30)
    token = CSRF_RE.search(page.text)
    if not token:
        raise SystemExit(f"Could not open {host}/login (HTTP {page.status_code}).")
    r = s.post(host + "/login", data={"csrf": token.group(1), "email": EMAIL, "password": PASSWORD},
               timeout=30, allow_redirects=False)
    if r.status_code == 400 and host.startswith("http://"):
        raise SystemExit("The app only sends its login cookie over https. For the copy on the Mac, "
                         "start it with COOKIE_SECURE=0, or test the https address.")
    if r.status_code in (301, 307, 308):
        raise SystemExit("The server redirects this address (usually http -> https). "
                         f"Use --host {r.headers.get('Location', '').split('/login')[0] or 'https://...'}")
    if r.status_code != 302:
        raise SystemExit(f"Login failed (HTTP {r.status_code}). Check MCT_EMAIL / MCT_PASSWORD.")
    # Collect real products and lists to use in the test.
    for path in ["/", "/counts"] + [f"/?q={w}" for w in random.sample(SEARCH_WORDS, 6)]:
        html = s.get(host + path, timeout=60).text
        harvest(html)
    shared["cookies"] = s.cookies.get_dict()  # after the first pages, so the csrf value is in it
    found = CSRF_RE.search(html)
    shared["csrf"] = found.group(1) if found else ""
    print(f"Logged in. Using {len(shared['pids'])} products, {len(shared['barcodes'])} barcodes, "
          f"{len(shared['counts'])} stock-check lists.")


class LoggedIn(HttpUser):
    abstract = True

    def on_start(self):
        if not shared["cookies"]:
            self.environment.runner.quit()
            return
        self.client.cookies.update(shared["cookies"])

    def get(self, path, name=None):
        with self.client.get(path, name=name or path, catch_response=True) as r:
            to_login = "/login" in (r.url or "")
            if r.status_code != 200 or to_login:
                r.failure(f"HTTP {r.status_code}" + (" (sent to login page)" if to_login else ""))
            elif len(shared["pids"]) < 500:
                harvest(r.text)
            return r


class StaffUser(LoggedIn):
    """A staff member on a phone: a few seconds between taps."""
    wait_time = between(2, 8)

    @task(3)
    def home(self):
        self.get("/")

    @task(4)
    def search(self):
        words = list(shared["names"]) or SEARCH_WORDS
        self.get("/?q=" + random.choice(words), name="/?q=[search]")

    @task(5)
    def scan_barcode(self):
        if shared["barcodes"]:
            # /find answers with a redirect to the product page; that page is fetched too.
            self.get("/find?code=" + random.choice(list(shared["barcodes"])), name="/find?code=[scan]")

    @task(4)
    def open_product(self):
        if shared["pids"]:
            self.get("/p/" + random.choice(list(shared["pids"])), name="/p/[id]")

    @task(1)
    def stock_checks(self):
        self.get("/counts")

    @task(2)
    def open_stock_check(self):
        if shared["counts"]:
            self.get("/counts/" + random.choice(list(shared["counts"])), name="/counts/[id]")


if PHOTO:
    with open(PHOTO, "rb") as fh:
        PHOTO_BYTES = fh.read()

    class PhotoUser(LoggedIn):
        """Live camera photo search: the phone sends a frame about once a second."""
        wait_time = between(1, 2)

        @task
        def live_frame(self):
            with self.client.post("/photo-search/live", name="/photo-search/live",
                                  data={"csrf": shared["csrf"]},
                                  files={"frame": ("frame.jpg", PHOTO_BYTES, "image/jpeg")},
                                  catch_response=True) as r:
                if r.status_code != 200:
                    r.failure(f"HTTP {r.status_code}")

"""main_page.py - runs the delivery_distribution website (and opens a public https link with ngrok).

Run :  python main_page.py
       -> starts the server AND an ngrok tunnel; the public https link is printed in the console.
       (running "uvicorn main_page:app" directly starts only the local server, without ngrok)

Put these in the .env file next to this file:
  NGROK_AUTHTOKEN=your_ngrok_token       (NGROK_AUTH_TOKEN / NGROK_TOKEN are accepted too)
  APP_USER=admin
  APP_PASSWORD=your_strong_password      (the site is public - always set your own password)

Environment variables (all optional):
  NGROK         0 = do not open the tunnel (local only)      (default 1)
  NGROK_DOMAIN  your reserved ngrok domain, e.g. name.ngrok-free.dev (default: random link every run)
  HOST          bind address              (default localhost - IPv4 + IPv6, ngrok reaches it locally)
  PORT          port                      (default 8000)
  RELOAD        1 = auto reload (dev)     (default off)
  APP_USER      basic-auth user           (default "admin")
  APP_PASSWORD  basic-auth password       (if empty -> NO login, local use only!)
  DATA_DIR      folder for the .db file and distribution_reports/ (default: this folder)
"""
import base64
import os
import re
import secrets
import sqlite3
import sys
from pathlib import Path
from typing import List, Optional

BASE = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("DATA_DIR", BASE)).resolve()
DATA_DIR.mkdir(parents=True, exist_ok=True)
if str(BASE) not in sys.path:          # modules are imported by name, keep them findable after chdir
    sys.path.insert(0, str(BASE))
os.chdir(DATA_DIR)                     # the DAL files use a relative DB name; f_functions uses os.getcwd()

# The DAL files print Hebrew names. On a Windows console that is not UTF-8 such a print() raises
# UnicodeEncodeError and breaks the request -> print in UTF-8 and never fail on a character.
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import pandas as pd
from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from a_dal_stores import initialize_stores, get_store, get_store_name
from b_dal_delivery import initialize_delivery_table, get_distribution_line, update_delivery_day
from c_dal_drivers import (initialize_drivers, get_drivers_name_ids_status, get_drivers_name_ids,
                           update_driver_available_not, reset_cartoons_count)
from d_dal_points import (initialize_point_distributions, get_all_dist_point,
                          update_day_point as dal_update_day_point, clear_day_point, insert_day_points_arr)
from e_dal_output_table import (initialize_output_table, get_all_rows_output, get_row_output,
                                update_output_count_driver_null, get_connection, get_current_day)
from eb_dal_output_table_two import create_output_table_two

initialize_stores()
initialize_drivers()
initialize_delivery_table()
initialize_point_distributions()
initialize_output_table()
create_output_table_two()

import a_router_store as r_store
import b_router_delivery as r_deliv
import c_router_drivers as r_drv
import d_router_points as r_pts
import e_router_output_table as r_out
import eb_router_output_table_two as r_out2
from f_functions import (counting_confirmation, convert_output_table_to_df,
                         allocation_division_distribution_points, merged_output_tables, export_excel,
                         insert_to_output_two_all_null)
from dotenv import load_dotenv

BASE = Path(__file__).resolve().parent
load_dotenv(BASE / ".env")          # real environment variables still win over the file

DATA_DIR = Path(os.environ.get("DATA_DIR", BASE)).resolve()

APP_USER = os.environ.get("APP_USER", "admin")
APP_PASSWORD = os.environ.get("APP_PASSWORD", "kidi8080")

app = FastAPI(title="delivery_distribution")
app.add_middleware(GZipMiddleware, minimum_size=1000)

for r in (r_store.stores_router, r_deliv.delivery_router, r_drv.drivers_router,
          r_pts.point_router, r_out.output_router, r_out2.output_two_router):
    app.include_router(r)
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")


# ---------------------------------------------------------------- phone / computer detection
# On a phone ONLY tab 1 (Cartoons Counting) works. Everything else is computer-only.
PHONE_UA = re.compile(r"iphone|ipod|android.+mobile|windows phone|iemobile|blackberry|opera mini|\bmobi", re.I)

# the only paths a phone may use: welcome page, the app page, static files, health, and tab 1's own api
PHONE_ALLOWED_EXACT = {"/", "/app", "/healthz", "/api/rows"}
PHONE_ALLOWED_PREFIX = ("/static/", "/api/counting/")

# False = the toolbar of tab 1 (set drivers available / change point driver / maintenance) is computer-only.
# Set to True to also give the toolbar to phones (its api paths are then allowed too).
PHONE_KEEP_TOOLBAR = False
PHONE_TOOLBAR_PREFIX = ("/api/drivers/", "/api/points/", "/api/maintenance/")


def is_phone(request: Request) -> bool:
    """True when the request comes from a phone.
    1) Client hint header sent by Chrome/Edge on phones ("?1" = mobile)
    2) the User-Agent
    3) the 'device=phone' cookie that common.js sets on touch-only small screens
       (catches phones that use 'Request desktop site')."""
    if request.headers.get("sec-ch-ua-mobile", "").strip() == "?1":
        return True
    if PHONE_UA.search(request.headers.get("user-agent", "")):
        return True
    return request.cookies.get("device") == "phone"


def phone_may_use(path: str) -> bool:
    if path in PHONE_ALLOWED_EXACT or path.startswith(PHONE_ALLOWED_PREFIX):
        return True
    return PHONE_KEEP_TOOLBAR and path.startswith(PHONE_TOOLBAR_PREFIX)


@app.middleware("http")
async def phone_guard(request: Request, call_next):
    """Server-side lock: a phone cannot reach any page, api or router except tab 1 (not only hidden in the UI)."""
    if is_phone(request) and not phone_may_use(request.url.path):
        if request.url.path.startswith(("/api/", "/stores", "/delivery", "/drivers", "/points",
                                        "/output_data", "/docs", "/redoc", "/openapi.json")):
            return JSONResponse({"ok": False, "detail": "This function is available only on a computer."},
                                status_code=403)
        return Response("This page is available only on a computer.", status_code=403)
    return await call_next(request)


# ---------------------------------------------------------------- public server: login + health
@app.middleware("http")
async def basic_auth(request: Request, call_next):
    """HTTP basic auth for the whole site (pages, API and the routers) when APP_PASSWORD is set."""
    if not APP_PASSWORD or request.url.path == "/healthz":
        return await call_next(request)
    header = request.headers.get("authorization", "")
    ok = False
    if header.lower().startswith("basic "):
        try:
            user, _, pwd = base64.b64decode(header[6:]).decode("utf-8").partition(":")
            ok = (secrets.compare_digest(user.encode(), APP_USER.encode()) and
                  secrets.compare_digest(pwd.encode(), APP_PASSWORD.encode()))
        except Exception:
            ok = False
    if ok:
        return await call_next(request)
    return Response("Login required", status_code=401,
                    headers={"WWW-Authenticate": 'Basic realm="delivery_distribution", charset="UTF-8"'})


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


# ---------------------------------------------------------------- pages
def _tpl(name: str) -> str:
    return (BASE / "templates" / name).read_text(encoding="utf-8")


SHELL = """<!doctype html><html lang="en" data-device="__DEVICE__"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#ffa94d"><title>Delivery Distribution</title>
<link rel="stylesheet" href="/static/style.css"><script src="/static/common.js"></script></head>
<body><div id="sky"></div>
<nav class="tabs"><a href="/" class="home">&#8962; Home</a><a href="#tab1">Count cartoons</a>__DESKTOP_NAV__</nav>
<main>__TABS__</main></body></html>"""

# tools_chooser.html = the "choose a tool" step at the bottom of the page; tabs 4, 5, 6 stay hidden until chosen
TAB_FILES = ("tab1_counting.html", "tab2_save_print.html", "tab3_database.html", "tools_chooser.html",
             "tab4_new_store.html", "tab5_new_driver.html", "tab6_change_line.html")


@app.get("/", response_class=HTMLResponse)
def welcome(request: Request):
    device = "phone" if is_phone(request) else "desktop"
    return _tpl("welcome.html").replace('<html lang="en">', f'<html lang="en" data-device="{device}">', 1)


DESKTOP_NAV = ('<a href="#tab2">Download Excel</a><a href="#tab3">Edit the database</a>'
               '<a href="#tools">More tools</a>')
DESKTOP_ONLY = re.compile(r"<!--DESKTOP_ONLY_START-->.*?<!--DESKTOP_ONLY_END-->", re.S)


@app.get("/app", response_class=HTMLResponse)
def landing(request: Request):
    if is_phone(request):                 # phone: tab 1 only (toolbar removed unless PHONE_KEEP_TOOLBAR)
        tab1 = _tpl(TAB_FILES[0])
        if not PHONE_KEEP_TOOLBAR:
            tab1 = DESKTOP_ONLY.sub("", tab1)
        return SHELL.replace("__DEVICE__", "phone").replace("__DESKTOP_NAV__", "").replace("__TABS__", tab1)
    tabs = "".join(_tpl(n).replace("<!--DESKTOP_ONLY_START-->", "").replace("<!--DESKTOP_ONLY_END-->", "")
                   for n in TAB_FILES)
    return SHELL.replace("__DEVICE__", "desktop").replace("__DESKTOP_NAV__", DESKTOP_NAV).replace("__TABS__", tabs)


def _records(df: pd.DataFrame):
    """DataFrame -> list of dicts with NaN replaced by None (valid JSON)."""
    return df.astype(object).where(pd.notna(df), None).to_dict("records")


# ---------------------------------------------------------------- tab 1 api (counting)
class CountRow(BaseModel):
    store_number: int
    cartoons: int = Field(..., ge=0)
    bags: int = Field(..., ge=0)
    note: Optional[str] = Field(None, max_length=200)      # free text, optional


class CountBatch(BaseModel):
    rows: List[CountRow]


@app.get("/api/rows")
def api_rows():
    """Tab 1: today's output rows sorted by store number, each with its store name (get_store_name)."""
    rows = sorted(get_all_rows_output() or [], key=lambda r: r["store_number"])
    for r in rows:
        name = get_store_name(int(r["store_number"]))
        r["store_name"] = str(name).replace("_", " ") if name else ""
    return {"rows": rows}


@app.post("/api/counting/row")
def api_count_row(row: CountRow):
    done = update_output_count_driver_null(st_number=row.store_number, count=row.cartoons + row.bags,
                                           note=(row.note or "").strip() or None)
    if done is None:
        raise HTTPException(404, f"Store number {row.store_number} not found in the output table.")
    return {"row": done}


@app.post("/api/counting/finish")
def api_count_finish(batch: CountBatch):
    if not batch.rows:
        raise HTTPException(400, "No rows were sent. Reload the page and count again.")

    missing = [r.store_number for r in batch.rows if get_row_output(r.store_number) is None]
    if missing:
        raise HTTPException(400, f"Store number(s) {missing} not found in the output table. "
                                 "Reload the page and count again.")

    # counting_confirmation(dataframe): store_numbers | cartoons_count (cartoons + bags) | note (text or None)
    df = pd.DataFrame({"store_numbers": [r.store_number for r in batch.rows],
                       "cartoons_count": [r.cartoons + r.bags for r in batch.rows],
                       "note": pd.Series([(r.note or "").strip() or None for r in batch.rows], dtype=object)})
    if not counting_confirmation(df):
        raise HTTPException(400, "The counts could not be saved: a store number was not found in the output table.")

    # allocation works on rows whose driver is NULL ("not allocated yet"). Safety net for databases that
    # were created with the old default (driver_id = 5 'nobody').
    with get_connection() as conn:
        conn.execute("UPDATE output_data SET driver_id = NULL, driver_name = NULL")

    full = convert_output_table_to_df()
    if full is None:
        raise HTTPException(409, "The output table is empty.")
    full = full.rename(columns={"store_number": "store_numbers", "store_count": "cartoons_count"})

    try:
        result = allocation_division_distribution_points(full)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, f"Allocation failed: {type(e).__name__}: {e}")
    if result is None:
        raise HTTPException(409, "Allocation did not run. Check that every store has a distribution point today.")

    # every store that still has no driver (NaN) goes to output_data_two
    try:
        moved = insert_to_output_two_all_null() or 0
    except Exception as e:
        raise HTTPException(500, f"Saving the unallocated stores to output_data_two failed: {type(e).__name__}: {e}")
    return {"detail": "Success! The counts are saved and the drivers are assigned. You can move on.", "moved_to_output_two": moved}


# ---------------------------------------------------------------- tab 2 api (result + excel)
@app.get("/api/output")
def api_output():
    """Tab 2: output_data + output_data_two (merged_output_tables) - the same table that is exported to Excel."""
    try:
        df = merged_output_tables()
    except Exception as e:
        raise HTTPException(500, f"{type(e).__name__}: {e}")
    if df is None or df.empty:
        return {"rows": []}
    return {"rows": _records(df)}


@app.get("/api/export")
def api_export():
    try:
        path = export_excel()
    except Exception as e:
        raise HTTPException(500, f"Excel export failed: {type(e).__name__}: {e}")
    return FileResponse(path, filename=Path(path).name,
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


# ---------------------------------------------------------------- toolbar api
class AvailableBatch(BaseModel):
    driver_ids: List[int] = Field(..., min_length=1)


class ChangePointDriver(BaseModel):
    point: int = Field(..., gt=0)
    driver_id: int = Field(..., gt=0)


@app.get("/api/drivers/status")
def api_drivers_status():
    return {"drivers": get_drivers_name_ids_status()}


@app.get("/api/drivers/names")
def api_drivers_names():
    """get_drivers_name_ids() -> driver_id + driver_name (little tables in tabs 3, 4, 5 and the toolbar)."""
    return {"drivers": get_drivers_name_ids()}


@app.post("/api/drivers/set_available")
def api_set_available(body: AvailableBatch):
    done, failed = [], []
    for d_id in dict.fromkeys(body.driver_ids):
        (done if update_driver_available_not(d_id, "available") else failed).append(d_id)
    if not done:
        raise HTTPException(404, f"No driver was updated. Unknown driver ids: {failed}")
    detail = f"Drivers set to 'available': {done}."
    if failed:
        detail += f" Not found: {failed}."
    return {"detail": detail, "updated": done, "failed": failed}


@app.get("/api/points/today")
def api_points_today():
    today = get_current_day()
    return {"day": today, "points": [r for r in (get_all_dist_point() or []) if r["day"] == today]}


@app.post("/api/points/change_driver")
def api_change_point_driver(body: ChangePointDriver):
    today = get_current_day()
    try:
        res = dal_update_day_point(body.driver_id, today, body.point)
    except sqlite3.Error as e:
        raise HTTPException(400, f"Database error: {e}")
    if not res:
        raise HTTPException(404, f"Point {body.point} not found for {today}.")
    return {"detail": f"Point {body.point} ({today}) now belongs to {res['driver_name']} (id {res['driver_id']}).",
            "point": res}


@app.post("/api/maintenance/reset_counts")
def api_reset_counts():
    """Maintenance option 1: reset_cartoons_count() - every driver's cartoons_count back to 0."""
    try:
        n = reset_cartoons_count()
    except sqlite3.Error as e:
        raise HTTPException(400, f"Database error: {e}")
    if not n:
        raise HTTPException(404, "No drivers found, nothing was reset.")
    return {"detail": f"Cartoons count was reset to 0 for {n} driver(s)."}


@app.post("/api/maintenance/refresh_both")
def api_refresh_both():
    """Maintenance option 2: refresh_output_table_data() (output_data) AND
    refresh_output_table_data_two() (output_data_two) in one action."""
    parts = []
    try:
        try:
            r_out.refresh_output_table_data()
            parts.append("output_data was refreshed")
        except HTTPException as e:
            if e.status_code != 404:
                raise
            r_out.initialize_output_table()          # table was empty: rebuild today's rows
            parts.append("output_data was empty, so it was rebuilt for today")
        try:
            r_out2.refresh_output_table_data_two()
            parts.append("output_data_two was refreshed")
        except HTTPException as e:
            if e.status_code != 404:
                raise
            parts.append("output_data_two was already empty")
    except sqlite3.Error as e:
        raise HTTPException(400, f"Database error: {e}")
    return {"detail": "; ".join(parts) + "."}


# ---------------------------------------------------------------- tab 6 api (change today's delivery line)
# The 3 steps run in this order and always on TODAY (get_current_day()):
#   1) patch_existing_distribution_line  (b_router_delivery)  - today's stores / areas
#   2) clear_day_point(today)            (d_dal_points)       - remove today's old points
#   3) insert_day_points_arr(points)     (d_dal_points)       - save the new points (it always uses today)
# Step 3 refuses to run while today still has points, so step 2 cannot be skipped (no duplicate points:
# point_distributions has no UNIQUE(day, point), the database itself would accept duplicates).
class LinePatch(BaseModel):
    stores_numbers: Optional[List[int]] = None        # None = keep what is saved now
    distribution_areas: Optional[List[str]] = None


class PointDriver(BaseModel):
    point: int = Field(..., gt=0)                     # the store number
    driver_id: Optional[int] = Field(None, gt=0)      # None = no driver (database default: driver 5 'nobody')


class PointsBatch(BaseModel):
    points: List[PointDriver] = Field(..., min_length=1)


def _today_points(day: str) -> list:
    return [r for r in (get_all_dist_point() or []) if r["day"] == day]


def _line_or_404(day: str) -> dict:
    line = get_distribution_line(day)
    if line is None:
        raise HTTPException(404, f"There is no delivery line for {day} in the database.")
    return line


@app.get("/api/line/today")
def api_line_today():
    """Today's line (stores + areas), each store with its name and its current driver point."""
    today = get_current_day()
    line = _line_or_404(today)
    points = _today_points(today)
    by_point = {int(p["point"]): p for p in points}
    stores = []
    for n in line["stores_numbers"]:
        name, p = get_store_name(int(n)), by_point.get(int(n))
        stores.append({"store_number": n, "store_name": str(name).replace("_", " ") if name else "",
                       "driver_id": p["driver_id"] if p else None, "driver_name": p["driver_name"] if p else None})
    return {"day": today, "stores_numbers": line["stores_numbers"],
            "distribution_areas": line["distribution_areas"], "stores": stores, "points": points}


@app.post("/api/line/patch")
def api_line_patch(body: LinePatch):
    """Step 1: patch_existing_distribution_line with day = today (the user cannot pick another day here)."""
    today = get_current_day()
    stores = list(dict.fromkeys(body.stores_numbers)) if body.stores_numbers else None     # drop repeats
    areas = [a.strip() for a in body.distribution_areas if a.strip()] if body.distribution_areas else None
    if not stores and not areas:
        raise HTTPException(400, "Fill the store numbers, the areas, or both. Nothing was changed.")
    unknown = [n for n in (stores or []) if get_store(n) is None]
    if unknown:
        raise HTTPException(404, f"These store numbers do not exist yet: {unknown}. "
                                 "Add them first with the tool 'Sign a new store'.")
    res = r_deliv.patch_existing_distribution_line(
        r_deliv.PatchDistributionLine(day=today, stores_numbers=stores, distribution_areas=areas))
    line = res["distribution line updated"]
    return {"detail": f"Step 1 done: {today}'s line now has {len(line['stores_numbers'])} store(s).",
            "day": today, "line": line}


@app.post("/api/line/clear_points")
def api_line_clear_points():
    """Step 2: clear_day_point(today). A day that already has no points is not an error (nothing to remove)."""
    today = get_current_day()
    had = len(_today_points(today))
    try:
        done = clear_day_point(today)
    except sqlite3.Error as e:
        raise HTTPException(400, f"Database error: {e}")
    if not done and had:
        raise HTTPException(500, f"The points of {today} could not be removed.")
    detail = (f"Step 2 done: {had} old point(s) of {today} were removed." if done
              else f"Step 2 done: {today} had no points, so there was nothing to remove.")
    return {"detail": detail, "removed": had}


@app.post("/api/line/insert_points")
def api_line_insert_points(body: PointsBatch):
    """Step 3: insert_day_points_arr(points) - it always writes to today.
    Everything is checked BEFORE writing, because insert_day_points_arr stops in the middle on the first bad row
    (the rows before it stay saved) and insert_new_day_point crashes on an unknown driver id."""
    today = get_current_day()
    if _today_points(today):
        raise HTTPException(409, f"{today} still has old points. Do step 2 (remove today's points) first.")
    numbers = [p.point for p in body.points]
    repeated = sorted({n for n in numbers if numbers.count(n) > 1})
    if repeated:
        raise HTTPException(400, f"Each store can have only one driver. These stores appear more than once: {repeated}.")
    known = {int(d["driver_id"]) for d in (get_drivers_name_ids() or [])}
    bad = sorted({p.driver_id for p in body.points if p.driver_id is not None and p.driver_id not in known})
    if bad:
        raise HTTPException(404, f"These driver ids do not exist: {bad}. Check the drivers table below.")

    line_stores = {int(n) for n in _line_or_404(today)["stores_numbers"]}
    # "No driver" rows are NOT saved as points: the table default is driver 5 'nobody', which does not exist in
    # the drivers table -> the foreign key rejects it. For the allocation "no point" == "no driver" (same result).
    with_driver = [{"driver_id": p.driver_id, "point": p.point} for p in body.points if p.driver_id is not None]
    numbers = [d["point"] for d in with_driver]
    try:
        ok = insert_day_points_arr(with_driver)
    except Exception as e:
        ok, why = False, f"{type(e).__name__}: {e}"
    else:
        why = "a point could not be saved"
    if not ok:
        clear_day_point(today)              # undo the rows that were saved before the failure -> back to step 3
        raise HTTPException(500, f"The points were not saved ({why}). Nothing was kept - fix it and try step 3 again.")

    warnings = []
    not_in_line = sorted(set(numbers) - line_stores)
    no_point = sorted(line_stores - set(numbers))
    if not_in_line:
        warnings.append(f"These points are not in today's line: {not_in_line}.")
    if no_point:
        warnings.append(f"These stores of today's line have no driver today: {no_point}.")
    return {"detail": f"Step 3 done: {len(numbers)} store(s) got a driver for {today}.",
            "warnings": warnings, "points": _today_points(today)}


# ---------------------------------------------------------------- tab 3 / 4 / 5 api (router functions)
@app.get("/api/merged")
def api_merged(only_empty: bool = False):
    """merged_output_tables() -> output_data + output_data_two.
    only_empty=true keeps only the rows that have an empty / None cell (the optional 'note' column is ignored,
    because most notes are empty by design)."""
    try:
        df = merged_output_tables()
    except Exception as e:
        raise HTTPException(500, f"{type(e).__name__}: {e}")
    if df is None or df.empty:
        return {"rows": []}
    if only_empty:
        check = df.drop(columns=[c for c in ("note",) if c in df.columns])
        is_empty = check.apply(lambda col: col.isna() | (col.astype(str).str.strip() == ""))
        df = df[is_empty.any(axis=1)]
    return {"rows": _records(df)}


def _no(x: dict, key: str = "output_number") -> int:
    if key not in x:
        raise HTTPException(400, f"'{key}' is required.")
    return int(x.pop(key))


DAYS = ["sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday"]


def P(name, typ="str", required=True, hint="", options=None):
    """One parameter of a function. typ: int | float | str | int_list | str_list | select."""
    d = {"name": name, "type": typ, "required": required, "hint": hint}
    if options:
        d["options"] = options
    return d


# ----- special callers -----
def _patch_two(x: dict):
    """Change the driver and/or the note of a store row (output_count is always None).
    Tries patch_output_two_data (output_data_two) first; if that fails, patch_output_data (output_data);
    if both fail, the error carries the reason from each. A field left empty is sent as None (kept)."""
    number = _no(x)
    driver_id = x.get("driver_id")
    note = str(x.get("note") or "").strip() or None
    if driver_id is None and note is None:
        raise HTTPException(400, "Fill 'driver_id', 'note' or both - nothing to change.")

    def _why(e: Exception) -> str:
        d = e.detail if isinstance(e, HTTPException) else f"{type(e).__name__}: {e}"
        return str(d)

    # 1) try output_data_two first
    try:
        res = r_out2.patch_output_two_data(number, r_out2.PatchOutputDataTwo(output_count=None,
                                                                          driver_id=driver_id,
                                                                          note=note))
        return {**res, "updated_in": "output_data_two"}
    except Exception as e1:
        first = _why(e1)

    # 2) it failed -> try output_data
    try:
        res = r_out.patch_output_data(number, r_out.PatchOutputData(output_count=None,
                                                                    driver_id=driver_id,
                                                                    note=note))
        return {**res, "updated_in": "output_data"}
    except Exception as e2:
        second = _why(e2)

    raise HTTPException(400, f"Store {number} was not updated. "
                             f"1) patch_output_two_data (output_data_two) failed: {first} "
                             f"2) patch_output_data (output_data) failed: {second}")


def _patch_line(x: dict):
    """Fields left empty are sent as None, so they are NOT overwritten with an empty list."""
    return r_deliv.patch_existing_distribution_line(r_deliv.PatchDistributionLine(
        day=x["day"], stores_numbers=x.get("stores_numbers"), distribution_areas=x.get("distribution_areas")))


def _update_day(x: dict):
    """update_delivery_day(day, store_number) from b_dal_delivery (a DAL function: checks added here)."""
    day, number = str(x["day"]).strip().lower(), int(x["store_number"])
    line = get_distribution_line(day)
    if line is None:
        raise HTTPException(404, f"Day '{day}' not found.")
    if get_store(number) is None:
        raise HTTPException(404, f"Store {number} does not exist. Create it first with insert_store.")
    if number in line["stores_numbers"]:
        raise HTTPException(409, f"Store {number} is already in {day}.")
    if not update_delivery_day(day, number):
        raise HTTPException(409, f"Store {number} could not be added to {day}.")
    return {"status": "Success", "day": day,
            "stores_numbers": ", ".join(str(n) for n in get_distribution_line(day)["stores_numbers"])}


def _update_point(x: dict):
    """update_day_point of d_router_points. The router function there has the same name as the DAL function
    it calls, so it calls itself - this caller validates with the router's model and calls the DAL directly."""
    p = r_pts.UpdatePoint(**x)
    try:
        res = dal_update_day_point(p.d_id, p.day, p.point)
    except sqlite3.IntegrityError:
        raise HTTPException(404, f"Driver id {p.d_id} not found.")
    if not res:
        raise HTTPException(404, f"Point {p.point} not found for {p.day}.")
    return {"status": "Success, Driver_id & Driver_name", "Updated distribution point": res}


# ----- the functions (parameters list + caller), shared between tabs -----
F_INSERT_STORE = ([P("store_number", "int", True, "e.g. 100"), P("store_name", "str", True, "e.g. name"),
                   P("store_area", "str", True, "e.g. area")],
                  lambda x: r_store.insert_store(r_store.Store(**x)))
F_UPDATE_DAY = ([P("day", "select", True, "", DAYS), P("store_number", "int", True, "store to add to that day")],
                _update_day)
F_INSERT_POINT = ([P("d_id", "int", False, "driver id (leave empty = no driver)"), P("day", "select", True, "", DAYS),
                   P("point", "int", True, "the store number")],
                  lambda x: r_pts.insert_point(r_pts.Point(**x)))
F_INSERT_DRIVER = ([P("name", "str", True, "driver name"), P("phone", "str", True, "9-10 digits")],
                   lambda x: r_drv.insert_new_driver(r_drv.NewDriver(**x)))
F_UPDATE_POINT = ([P("d_id", "int", True, "new driver id"), P("day", "select", True, "", DAYS),
                   P("point", "int", True, "the store number")],
                  _update_point)

R_STORE, R_DELIV, R_DRV, R_PTS = "a_router_store", "b_router_delivery", "c_router_drivers", "d_router_points"
R_OUT, R_OUT2, R_DAL_DELIV = "e_router_output_table", "eb_router_output_table_two", "b_dal_delivery"

REG = {  # TAB 3: router file -> function -> (parameters, caller)
    R_STORE: {
        "insert_store": F_INSERT_STORE,
        "patch_store": ([P("store_number", "int", True, "store to change"), P("store_name", "str", False, "new name"),
                         P("store_area", "str", False, "new area")],
                        lambda x: r_store.patch_store(_no(x, "store_number"), r_store.StoreUpdate(**x))),
        "delete_existing_store": ([P("store_number", "int", True, "store to delete")],
                                  lambda x: r_store.delete_existing_store(int(x["store_number"]))),
    },
    R_DELIV: {
        "patch_existing_distribution_line": (
            [P("day", "select", True, "", DAYS), P("stores_numbers", "int_list", False, "e.g. 1, 3, 5"),
             P("distribution_areas", "str_list", False, "e.g. area1, area2")], _patch_line),
    },
    R_DRV: {
        "insert_new_driver": F_INSERT_DRIVER,
        "patch_existing_driver": (
            [P("driver_id", "int", True, "driver to change"), P("name", "str", False, "new name"),
             P("phone", "str", False, "new phone"),
             P("status", "select", False, "", ["available", "un_available"]),
             P("cartoons_count", "int", False, "added to the current count"),
             P("max_cartoons", "int", False, "new maximum")],
            lambda x: r_drv.patch_existing_driver(_no(x, "driver_id"), r_drv.PatchDriver(**x))),
        "delete_existing_driver": ([P("driver_id", "int", True, "driver to delete")],
                                   lambda x: r_drv.delete_existing_driver(int(x["driver_id"]))),
    },
    R_PTS: {
        "insert_point": F_INSERT_POINT,
        "update_day_point": F_UPDATE_POINT,
        "delete_point": ([P("day", "select", True, "", DAYS), P("point", "int", True, "the store number")],
                         lambda x: r_pts.delete_point(str(x["day"]), int(x["point"]))),
    },
    R_OUT: {
        "get_output_data": ([], lambda x: r_out.get_output_data()),
        "insert_new_output_row": ([P("output_number", "float", True, "store number"),
                                   P("output_count", "int", True, "count"), P("driver_id", "int", False, "driver id"),
                                   P("note", "str", False, "free text")],
                                  lambda x: r_out.insert_new_output_row(r_out.OutputData(**x))),
        "patch_output_data": ([P("output_number", "int", True, "store number"),
                               P("output_count", "int", False, "count"), P("driver_id", "int", False, "driver id"),
                               P("note", "str", False, "free text")],
                              lambda x: r_out.patch_output_data(_no(x), r_out.PatchOutputData(**x))),
        "delete_output_data_by_number": ([P("output_number", "int", True, "store number")],
                                         lambda x: r_out.delete_output_data_by_number(_no(x))),
        "refresh_output_table_data": ([], lambda x: r_out.refresh_output_table_data()),
    },
    R_OUT2: {
        # "patch_output_two_data" has its own button in Tab 3 (hidden from the function list)
        # output_count is not asked from the user: it is always sent as null (None)
        "patch_output_two_data": ([P("output_number", "int", True, "store number of the row"),
                                   P("driver_id", "int", False, "new driver id (empty = keep current driver)"),
                                   P("note", "str", False, "new note (empty = keep current note)")],
                                  _patch_two),
        "refresh_output_table_data_two": ([], lambda x: r_out2.refresh_output_table_data_two()),
    },
}

REG4 = {  # TAB 4: sign a new store
    R_STORE: {"insert_store": F_INSERT_STORE},
    R_DAL_DELIV: {"update_delivery_day": F_UPDATE_DAY},
    R_PTS: {"insert_point": F_INSERT_POINT},
}

REG5 = {  # TAB 5: insert new driver
    R_DRV: {"insert_new_driver": F_INSERT_DRIVER},
    R_PTS: {"update_day_point": F_UPDATE_POINT},
}

GROUPS = {"tab3": REG, "tab4": REG4, "tab5": REG5}


def _run(fn, body):
    try:
        return {"ok": True, "result": fn(dict(body))}
    except HTTPException as e:
        return JSONResponse({"ok": False, "detail": e.detail}, status_code=e.status_code)
    except Exception as e:  # validation, bad JSON keys, sqlite, ...
        return JSONResponse({"ok": False, "detail": f"{type(e).__name__}: {e}"}, status_code=400)


def _specs(group: dict):
    return {k: {f: spec[0] for f, spec in v.items()} for k, v in group.items()}


@app.get("/api/manage/registry")
def manage_registry():
    return _specs(REG)


@app.get("/api/manage/registry/{tab}")
def manage_registry_tab(tab: str):
    group = GROUPS.get(tab)
    if group is None:
        raise HTTPException(404, "Unknown tab.")
    return _specs(group)


@app.post("/api/manage/{router}/{func}")
def manage_call(router: str, func: str, body: dict = Body(default={})):
    if router.endswith(".py"):
        router = router[:-3]
    spec = next((g[router][func] for g in GROUPS.values() if func in g.get(router, {})), None)
    if spec is None:
        raise HTTPException(404, "Unknown router/function.")
    return _run(spec[1], body)


def _kill_old_ngrok():
    """Close ngrok agents that are still running (e.g. from a previous run that was stopped hard)."""
    import subprocess
    try:
        if os.name == "nt":
            r = subprocess.run(["taskkill", "/F", "/IM", "ngrok.exe"], capture_output=True)
        else:
            r = subprocess.run(["pkill", "-f", "ngrok"], capture_output=True)
        return r.returncode == 0                          # True = at least one old ngrok process was closed
    except Exception:
        return False


def start_ngrok(port: int) -> Optional[str]:
    """Open an https ngrok tunnel to the local server. Returns the public https url (None = no tunnel).
    The token is read from the .env file (already loaded above). The server keeps running if ngrok fails."""
    import time
    if os.environ.get("NGROK", "1").strip().lower() in ("0", "false", "no", "off"):
        print("ngrok: disabled (NGROK=0) - local only.")
        return None
    token = next((os.environ[k].strip() for k in ("NGROK_AUTHTOKEN", "NGROK_AUTH_TOKEN", "NGROK_TOKEN")
                  if os.environ.get(k, "").strip()), "")
    if not token:
        print("ngrok: no token in .env (NGROK_AUTHTOKEN) - trying the token saved in ngrok.yml.")
    try:
        from pyngrok import ngrok
        from pyngrok.conf import PyngrokConfig
    except ImportError:
        print("ngrok: the pyngrok package is missing. Run: pip install pyngrok - local only.")
        return None

    cfg = PyngrokConfig(auth_token=token or None)         # token for this run only (not saved to ngrok.yml)
    domain = os.environ.get("NGROK_DOMAIN", "").strip().replace("https://", "").replace("http://", "").strip("/")
    kill_old = os.environ.get("NGROK_KILL_OLD", "1").strip().lower() not in ("0", "false", "no", "off")
    # only the port is given: ngrok forwards to localhost:<port>. The server listens on "localhost" (IPv4 and
    # IPv6), so it does not matter whether Windows resolves localhost to 127.0.0.1 or to [::1].
    addr = port
    if kill_old:                                          # clean start: close ngrok agents from earlier runs
        try:
            ngrok.kill()
        except Exception:
            pass
        if _kill_old_ngrok():
            print("ngrok: closed an old ngrok process that was still running on this computer.")
        else:
            print("ngrok: no old ngrok process is running on this computer.")
        time.sleep(1)
    # agent versions name the reserved-domain option differently -> try each one in turn ("url" = new agents)
    attempts = [{"url": f"https://{domain}"}, {"domain": domain}, {"hostname": domain}] if domain else []
    attempts.append({})                                   # last resort: random link

    tunnel, last_error, killed, i = None, None, False, 0
    while i < len(attempts):
        opts = attempts[i]
        try:
            tunnel = ngrok.connect(addr, "http", pyngrok_config=cfg, **opts)
            if domain and not opts:
                print(f"ngrok: reserved domain '{domain}' could not be used - using a random link.")
            break
        except Exception as e:
            last_error = f"{type(e).__name__}: {str(e).strip()[:300]}"
            if ("already online" in str(e) or "ERR_NGROK_334" in str(e)) and kill_old and not killed:
                # the domain is held by an old ngrok agent (previous run / manual "ngrok http 8000")
                killed = True
                print("ngrok: the domain is already online in another ngrok agent - closing old ngrok "
                      "processes and trying again (NGROK_KILL_OLD=0 disables this).")
                try:
                    ngrok.kill()
                except Exception:
                    pass
                _kill_old_ngrok()
                time.sleep(2)
                continue                                  # same option once more
            i += 1
    if tunnel is None:
        print(f"ngrok: could not open the tunnel ({last_error}) - local only.")
        if last_error and ("already online" in last_error or "ERR_NGROK_334" in last_error):
            print("ngrok: your ngrok domain is held by an agent that is NOT a process on this computer.\n"
                  "       Stop it from the ngrok dashboard (Agents / Endpoints page: stop the session or\n"
                  "       delete the endpoint), or on the other computer / server / Windows service that runs it\n"
                  "       (Windows service: open a terminal as administrator and run: ngrok service stop).")
        return None
    return tunnel.public_url.replace("http://", "https://", 1)


if __name__ == "__main__":
    import uvicorn

    if not APP_PASSWORD:
        print("WARNING: APP_PASSWORD is not set - the site (including database editing) has NO login. "
              "Set APP_USER / APP_PASSWORD before exposing it publicly.")

    port = int(os.environ.get("PORT", "8000"))
    public_url = start_ngrok(port)
    print("=" * 60)
    print(f"Local  : http://127.0.0.1:{port}")
    if public_url:
        print(f"Public : {public_url}   (login: user '{APP_USER}')")
    print("=" * 60)

    try:
        uvicorn.run(
            "main_page:app",
            host=os.environ.get("HOST", "localhost"),   # localhost = IPv4 + IPv6, ngrok connects to either
            port=port,
            reload=os.environ.get("RELOAD", "0") == "1",
            proxy_headers=True,          # ngrok sends X-Forwarded-Proto: https
            forwarded_allow_ips="*"
        )
    finally:
        if public_url:
            try:
                from pyngrok import ngrok
                ngrok.kill()             # close the tunnel when the server stops
            except Exception:
                pass
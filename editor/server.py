#!/usr/bin/env python3
"""The map editor's local server: serves the page and draws recipes with the engine.

    python3 editor/server.py [--port 8765]
    python3 editor/server.py --hosted          (started by an application shell, see shell/)

Standard library only. It listens on 127.0.0.1 and nowhere else: it starts a local program on
request and reads files under the workspace, so it must not be reachable from the network.

Nor may another program on the same Mac drive it, or a page from elsewhere: each run makes a token
(editor/host.py) that only its own page is given, in the address it is opened at, and every /api/
request must carry it in the X-Chalkmap-Token header. A request that changes anything (POST) must also
say which page sent it (Origin), and be this server's own page.
"""
from __future__ import annotations

import argparse
import base64
import binascii
import contextlib
import hashlib
import hmac
import json
import logging
import logging.handlers
import re
import sys
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PurePosixPath, PureWindowsPath

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from geomaps import catalog, classify, contours, outlines, packs, prepare, recipe, render, templates, translate, userdata    # noqa: E402
from geomaps import engine                                     # noqa: E402
from geomaps.engine import Cancelled, EngineError              # noqa: E402
from editor import host, terms                                 # noqa: E402
from editor.host import HOST, HOSTED_PORT, READY, TOKEN_HEADER, TOKEN_PARAMETER    # noqa: E402
from editor.jobs import JOBS, background_turn, let_go, take_turn               # noqa: E402

DEFAULT_PORT = 8765
PORTS_TRIED = 20                               # ports after the default tried when it is taken by something else
APP_NAME = "chalkmap"
LOG_BYTES = 1_000_000
VERSION = catalog.VERSION
# Which copy this is: a second launch of the same copy shows the running editor, but a different copy
# (another version, or a developer's checkout) must start its own and not hand the user someone else's.
INSTANCE = hashlib.sha256(str(Path(__file__).resolve()).encode()).hexdigest()[:16]
STATIC = Path(__file__).resolve().parent / "static"
CONTENT_TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
                 ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png"}
THUMBNAILS = "/api/thumbnail/"
EXPORTS = {"png": "image/png", "pdf": "application/pdf"}
MAX_BODY = 40 * 1024 * 1024                    # a recipe is a few kilobytes, but may carry the user's own layers (userdata)
OUTLINES = threading.Lock()                    # one request at a time prepares an area's outlines
ADDING = threading.Lock()                      # one data set added at a time (geomaps.packs)
HOSTED_ONLY = ("/api/packs/add", "/api/packs/remove")     # a browser has no shell to hand over files
# Asked without the token: by a second launch of the editor, to know whether this very copy runs here (already_running).
# It says only which program and copy this is.
OPEN_API = ("/api/version",)
NO_TOKEN = "這個頁面沒有出圖伺服器的通行碼：請從「Chalkmap 地理出圖」app 打開，或用伺服器啟動時印出的網址"
TOKEN_IN_LOG = re.compile(rf"({TOKEN_PARAMETER}=)[^&\s]*")
MAX_SOURCES = 20                               # files and folders handed over at once to add data from
log = logging.getLogger("editor")


def called_off(partial: packs.Outcome | None) -> dict:
    """What the page is told when adding is called off. Sources finished before then stay added, and are named."""
    added = partial.added if partial else []
    if not added:
        return {"error": "已取消，圖資維持原狀", "cancelled": True, "added": []}
    titles = "、".join(entry["title"] for entry in added)
    return {"error": f"已取消。取消前已安裝{titles}，其餘維持原狀", "cancelled": True, "added": added}


def world_codes() -> list:
    return catalog.load_world().codes if catalog.WORLD_FILE.exists() else []


def pack_report() -> dict:
    """The data sets beyond the core (installed by the user), and how each stands, for the page."""
    return {"packs": packs.statuses(catalog.PACKS_FOLDER)}


def source_paths(given, platform: str = sys.platform) -> list:
    """The files and folders the shell handed over to add data from: absolute paths, a few at a time.
    Absolute as this system has it: /Users/… on macOS, C:\\Users\\… or \\\\server\\share\\… on Windows."""
    if not isinstance(given, list) or not 0 < len(given) <= MAX_SOURCES:
        raise ValueError(f"paths must list 1 to {MAX_SOURCES} files or folders")
    absolute = PureWindowsPath if platform.startswith("win") else PurePosixPath
    if not all(isinstance(p, str) and "\0" not in p and len(p) < 4096 and absolute(p).is_absolute() for p in given):
        raise ValueError("paths must be absolute")
    return [Path(p) for p in given]


def check_packs() -> None:
    """At start: clears what an adding cut short left, then reads every added file once, in the background,
    so a data set damaged since it was added shows as such."""
    packs.tidy_if_free(catalog.PACKS_FOLDER)
    threading.Thread(target=packs.verify_all, args=[catalog.PACKS_FOLDER], daemon=True).start()


CANVAS_MM = (20, 3000)


def canvas_of(payload: dict) -> tuple | None:
    """The canvas a request asks to draw on ([width, height] in millimetres), or None for the sheet."""
    size = payload.get("canvas")
    if size is None:
        return None
    if (not isinstance(size, list) or len(size) != 2
            or not all(isinstance(v, (int, float)) and not isinstance(v, bool) and CANVAS_MM[0] <= v <= CANVAS_MM[1] for v in size)):
        raise ValueError("canvas must be [width, height] in millimetres")
    return (round(float(size[0]), 1), round(float(size[1]), 1))


def options(cat: catalog.Catalog, hosted: bool = False) -> dict:
    """What the page needs to build its controls. `hosted` says an application shell shows the page."""
    return {
        "default": recipe.normalize({}, cat),
        "templates": templates.offered(cat, world_codes()),
        "version": VERSION, "installed": catalog.PATHS.installed, "hosted": hosted,
        "previewDpi": {"choices": render.PREVIEW_CHOICES, "default": render.PREVIEW_DPI},
        "exportDpi": {"choices": render.EXPORT_CHOICES, "default": render.EXPORT_DPI},
        "continents": list(catalog.CONTINENTS), "projections": catalog.PROJECTIONS,
        "centres": {key: label for key, (label, _) in catalog.CENTRES.items()},
        "countries": catalog.load_world().countries if catalog.WORLD_FILE.exists() else [],
        "worldAvailable": catalog.WORLD_FILE.exists(),
        "taiwanCounties": [{"name": name, "regions": cat.regions_of(name)} for name in cat.counties],
        "towns": cat.towns, "levels": catalog.LEVELS,
        "overlays": [{"key": o.key, "group": o.group, "label": o.label} for o in catalog.OVERLAYS if o.listed],
        "layerFileBytes": userdata.MOST_BYTES,
        "climate": {key: {"name": name, "title": title} for key, (name, title, _, _) in catalog.CLIMATE.items()},
        "stations": catalog.station_names(),
        "industries": catalog.factories()["industries"],
        "figures": {key: {"name": name, "title": title, "breaks": breaks} for key, (name, title, breaks) in catalog.FIGURES.items()},
        "regions": catalog.REGIONS, "insets": list(catalog.INSETS),
        "fonts": catalog.FONTS, "palettes": catalog.PALETTES, "greyPalette": catalog.GREY_PALETTE,
        "customPalette": catalog.CUSTOM_PALETTE, "rampSteps": catalog.RAMP_STEPS,
        "classLimits": [classify.MIN_CLASSES, classify.MAX_CLASSES], "densityTitle": catalog.DENSITY_TITLE, "pages": catalog.PAGES,
        "intervals": contours.INTERVALS, "mainRivers": catalog.MAIN_RIVERS,
        **pack_report(), "canAddData": hosted,
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "Chalkmap/0"
    timeout = 30                               # seconds a connection may stall before it is dropped

    def log_message(self, fmt: str, *args) -> None:
        # The page's address and the pictures' carry the token: it stays out of the log.
        log.info("%s %s", self.address_string(), TOKEN_IN_LOG.sub(r"\1…", fmt % args))

    def _send(self, status: int, body: bytes, content_type: str, headers: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")       # the page's address carries the token
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data: blob:; style-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, payload: dict) -> None:
        self._send(status, json.dumps(payload, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def _local_request(self) -> bool:
        """Refuses pages from other origins: a web page elsewhere must not be able to drive the engine."""
        origin, host = self.headers.get("Origin"), self.headers.get("Host", "")
        port = self.server.server_address[1]
        allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        return host in allowed_hosts and (origin is None or origin in {f"http://{h}" for h in allowed_hosts})

    def _has_token(self, path: str, query: str) -> bool:
        """Whether the request carries this run's token. A picture (<img>) cannot send a header: a template's
        small picture may carry it in the address instead. Compared in constant time."""
        expected = getattr(self.server, "token", None)
        if not expected:                       # a server made without one answers no /api/ request
            return False
        given = self.headers.get(TOKEN_HEADER)
        if given is None and self.command == "GET" and path.startswith(THUMBNAILS):
            given = urllib.parse.parse_qs(query).get(TOKEN_PARAMETER, [None])[0]
        return isinstance(given, str) and hmac.compare_digest(given.encode(), expected.encode())

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if not 0 < length <= MAX_BODY:
            raise ValueError("request body missing or too large")
        try:
            payload = json.loads(self.rfile.read(length))
        except RecursionError:                 # brackets nested by the thousand: not a recipe, and not a fault of the program's
            raise ValueError("request body nested too deeply") from None
        if not isinstance(payload, dict):
            raise ValueError("request body must be an object")
        return payload

    def do_GET(self) -> None:
        if not self._local_request():
            return self._json(HTTPStatus.FORBIDDEN, {"error": "forbidden"})
        path, _, query = self.path.partition("?")
        if path.startswith("/api/") and path not in OPEN_API and not self._has_token(path, query):
            return self._json(HTTPStatus.FORBIDDEN, {"error": NO_TOKEN})
        if path == "/api/version":
            return self._json(HTTPStatus.OK, {"app": APP_NAME, "version": VERSION, "instance": INSTANCE})
        if path == "/api/progress":
            watch = JOBS.find(urllib.parse.parse_qs(self.path.partition("?")[2]).get("job", [""])[0])
            return self._json(HTTPStatus.OK, {"stage": watch.stage if watch else ""})
        if path == "/api/options":
            return self._json(HTTPStatus.OK, options(catalog.load(), getattr(self.server, "hosted", False)))
        if path == "/api/packs":
            return self._json(HTTPStatus.OK, pack_report())
        if path == "/api/terms":
            version, text = terms.read()
            return self._json(HTTPStatus.OK, {**terms.status(catalog.PATHS.state, version), "text": text})
        if path.startswith(THUMBNAILS):
            return self._thumbnail(path.removeprefix(THUMBNAILS))
        name = "index.html" if path == "/" else path.removeprefix("/static/")
        try:
            file = (STATIC / name).resolve()
        except ValueError:                     # a NUL in the path
            return self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
        if STATIC not in file.parents or file.suffix not in CONTENT_TYPES or not file.is_file():
            return self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
        self._send(HTTPStatus.OK, file.read_bytes(), CONTENT_TYPES[file.suffix])

    def _thumbnail(self, template_id: str) -> None:
        """A template's small picture: the one that came with the application, else drawn the first time and
        kept with the other throwaway files (a development run; the engine is then busy until it is drawn)."""
        watch = engine.Watch()
        token = engine.WATCH.set(watch)
        try:
            with background_turn(watch):       # a map someone waits on goes first, and calls this one off
                file = templates.thumbnail(template_id, catalog.load(), world_codes(), catalog.CACHE / "thumbnails", VERSION,
                                           shipped=catalog.PATHS.thumbnails)
            return self._send(HTTPStatus.OK, file.read_bytes(), CONTENT_TYPES[".png"])
        except engine.Cancelled:               # gave way: the wall asks again when it is shown
            return self._json(HTTPStatus.SERVICE_UNAVAILABLE, {"error": "gave way to a drawing", "gaveWay": True})
        except templates.UnknownTemplate:
            return self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
        except templates.NeedsPacks:               # the card shows what to add instead of a picture
            return self._json(HTTPStatus.NOT_FOUND, {"error": "needs data", "needsPacks": True})
        except Exception:                      # a missing picture is not worth an error on screen: the card shows without one
            log.exception("thumbnail failed: %s", template_id)
            return self._json(HTTPStatus.BAD_GATEWAY, {"error": "thumbnail failed"})
        finally:
            engine.WATCH.reset(token)

    def do_POST(self) -> None:
        # The page's own requests that change something always say where they come from: one that does not is no page's.
        if not self._local_request() or self.headers.get("Origin") is None:
            return self._json(HTTPStatus.FORBIDDEN, {"error": "forbidden"})
        path, _, query = self.path.partition("?")
        if not self._has_token(path, query):
            return self._json(HTTPStatus.FORBIDDEN, {"error": NO_TOKEN})
        if path in HOSTED_ONLY and not getattr(self.server, "hosted", False):
            # Only an application shell hands over files; the page in a browser says so and offers no way to add (canAddData).
            return self._json(HTTPStatus.FORBIDDEN, {"error": "在瀏覽器裡沒辦法安裝或移除圖資，請用「Chalkmap 地理出圖」app"})
        answer = {"/api/cancel": self._cancel, "/api/outlines": self._outlines, "/api/terms": self._agree,
                  "/api/packs/add": self._add_data, "/api/packs/remove": self._remove_data,
                  "/api/render": self._picture, "/api/export": self._picture, "/api/layer-file": self._layer_file}.get(path)
        if answer is None:
            return self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
        return answer()

    def _layer_file(self) -> None:
        """A file of the user's own, sent as {"name", "data" (base64)}, read as layers to add to the map (`userdata.read`)."""
        try:
            body = self._body()
            name = str(body.get("name") or "layer")
            data = base64.b64decode(str(body.get("data") or ""), validate=True)
            if not data or len(data) > userdata.MOST_BYTES:
                return self._json(HTTPStatus.UNPROCESSABLE_ENTITY, {"error": "檔案是空的，或超過 20 MB"})
            suffix = Path(name).suffix.lower()
            with tempfile.TemporaryDirectory(prefix="chalkmap-layer-") as folder:
                file = Path(folder) / f"upload{suffix}"
                file.write_bytes(data)
                layers = userdata.read(file, name)
            return self._json(HTTPStatus.OK, {"layers": layers})
        except userdata.DataError as error:
            return self._json(HTTPStatus.UNPROCESSABLE_ENTITY, {"error": str(error)})
        except (ValueError, binascii.Error, json.JSONDecodeError) as error:
            return self._json(HTTPStatus.BAD_REQUEST, {"error": f"請求格式不對：{error}"})
        except Exception:
            log.exception("reading a layer file failed")
            return self._json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "這個檔案讀不出來"})

    def _picture(self) -> None:
        """/api/render (a preview, as a data URL beside the recipe completed) or /api/export (the file itself)."""
        path = self.path.split("?", 1)[0]
        watch = None
        try:
            payload = self._body()
            watch = JOBS.open(payload.get("job"))      # first of all: the page may call it off at any moment
            kind = "png" if path == "/api/render" else payload.get("format")
            if not isinstance(kind, str) or kind not in EXPORTS:
                raise ValueError("format must be png or pdf")
            preview = path == "/api/render"
            choices = render.PREVIEW_CHOICES if preview else render.EXPORT_CHOICES
            wanted = payload.get("dpi", render.PREVIEW_DPI if preview else render.EXPORT_DPI)
            cat = catalog.load()
            canvas = canvas_of(payload) if preview else None      # a preview of the canvas: the map alone, at that size
            page = recipe.normalize(payload.get("recipe"), cat, world_codes())["page"]
            if canvas:
                page = {**page, "width": canvas[0], "height": canvas[1]}
            dpi = render.check_resolution(wanted, choices, page, vector=kind == "pdf")
            result, data = self._draw(watch, payload.get("recipe"), kind, dpi, canvas)
        except Cancelled:
            return self._json(HTTPStatus.CONFLICT, {"error": "已取消", "cancelled": True})
        except (recipe.RecipeError, render.ResolutionError) as error:
            return self._json(HTTPStatus.UNPROCESSABLE_ENTITY, {"error": str(error)})
        except (EngineError, contours.ElevationError) as error:
            log.error("drawing failed: %s", error)
            return self._json(HTTPStatus.BAD_GATEWAY, {"error": str(error)})
        except (ValueError, json.JSONDecodeError) as error:
            return self._json(HTTPStatus.BAD_REQUEST, {"error": f"請求格式不對：{error}"})
        except Exception:                      # the page must get an answer; details go to the log, not the browser
            log.exception("unexpected failure")
            return self._json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "出圖時發生未預期的錯誤，詳情在伺服器的紀錄裡"})
        finally:
            if watch:
                JOBS.close(watch)
        if path == "/api/export":
            return self._send(HTTPStatus.OK, data, EXPORTS[kind], {"Content-Disposition": f'attachment; filename="map.{kind}"'})
        self._json(HTTPStatus.OK, {"image": "data:image/png;base64," + base64.b64encode(data).decode(),
                                   "recipe": result["recipe"], "meta": result["meta"]})

    def _draw(self, watch: engine.Watch, given, kind: str, dpi: int, canvas: tuple | None = None) -> tuple:
        """(what render says, the file's bytes), drawn when the engine is free. Raises Cancelled when called off."""
        take_turn(watch)
        token = engine.WATCH.set(watch)
        try:
            with tempfile.TemporaryDirectory(prefix="chalkmap-") as folder:
                out = Path(folder) / f"map.{kind}"
                return render.render(given, out, dpi, canvas=canvas), out.read_bytes()
        finally:
            engine.WATCH.reset(token)
            let_go()

    def _agree(self) -> None:
        """The user agrees to the terms: only to the version they were shown, which must be the version there is now."""
        try:
            given = self._body().get("version")
        except ValueError as error:
            return self._json(HTTPStatus.BAD_REQUEST, {"error": f"請求格式不對：{error}"})
        version, text = terms.read()
        if isinstance(given, bool) or given != version:
            return self._json(HTTPStatus.CONFLICT, {"error": "條款已經更新，請重新閱讀"})
        try:
            return self._json(HTTPStatus.OK, terms.accept(catalog.PATHS.state, version, text, VERSION))
        except OSError as error:
            log.exception("could not record the agreement")
            return self._json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": f"無法記下同意紀錄：{error.strerror or error}"})

    def _outlines(self) -> None:
        """Where each county of a map of Taiwan lies on its sheet, for the page's pointer. A world map has none."""
        try:
            cat = catalog.load()
            body = self._body()
            given = recipe.normalize(body.get("recipe"), cat, world_codes())
            if given["base"] != "taiwan":
                return self._json(HTTPStatus.OK, {"counties": []})
            canvas = canvas_of(body)
            area, level = given["area"], given["counties"]["level"]
            regions = [*area["regions"], *area["insets"]]
            with OUTLINES:                     # the thinned-out rings are made once for an area, and kept
                parts = (prepare.town_area if level == "town" else prepare.area)(cat, area["counties"], regions)
                file = prepare.county_outlines(parts, level)
            frame, view = translate.taiwan_view(translate.with_view(given, canvas), cat, canvas)
            rings = json.loads(file.read_text(encoding="utf-8"))["counties"]
            return self._json(HTTPStatus.OK, {"counties": outlines.on_page(rings, view, frame)})
        except recipe.RecipeError as error:
            return self._json(HTTPStatus.UNPROCESSABLE_ENTITY, {"error": str(error)})
        except (ValueError, json.JSONDecodeError) as error:
            return self._json(HTTPStatus.BAD_REQUEST, {"error": f"請求格式不對：{error}"})
        except Exception:
            log.exception("outlines failed")
            return self._json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "找不到縣市的範圍"})

    def _add_data(self) -> None:
        """Adds the data sets in the files and folders the shell handed over (`geomaps.packs.add`). Takes as
        long as it takes (the elevation model, about a quarter of a minute); the page asks how it is getting on
        and may call it off, as with a drawing. Drawings go on meanwhile: they wait only while a finished part
        takes its place (they may be reading its old files), and what was prepared from those is forgotten then."""
        watch = None
        try:
            payload = self._body()
            watch = JOBS.open(payload.get("job"))
            sources = source_paths(payload.get("paths"))
            if not ADDING.acquire(blocking=False):
                return self._json(HTTPStatus.CONFLICT, {"error": "正在安裝或移除圖資，請等它完成"})
            try:
                def step(what: str) -> None:
                    watch.stage = what
                    if watch.cancelled:
                        raise Cancelled()

                @contextlib.contextmanager
                def swapping(part_id: str):
                    take_turn(watch)
                    try:
                        yield
                        prepare.forget([part_id])      # prepared from the files just replaced
                    finally:
                        let_go()
                outcome = packs.add(sources, catalog.PACKS_FOLDER, step, VERSION, payload.get("accept") is True, swapping)
            finally:
                ADDING.release()
            log.info("added data: %s", json.dumps(outcome.as_json(), ensure_ascii=False))
            return self._json(HTTPStatus.OK, {**outcome.as_json(), **pack_report()})
        except Cancelled as error:
            return self._json(HTTPStatus.CONFLICT, {**called_off(getattr(error, "partial", None)), **pack_report()})
        except (ValueError, json.JSONDecodeError) as error:
            return self._json(HTTPStatus.BAD_REQUEST, {"error": f"請求格式不對：{error}"})
        except Exception:
            log.exception("adding data failed")
            return self._json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "安裝時發生未預期的錯誤，詳情在伺服器的紀錄裡", **pack_report()})
        finally:
            if watch:
                JOBS.close(watch)

    def _remove_data(self) -> None:
        """Removes an added data set, and what was prepared from it."""
        try:
            pack = self._body().get("pack")
            if not isinstance(pack, str) or pack not in packs.PACKS:
                raise ValueError("no such data set")
            if not ADDING.acquire(blocking=False):
                return self._json(HTTPStatus.CONFLICT, {"error": "正在安裝或移除圖資，請等它完成"})
            try:
                take_turn(engine.Watch())
                try:
                    prepare.forget(packs.remove(catalog.PACKS_FOLDER, pack))
                finally:
                    let_go()
            finally:
                ADDING.release()
            log.info("removed data: %s", pack)
            return self._json(HTTPStatus.OK, pack_report())
        except packs.Busy as error:
            return self._json(HTTPStatus.CONFLICT, {"error": str(error), **pack_report()})
        except packs.IntakeError as error:          # one the application carries
            return self._json(HTTPStatus.FORBIDDEN, {"error": str(error), **pack_report()})
        except (ValueError, json.JSONDecodeError) as error:
            return self._json(HTTPStatus.BAD_REQUEST, {"error": f"請求格式不對：{error}"})
        except OSError as error:
            log.exception("removing data failed")
            prepare.forget(getattr(error, "removed", []))      # the parts gone before it stopped: what was cut from them is stale
            return self._json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": f"無法移除：{error.strerror or error}", **pack_report()})
        except Exception:
            log.exception("removing data failed")
            return self._json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "移除時發生未預期的錯誤，詳情在伺服器的紀錄裡", **pack_report()})

    def _cancel(self) -> None:
        """Calls a drawing off, by the name the page gave it. One already answered is not an error."""
        try:
            watch = JOBS.find(self._body().get("job"))
        except (ValueError, json.JSONDecodeError) as error:
            return self._json(HTTPStatus.BAD_REQUEST, {"error": f"請求格式不對：{error}"})
        if watch:
            watch.cancel()
        self._json(HTTPStatus.OK, {"cancelled": bool(watch)})


def already_running(port: int) -> bool:
    """Whether this very copy of the editor is what answers on the port (not another copy or another program)."""
    try:
        with urllib.request.urlopen(f"http://{HOST}:{port}/api/version", timeout=2) as response:
            answer = json.loads(response.read())
            return answer.get("app") == APP_NAME and answer.get("instance") == INSTANCE
    except (urllib.error.URLError, OSError, ValueError):
        return False


def bind(first: int) -> tuple:
    """(server, port) on the first free port from `first`; (None, port) when the editor already runs there."""
    for port in range(first, first + PORTS_TRIED):
        try:
            return ThreadingHTTPServer((HOST, port), Handler), port
        except OSError:
            if already_running(port):
                return None, port
    sys.exit(f"no free port from {first} to {first + PORTS_TRIED - 1}")


def open_editor(address: str) -> None:
    webbrowser.open(address)
    log.info("opened in the default browser")


def ready() -> None:
    """What the first request needs: the catalog read, and the added data sets looked over."""
    catalog.load()
    check_packs()


def start_logging() -> None:
    """To the terminal in development; to a file once installed, where there is no terminal to read."""
    handlers = None
    if catalog.PATHS.installed:
        catalog.CACHE.parent.mkdir(parents=True, exist_ok=True)
        handlers = [logging.handlers.RotatingFileHandler(catalog.CACHE.parent / "editor.log", maxBytes=LOG_BYTES,
                                                         backupCount=1, encoding="utf-8")]
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", handlers=handlers)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, help=f"default {DEFAULT_PORT}; when hosted, {HOSTED_PORT} or any free port")
    parser.add_argument("--open", action="store_true", help="open the editor in the default browser")
    parser.add_argument("--hosted", action="store_true",
                        help=f"run for an application shell: print '{READY} PORT' and stop when standard input closes")
    args = parser.parse_args()
    start_logging()
    for needed in (catalog.CLI, catalog.COUNTIES_FILE, catalog.FONT_HOME):
        if not needed.exists():
            log.error("missing: %s", needed)
            sys.exit(f"missing: {needed}")
    if args.hosted:
        return host.serve(args.port, Handler, ready, VERSION)
    server, port = bind(args.port or DEFAULT_PORT)
    if server is None:
        # A second launch: the editor already running has a token this one does not know, so its page cannot be opened from here.
        log.info("already running at http://%s:%d/ : open the address it printed when it started", HOST, port)
        return
    server.token = host.new_token()
    address = f"http://{HOST}:{port}/?{TOKEN_PARAMETER}={server.token}"
    if args.open:
        threading.Timer(0.3, open_editor, [address]).start()
    ready()
    # Printed to the terminal of whoever started it, the only one to be given the page: the token is in it.
    sys.stderr.write(f"editor {VERSION} at {address}\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log.info("stopped")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()

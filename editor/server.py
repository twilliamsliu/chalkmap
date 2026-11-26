#!/usr/bin/env python3
"""The map editor's local server: serves the page and draws recipes with the engine.

    python3 editor/server.py [--port 8765]
    python3 editor/server.py --hosted          (started by an application shell, see shell/)

Standard library only. It listens on 127.0.0.1 and nowhere else: it starts a local program on
request and reads files under the workspace, so it must not be reachable from the network.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import logging
import logging.handlers
import os
import signal
import sys
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from geomaps import catalog, classify, contours, outlines, packs, prepare, recipe, render, templates, translate    # noqa: E402
from geomaps import engine                                     # noqa: E402
from geomaps.engine import Cancelled, EngineError              # noqa: E402
from editor import terms                                       # noqa: E402

HOST, DEFAULT_PORT = "127.0.0.1", 8765
PORTS_TRIED = 20                               # ports after the default tried when it is taken by something else
APP_NAME = "geo-teacher-maps"
LOG_BYTES = 1_000_000
HOSTED_PORT = 8775                             # a hosted server's first choice: see hosted_server
READY = "geomaps-editor ready"                 # followed by the port, on standard output, once a hosted server listens
VERSION = catalog.VERSION
# Which copy this is: a second launch of the same copy shows the running editor, but a different copy
# (another version, or a developer's checkout) must start its own and not hand the user someone else's.
INSTANCE = hashlib.sha256(str(Path(__file__).resolve()).encode()).hexdigest()[:16]
STATIC = Path(__file__).resolve().parent / "static"
CONTENT_TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
                 ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png"}
THUMBNAILS = "/api/thumbnail/"
EXPORTS = {"png": "image/png", "pdf": "application/pdf"}
MAX_BODY = 256 * 1024                          # a recipe is a few kilobytes
ENGINE = threading.Lock()                      # one drawing at a time: the cache files are shared
OUTLINES = threading.Lock()                    # one request at a time prepares an area's outlines
ENGINE_POLL_SECONDS = 0.2                      # how often a drawing waiting its turn checks whether it was called off
STAGE_WAITING, STAGE_STARTING = "等前一張圖畫完", "準備中"
MAX_JOB_NAME = 64
ADDING = threading.Lock()                      # one data set added at a time (geomaps.packs)
MAX_SOURCES = 20                               # files and folders handed over at once to add data from
log = logging.getLogger("editor")


class Jobs:
    """The drawings asked for and not yet answered, by the name the page gave each, so the page can ask how
    one is getting on or call it off."""

    def __init__(self) -> None:
        self._watches, self._lock = {}, threading.Lock()

    def open(self, name) -> engine.Watch:
        watch = engine.Watch()
        if isinstance(name, str) and 0 < len(name) <= MAX_JOB_NAME:
            with self._lock:
                self._watches.setdefault(name, watch)      # a name in use stays with the drawing that has it
        return watch

    def close(self, watch: engine.Watch) -> None:
        with self._lock:
            self._watches = {name: w for name, w in self._watches.items() if w is not watch}

    def find(self, name) -> engine.Watch | None:
        with self._lock:
            return self._watches.get(name) if isinstance(name, str) else None


JOBS = Jobs()


def called_off(partial: packs.Outcome | None) -> dict:
    """What the page is told when adding is called off. Sources finished before then stay added, and are named."""
    added = partial.added if partial else []
    if not added:
        return {"error": "已取消，圖資維持原狀", "cancelled": True, "added": []}
    titles = "、".join(entry["title"] for entry in added)
    return {"error": f"已取消。取消前已加裝{titles}，其餘維持原狀", "cancelled": True, "added": added}


def take_turn(watch: engine.Watch) -> None:
    """Waits for the engine to be free, and holds it. Raises Cancelled if the drawing is called off while it waits."""
    watch.stage = STAGE_WAITING
    while not ENGINE.acquire(timeout=ENGINE_POLL_SECONDS):
        if watch.cancelled:
            raise Cancelled()
    watch.stage = STAGE_STARTING


def world_codes() -> list:
    return catalog.load_world().codes if catalog.WORLD_FILE.exists() else []


def pack_report() -> dict:
    """The data sets the teacher may add, and how each stands, for the page."""
    return {"packs": packs.statuses(catalog.PACKS_FOLDER)}


def source_paths(given) -> list:
    """The files and folders the shell handed over to add data from: absolute paths, a few at a time."""
    if not isinstance(given, list) or not 0 < len(given) <= MAX_SOURCES:
        raise ValueError(f"paths must list 1 to {MAX_SOURCES} files or folders")
    if not all(isinstance(p, str) and p.startswith("/") and "\0" not in p and len(p) < 4096 for p in given):
        raise ValueError("paths must be absolute")
    return [Path(p) for p in given]


def check_packs() -> None:
    """At start: clears what an adding cut short left, then reads every added file once, in the background,
    so a data set damaged since it was added shows as such."""
    packs.tidy_if_free(catalog.PACKS_FOLDER)
    threading.Thread(target=packs.verify_all, args=[catalog.PACKS_FOLDER], daemon=True).start()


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
        "regions": catalog.REGIONS, "insets": list(catalog.INSETS),
        "fonts": catalog.FONTS, "palettes": catalog.PALETTES, "greyPalette": catalog.GREY_PALETTE,
        "customPalette": catalog.CUSTOM_PALETTE, "rampSteps": catalog.RAMP_STEPS,
        "classLimits": [classify.MIN_CLASSES, classify.MAX_CLASSES], "densityTitle": catalog.DENSITY_TITLE, "pages": catalog.PAGES,
        "intervals": contours.INTERVALS, "mainRivers": catalog.MAIN_RIVERS,
        **pack_report(), "canAddData": hosted,
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "GeoMapsEditor/0"
    timeout = 30                               # seconds a connection may stall before it is dropped

    def log_message(self, fmt: str, *args) -> None:
        log.info("%s %s", self.address_string(), fmt % args)

    def _send(self, status: int, body: bytes, content_type: str, headers: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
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
        path = self.path.split("?", 1)[0]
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
        try:
            with ENGINE:
                file = templates.thumbnail(template_id, catalog.load(), world_codes(), catalog.CACHE / "thumbnails", VERSION,
                                           shipped=catalog.PATHS.thumbnails)
            return self._send(HTTPStatus.OK, file.read_bytes(), CONTENT_TYPES[".png"])
        except templates.UnknownTemplate:
            return self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
        except templates.NeedsPacks:               # the card shows what to add instead of a picture
            return self._json(HTTPStatus.NOT_FOUND, {"error": "needs data", "needsPacks": True})
        except Exception:                      # a missing picture is not worth an error on screen: the card shows without one
            log.exception("thumbnail failed: %s", template_id)
            return self._json(HTTPStatus.BAD_GATEWAY, {"error": "thumbnail failed"})

    def do_POST(self) -> None:
        if not self._local_request():
            return self._json(HTTPStatus.FORBIDDEN, {"error": "forbidden"})
        path = self.path.split("?", 1)[0]
        if path == "/api/cancel":
            return self._cancel()
        if path == "/api/outlines":
            return self._outlines()
        if path == "/api/terms":
            return self._agree()
        if path in ("/api/packs/add", "/api/packs/remove") and not getattr(self.server, "hosted", False):
            # Only an application shell hands over files; the page in a browser says so and offers no way to add (canAddData).
            return self._json(HTTPStatus.FORBIDDEN, {"error": "在瀏覽器裡沒辦法加裝或移除圖資，請用「地理出圖」app"})
        if path == "/api/packs/add":
            return self._add_data()
        if path == "/api/packs/remove":
            return self._remove_data()
        if path not in ("/api/render", "/api/export"):
            return self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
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
            page = recipe.normalize(payload.get("recipe"), cat, world_codes())["page"]
            dpi = render.check_resolution(wanted, choices, page, vector=kind == "pdf")
            result, data = self._draw(watch, payload.get("recipe"), kind, dpi)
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
            return self._json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "出圖時發生未預期的錯誤，詳情在伺服器的記錄裡"})
        finally:
            if watch:
                JOBS.close(watch)
        if path == "/api/export":
            return self._send(HTTPStatus.OK, data, EXPORTS[kind], {"Content-Disposition": f'attachment; filename="map.{kind}"'})
        self._json(HTTPStatus.OK, {"image": "data:image/png;base64," + base64.b64encode(data).decode(),
                                   "recipe": result["recipe"], "meta": result["meta"]})

    def _draw(self, watch: engine.Watch, given, kind: str, dpi: int) -> tuple:
        """(what render says, the file's bytes), drawn when the engine is free. Raises Cancelled when called off."""
        take_turn(watch)
        token = engine.WATCH.set(watch)
        try:
            with tempfile.TemporaryDirectory(prefix="geomaps-") as folder:
                out = Path(folder) / f"map.{kind}"
                return render.render(given, out, dpi), out.read_bytes()
        finally:
            engine.WATCH.reset(token)
            ENGINE.release()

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
            given = recipe.normalize(self._body().get("recipe"), cat, world_codes())
            if given["base"] != "taiwan":
                return self._json(HTTPStatus.OK, {"counties": []})
            area = given["area"]
            with OUTLINES:                     # the thinned-out rings are made once for an area, and kept
                file = prepare.county_outlines(prepare.area(cat, area["counties"], [*area["regions"], *area["insets"]]))
            frame, view = translate.taiwan_view(given, cat)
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
        and may call it off, as with a drawing. Drawings wait meanwhile: they read the files being replaced."""
        watch = None
        try:
            payload = self._body()
            watch = JOBS.open(payload.get("job"))
            sources = source_paths(payload.get("paths"))
            if not ADDING.acquire(blocking=False):
                return self._json(HTTPStatus.CONFLICT, {"error": "正在加裝或移除圖資，請等它完成"})
            try:
                take_turn(watch)
                try:
                    def step(what: str) -> None:
                        watch.stage = what
                        if watch.cancelled:
                            raise Cancelled()
                    try:
                        outcome = packs.add(sources, catalog.PACKS_FOLDER, step, VERSION, payload.get("accept") is True)
                    except BaseException as error:      # called off or failed: the parts finished before stay added, what they replaced is stale
                        if getattr(error, "partial", None):
                            prepare.forget(error.partial.changed)
                        raise
                    prepare.forget(outcome.changed)
                finally:
                    ENGINE.release()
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
            return self._json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "加裝時發生未預期的錯誤，詳情在伺服器的記錄裡", **pack_report()})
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
                return self._json(HTTPStatus.CONFLICT, {"error": "正在加裝或移除圖資，請等它完成"})
            try:
                take_turn(engine.Watch())
                try:
                    prepare.forget(packs.remove(catalog.PACKS_FOLDER, pack))
                finally:
                    ENGINE.release()
            finally:
                ADDING.release()
            log.info("removed data: %s", pack)
            return self._json(HTTPStatus.OK, pack_report())
        except packs.Busy as error:
            return self._json(HTTPStatus.CONFLICT, {"error": str(error), **pack_report()})
        except (ValueError, json.JSONDecodeError) as error:
            return self._json(HTTPStatus.BAD_REQUEST, {"error": f"請求格式不對：{error}"})
        except OSError as error:
            log.exception("removing data failed")
            return self._json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": f"無法移除：{error.strerror or error}", **pack_report()})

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


def announce(port: int, stream) -> None:
    """Tells the shell that started this server which port to open."""
    stream.write(f"{READY} {port}\n")
    stream.flush()


def stop_when_host_leaves(server, stream) -> None:
    """Stops a hosted server when the shell's end of the pipe closes: it quit, or it crashed."""
    while stream.read(4096):
        pass
    log.info("the application shell is gone: stopping")
    server.shutdown()


def hosted_server(port: int | None) -> ThreadingHTTPServer:
    """A server on `port`, or with none given on HOSTED_PORT if it is free and else on any free port.

    The same port from one launch to the next matters: the web view keeps what the page remembers
    (the chosen resolutions) per address, port included.
    """
    if port:
        return ThreadingHTTPServer((HOST, port), Handler)
    try:
        return ThreadingHTTPServer((HOST, HOSTED_PORT), Handler)
    except OSError:
        return ThreadingHTTPServer((HOST, 0), Handler)


def serve_hosted(port: int | None) -> None:
    """Runs for an application shell, which owns the window and decides when this ends."""
    server = hosted_server(port)
    server.hosted = True
    catalog.load()
    check_packs()
    log.info("editor %s hosted at http://%s:%d/", VERSION, HOST, server.server_address[1])
    threading.Thread(target=stop_when_host_leaves, args=[server, sys.stdin.buffer], daemon=True).start()
    told = threading.Event()

    def told_to_stop(signum, frame) -> None:
        # SIGTERM, which the shell sends as it quits: ended like a host that left. shutdown waits for
        # serve_forever, which this handler interrupts, so it is asked for from another thread.
        log.info("told to stop")
        told.set()
        threading.Thread(target=server.shutdown, daemon=True).start()
    signal.signal(signal.SIGTERM, told_to_stop)
    announce(server.server_address[1], sys.stdout)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log.info("stopped")
    finally:
        server.server_close()
        # The drawings under way end with this process: their engines must not draw on after it, for nobody.
        engine.stop_all()
    if told.is_set():
        # The thread reading the shell's pipe is still in its read: an ordinary exit would abort waiting for it.
        logging.shutdown()
        os._exit(0)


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
        return serve_hosted(args.port)
    server, port = bind(args.port or DEFAULT_PORT)
    address = f"http://{HOST}:{port}/"
    if args.open:
        threading.Timer(0.3, open_editor, [address]).start()
    if server is None:                         # a second launch: show the editor that is already running
        log.info("already running at %s", address)
        return
    catalog.load()
    check_packs()
    log.info("editor %s at %s", VERSION, address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log.info("stopped")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()

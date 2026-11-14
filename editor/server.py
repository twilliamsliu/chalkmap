#!/usr/bin/env python3
"""The map editor's local server: serves the page and draws recipes with the engine.

    python3 editor/server.py [--port 8765]

Standard library only. It listens on 127.0.0.1 and nowhere else: it starts a local program on
request and reads files under the workspace, so it must not be reachable from the network.
"""
from __future__ import annotations

import argparse
import base64
import json
import logging
import sys
import tempfile
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from geomaps import catalog, contours, recipe, render          # noqa: E402
from geomaps.engine import EngineError                         # noqa: E402

HOST, DEFAULT_PORT = "127.0.0.1", 8765
STATIC = Path(__file__).resolve().parent / "static"
CONTENT_TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
                 ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml"}
EXPORTS = {"png": "image/png", "pdf": "application/pdf"}
MAX_BODY = 256 * 1024                          # a recipe is a few kilobytes
ENGINE = threading.Lock()                      # one drawing at a time: the cache files are shared
log = logging.getLogger("editor")


def world_codes() -> list:
    return catalog.load_world().codes if catalog.WORLD_FILE.exists() else []


def options(cat: catalog.Catalog) -> dict:
    """What the page needs to build its controls."""
    return {
        "default": recipe.normalize({}, cat),
        "previewDpi": {"choices": render.PREVIEW_CHOICES, "default": render.PREVIEW_DPI},
        "exportDpi": {"choices": render.EXPORT_CHOICES, "default": render.EXPORT_DPI},
        "continents": list(catalog.CONTINENTS), "projections": catalog.PROJECTIONS,
        "centres": {key: label for key, (label, _) in catalog.CENTRES.items()},
        "countries": catalog.load_world().countries if catalog.WORLD_FILE.exists() else [],
        "worldAvailable": catalog.WORLD_FILE.exists(),
        "taiwanCounties": [{"name": name, "regions": cat.regions_of(name)} for name in cat.counties],
        "regions": catalog.REGIONS, "insets": list(catalog.INSETS),
        "fonts": catalog.FONTS, "palettes": catalog.PALETTES, "greyPalette": catalog.GREY_PALETTE, "pages": catalog.PAGES,
        "intervals": contours.INTERVALS, "mainRivers": catalog.MAIN_RIVERS,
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
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data: blob:; style-src 'self'; frame-ancestors 'none'")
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
        payload = json.loads(self.rfile.read(length))
        if not isinstance(payload, dict):
            raise ValueError("request body must be an object")
        return payload

    def do_GET(self) -> None:
        if not self._local_request():
            return self._json(HTTPStatus.FORBIDDEN, {"error": "forbidden"})
        path = self.path.split("?", 1)[0]
        if path == "/api/options":
            return self._json(HTTPStatus.OK, options(catalog.load()))
        name = "index.html" if path == "/" else path.removeprefix("/static/")
        try:
            file = (STATIC / name).resolve()
        except ValueError:                     # a NUL in the path
            return self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
        if STATIC not in file.parents or file.suffix not in CONTENT_TYPES or not file.is_file():
            return self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
        self._send(HTTPStatus.OK, file.read_bytes(), CONTENT_TYPES[file.suffix])

    def do_POST(self) -> None:
        if not self._local_request():
            return self._json(HTTPStatus.FORBIDDEN, {"error": "forbidden"})
        path = self.path.split("?", 1)[0]
        if path not in ("/api/render", "/api/export"):
            return self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
        try:
            payload = self._body()
            kind = "png" if path == "/api/render" else payload.get("format")
            if not isinstance(kind, str) or kind not in EXPORTS:
                raise ValueError("format must be png or pdf")
            preview = path == "/api/render"
            choices = render.PREVIEW_CHOICES if preview else render.EXPORT_CHOICES
            wanted = payload.get("dpi", render.PREVIEW_DPI if preview else render.EXPORT_DPI)
            cat = catalog.load()
            page = recipe.normalize(payload.get("recipe"), cat, world_codes())["page"]
            dpi = render.check_resolution(wanted, choices, page, vector=kind == "pdf")
            with tempfile.TemporaryDirectory(prefix="geomaps-") as folder, ENGINE:
                out = Path(folder) / f"map.{kind}"
                result = render.render(payload.get("recipe"), out, dpi)
                data = out.read_bytes()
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
        if path == "/api/export":
            return self._send(HTTPStatus.OK, data, EXPORTS[kind], {"Content-Disposition": f'attachment; filename="map.{kind}"'})
        self._json(HTTPStatus.OK, {"image": "data:image/png;base64," + base64.b64encode(data).decode(),
                                   "recipe": result["recipe"], "meta": result["meta"]})


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    for needed in (catalog.CLI, catalog.COUNTIES_FILE, catalog.FONT_HOME):
        if not needed.exists():
            sys.exit(f"missing: {needed}")
    catalog.load()
    server = ThreadingHTTPServer((HOST, args.port), Handler)
    log.info("editor at http://%s:%d/", HOST, args.port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log.info("stopped")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()

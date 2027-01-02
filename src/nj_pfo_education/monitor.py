"""Refresh, export or serve the Princeton school spending monitor."""

import argparse
import csv
from decimal import Decimal
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import logging
from pathlib import Path
from shutil import copyfile
from urllib.parse import urlsplit

from .changes import DEFAULT_MIN_DOLLARS, DEFAULT_MIN_PERCENT
from .monitor_history import build_history
from .monitor_store import refresh


LOGGER = logging.getLogger(__name__)
ASSETS = {
    "/": ("index.html", "text/html"),
    "/monitor.css": ("monitor.css", "text/css"),
    "/monitor.js": ("monitor.js", "text/javascript"),
}


def coverage_csv(data):
    output = io.StringIO(newline="")
    fields = ["year", "stage", "category", "state", "reason"]
    provenance = ["amount", "account", "source_label", "column", "page", "edition",
                  "url", "original_url", "archived_at", "retrieved_at", "version", "sha256"]
    writer = csv.DictWriter(output, fieldnames=fields + provenance)
    writer.writeheader()
    for row in data["coverage"]:
        observation = row["observation"] or {}
        writer.writerow({**{field: row[field] for field in fields},
                         **{field: observation.get(field) for field in provenance}})
    return output.getvalue()


def build_pages(data, assets, output, visit_endpoint=None):
    """Write the static snapshot for GitHub Pages without publishing the SQLite DB."""
    if not data["reports"] or not data["update"]["last_success"]:
        raise ValueError("Run a successful source refresh before exporting a Pages snapshot.")
    html = (assets / "index.html").read_text(encoding="utf-8")
    body = '<body data-mode="snapshot"'
    if visit_endpoint:
        endpoint = urlsplit(visit_endpoint)
        if endpoint.scheme != "https" or not endpoint.hostname or endpoint.username is not None or endpoint.fragment:
            raise ValueError("The visit endpoint must be an HTTPS URL.")
        body += f' data-visit-endpoint="{escape(visit_endpoint, quote=True)}"'
    html = html.replace("<body>", body + ">", 1)
    published_fields = ("district", "district_id", "stages", "years", "latest", "reports",
                        "categories", "config", "coverage", "comparisons")
    snapshot = {field: data[field] for field in published_fields}
    snapshot["update"] = {"last_success": data["update"]["last_success"]}
    output.mkdir(parents=True, exist_ok=True)
    for filename in ("monitor.css", "monitor.js"):
        copyfile(assets / filename, output / filename)
    (output / "index.html").write_text(html, encoding="utf-8", newline="\n")
    (output / "history.json").write_text(json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")) + "\n",
                                         encoding="utf-8", newline="\n")
    (output / "coverage.csv").write_text(coverage_csv(data), encoding="utf-8", newline="")
    (output / ".nojekyll").touch()


def serve(port, database, snapshot, assets):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            LOGGER.debug(format, *args)

        def trusted_host(self):
            port_number = self.server.server_address[1]
            return self.headers.get("Host") in {f"127.0.0.1:{port_number}", f"localhost:{port_number}"}

        def respond(self, content, mime, status=200, filename=None):
            self.send_response(status)
            self.send_header("Content-Type", f"{mime}; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
            if filename:
                self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.end_headers()
            self.wfile.write(content)

        def do_GET(self):
            if not self.trusted_host():
                self.send_error(403)
                return
            path = urlsplit(self.path).path
            if path in ASSETS:
                filename, mime = ASSETS[path]
                self.respond((assets / filename).read_bytes(), mime)
            elif path in {"/api/history", "/api/coverage.csv"}:
                try:
                    data = snapshot()
                except Exception:
                    LOGGER.exception("History read failed")
                    self.respond(b'{"error":"The local history could not be read."}', "application/json", 500)
                    return
                if path == "/api/history":
                    self.respond(json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json")
                else:
                    self.respond(coverage_csv(data).encode("utf-8"), "text/csv",
                                 filename="princeton-source-coverage.csv")
            else:
                self.send_error(404)

        def do_POST(self):
            if self.path != "/api/refresh":
                self.send_error(404)
                return
            origin = self.headers.get("Origin")
            if (not self.trusted_host() or origin != f'http://{self.headers.get("Host")}'
                    or self.headers.get("X-NJ-PFO-Refresh") != "1"):
                self.send_error(403)
                return
            try:
                counts = refresh(database)
            except Exception:
                self.respond(b'{"error":"Refresh failed. Prior verified records are still available."}',
                             "application/json", 502)
            else:
                self.respond(json.dumps(counts).encode("utf-8"), "application/json")

    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        print(f"Princeton spending monitor at http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--database", type=Path, default=Path("outputs/monitor.sqlite3"))
    cli.add_argument("--evidence", type=Path, default=Path("data/monitor-evidence.json"))
    cli.add_argument("--min-dollars", type=Decimal, default=DEFAULT_MIN_DOLLARS)
    cli.add_argument("--min-percent", type=Decimal, default=DEFAULT_MIN_PERCENT)
    actions = cli.add_subparsers(dest="action", required=True)
    actions.add_parser("refresh", help="Check official indexes and persist changed report versions")
    server = actions.add_parser("serve", help="Start the loopback-only browser demo")
    server.add_argument("--port", type=int, default=8765)
    server.add_argument("--assets", type=Path, default=Path("monitor"))
    export = actions.add_parser("export", help="Export complete JSON history or CSV coverage")
    export.add_argument("--output", type=Path, required=True)
    pages = actions.add_parser("build-pages", help="Build a static site from the verified data snapshot")
    pages.add_argument("--output", type=Path, required=True)
    pages.add_argument("--assets", type=Path, default=Path("monitor"))
    pages.add_argument("--visit-endpoint", help="Optional HTTPS URL for the public site's visit collector")
    options = cli.parse_args()

    if options.action == "refresh":
        try:
            refresh(options.database)
        except Exception:
            return 1
        return 0

    annotations = json.loads(options.evidence.read_text(encoding="utf-8"))

    def snapshot():
        return build_history(options.database, annotations, options.min_dollars, options.min_percent)

    if options.action == "serve":
        snapshot()
        if any(not (options.assets / filename).is_file() for filename, _ in ASSETS.values()):
            cli.error("The monitor assets directory is incomplete.")
        serve(options.port, options.database, snapshot, options.assets)
    elif options.action == "build-pages":
        build_pages(snapshot(), options.assets, options.output, options.visit_endpoint)
    else:
        data = snapshot()
        options.output.parent.mkdir(parents=True, exist_ok=True)
        text = coverage_csv(data) if options.output.suffix.casefold() == ".csv" else json.dumps(data, indent=2, ensure_ascii=False)
        options.output.write_text(text + ("" if text.endswith("\n") else "\n"), encoding="utf-8", newline="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

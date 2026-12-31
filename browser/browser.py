import argparse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
import shutil
from urllib.parse import parse_qs, unquote, urlsplit

from common import storage_util
from .catalog import CatalogCache
from .catalog import collect_catalog as collect_catalog
from .catalog import collect_user_posts as collect_user_posts

_TEMPLATE_PATH = os.path.join(os.path.dirname(__file__), "templates", "browser.html")


def load_user_names(user_ids_file):
    names = {}
    if not user_ids_file or not os.path.exists(user_ids_file):
        return names
    with open(user_ids_file, encoding="utf-8") as file:
        for line in file:
            user_id, separator, comment = line.partition("#")
            user_id = user_id.strip()
            if user_id and user_id.isascii() and user_id.isdecimal() and separator:
                names[user_id] = comment.strip()
    return names


def make_handler(output_dir, user_names):
    dynamic_root = os.path.realpath(os.path.join(output_dir, "dynamic"))
    lists_root = os.path.realpath(os.path.join(output_dir, "lists"))
    cache = CatalogCache(output_dir, user_names)

    class BrowserHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            parsed = urlsplit(self.path)
            if parsed.path == "/":
                with open(_TEMPLATE_PATH, "rb") as file:
                    self._send_bytes(file.read(), "text/html; charset=utf-8")
                return
            if parsed.path == "/api/catalog/status":
                self._send_json(cache.status())
                return
            if parsed.path == "/api/users":
                catalog = cache.get()
                if catalog is None:
                    self.send_error(HTTPStatus.SERVICE_UNAVAILABLE, "Catalog is not ready")
                    return
                users, _ = catalog
                self._send_json(users)
                return
            if parsed.path == "/api/lists":
                catalog = cache.get()
                if catalog is None:
                    self.send_error(HTTPStatus.SERVICE_UNAVAILABLE, "Catalog is not ready")
                    return
                lists = {}
                for post in catalog[1]:
                    if post.get("list_id"):
                        lists[post["list_id"]] = post["list_name"]
                self._send_json([{"id": key, "name": value}
                                 for key, value in sorted(lists.items())])
                return
            if parsed.path == "/api/months":
                self._handle_months(parse_qs(parsed.query))
                return
            if parsed.path == "/api/posts":
                self._handle_posts(parse_qs(parsed.query))
                return
            if parsed.path.startswith("/media/"):
                self._handle_media(parsed.path[len("/media/"):], dynamic_root)
                return
            if parsed.path.startswith("/list-media/"):
                self._handle_media(parsed.path[len("/list-media/"):], lists_root)
                return
            self.send_error(HTTPStatus.NOT_FOUND)

        def do_POST(self):
            if urlsplit(self.path).path == "/api/catalog/refresh":
                cache.request_refresh()
                self._send_json(cache.status())
                return
            self.send_error(HTTPStatus.NOT_FOUND)

        def _filter_posts(self, query, include_month=True):
            mid = query.get("mid", [""])[0].strip()
            search = query.get("q", [""])[0].strip().lower()
            year_month = query.get("ym", [""])[0].strip()
            list_id = query.get("list", [""])[0].strip()

            catalog = cache.get()
            if catalog is None:
                return None
            _, posts = catalog
            if mid:
                posts = [post for post in posts if post["mid"] == mid]
            if list_id:
                posts = [post for post in posts if post.get("list_id") == list_id]
            if search:
                posts = [
                    post for post in posts
                    if search in post["description"].lower()
                    or search in post["dynamic_id"].lower()
                    or search in post["date"].lower()
                    or search in post["author_name"].lower()
                    or search in post.get("list_name", "").lower()
                ]
            if include_month and year_month:
                posts = [post for post in posts if post["date"].startswith(year_month)]
            return posts

        def _handle_months(self, query):
            counts = {}
            posts = self._filter_posts(query, include_month=False)
            if posts is None:
                self.send_error(HTTPStatus.SERVICE_UNAVAILABLE, "Catalog is not ready")
                return
            for post in posts:
                month = post["date"][:7]
                counts[month] = counts.get(month, 0) + 1
            self._send_json([
                {"month": month, "count": counts[month]}
                for month in sorted(counts, reverse=True)
            ])

        def _handle_posts(self, query):
            try:
                offset = max(0, int(query.get("offset", ["0"])[0]))
                limit = min(100, max(1, int(query.get("limit", ["30"])[0])))
            except ValueError:
                self.send_error(HTTPStatus.BAD_REQUEST)
                return
            posts = self._filter_posts(query)
            if posts is None:
                self.send_error(HTTPStatus.SERVICE_UNAVAILABLE, "Catalog is not ready")
                return
            self._send_json({
                "total": len(posts),
                "posts": posts[offset:offset + limit],
            })

        def _handle_media(self, raw_rel_path, root):
            rel_path = unquote(raw_rel_path).lstrip("/")
            candidate = os.path.realpath(os.path.join(root, rel_path))
            if os.path.commonpath([root, candidate]) != root:
                self.send_error(HTTPStatus.FORBIDDEN)
                return
            if not os.path.isfile(candidate):
                self.send_error(HTTPStatus.NOT_FOUND)
                return

            content_type, _ = mimetypes.guess_type(candidate)
            content_type = content_type or "application/octet-stream"
            file_size = os.path.getsize(candidate)
            range_header = self.headers.get("Range")
            if range_header and range_header.startswith("bytes="):
                start_str, _, end_str = range_header[6:].partition("-")
                try:
                    start = int(start_str) if start_str else 0
                    end = int(end_str) if end_str else file_size - 1
                except ValueError:
                    self.send_error(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                    return
                if start < 0 or end >= file_size or start > end:
                    self.send_error(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                    return
                length = end - start + 1
                self.send_response(HTTPStatus.PARTIAL_CONTENT)
                self.send_header("Content-Type", content_type)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Range", f"bytes {start}-{end}/{file_size}")
                self.send_header("Content-Length", str(length))
                self.end_headers()
                with open(candidate, "rb") as file:
                    file.seek(start)
                    remaining = length
                    while remaining > 0:
                        chunk = file.read(min(65536, remaining))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        remaining -= len(chunk)
                return

            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(file_size))
            self.end_headers()
            with open(candidate, "rb") as file:
                shutil.copyfileobj(file, self.wfile)

        def _send_json(self, payload):
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self._send_bytes(body, "application/json; charset=utf-8")

        def _send_bytes(self, body, content_type):
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *args):
            return

    BrowserHandler.catalog_cache = cache
    return BrowserHandler


def main():
    parser = argparse.ArgumentParser(
        description="Browse crawled Bilibili dynamics and lists locally",
        fromfile_prefix_chars="@",
    )
    parser.add_argument(
        "--output-dir",
        type=os.path.expanduser,
        default=storage_util.DEFAULT_OUTPUT_DIR,
        help="Output directory (default: output)",
    )
    parser.add_argument(
        "--user-ids-file",
        default="config/user_ids.txt",
        help="Optional user_ids.txt for display names (default: config/user_ids.txt)",
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Host to bind (default: 127.0.0.1)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Port to listen on (default: 8000)",
    )
    args = parser.parse_args()

    user_names = load_user_names(args.user_ids_file)
    handler = make_handler(args.output_dir, user_names)
    server = ThreadingHTTPServer((args.host, args.port), handler)
    print(f"Serving crawled data from {args.output_dir} at http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        handler.catalog_cache.close()


if __name__ == "__main__":
    main()

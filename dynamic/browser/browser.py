import argparse
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
import shutil
import threading
import time
from urllib.parse import parse_qs, quote, unquote, urlsplit

from .. import storage_util

_LIVE_EXTENSIONS = (".mp4", ".mov", ".video")

_CACHE_TTL_SECONDS = 60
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


def _media_url(dynamic_root, filepath):
    rel_path = os.path.relpath(filepath, dynamic_root)
    return "/media/" + quote(rel_path.replace(os.sep, "/"))


def _find_live_photo(picture_filepath, existing):
    for ext in _LIVE_EXTENSIONS:
        candidate = f"{picture_filepath}.live{ext}"
        if candidate in existing:
            return candidate
    return None


def _list_files(directory):
    files = set()
    for root, _, names in os.walk(directory):
        files.update(os.path.join(root, name) for name in names)
    return files


def collect_user_posts(mid, output_dir, author_name=""):
    dynamic_root = os.path.join(output_dir, "dynamic")
    metadata = storage_util.load_metadata(mid, output_dir)
    existing = _list_files(os.path.join(dynamic_root, str(mid)))
    posts = []
    for dynamic_id, item in metadata.items():
        pub_ts = int(item["upload_timestamp"])
        media = []
        for index, picture_url in enumerate(item.get("pictures", [])):
            pic_path = storage_util.build_picture_filepath(
                mid, picture_url, pub_ts, index, output_dir)
            if pic_path not in existing:
                continue
            live_path = _find_live_photo(pic_path, existing)
            media.append({
                "image_url": _media_url(dynamic_root, pic_path),
                "live_url": _media_url(dynamic_root, live_path) if live_path else None,
                "is_video": False,
            })

        video = item.get("video")
        if video and media:
            video_path = storage_util.build_video_filepath(
                mid, dynamic_id, video["bvid"], pub_ts, output_dir)
            if video_path in existing:
                media[0]["live_url"] = _media_url(dynamic_root, video_path)
                media[0]["is_video"] = True

        desc_path = storage_util.build_description_filepath(
            mid, dynamic_id, pub_ts, output_dir)
        description = ""
        if desc_path in existing:
            with open(desc_path, encoding="utf-8") as file:
                description = file.read().strip()

        if not media and not description:
            continue

        posts.append({
            "mid": str(mid),
            "author_name": author_name,
            "dynamic_id": str(dynamic_id),
            "t_url": item.get("t_url", f"https://t.bilibili.com/{dynamic_id}"),
            "timestamp": pub_ts,
            "date": datetime.fromtimestamp(pub_ts).strftime("%Y-%m-%d %H:%M:%S"),
            "description": description,
            "media": media,
        })

    posts.sort(key=lambda post: (post["timestamp"], post["dynamic_id"]), reverse=True)
    return posts


def collect_catalog(output_dir, user_names=None):
    user_names = user_names or {}
    dynamic_root = os.path.join(output_dir, "dynamic")
    users = []
    all_posts = []
    if not os.path.isdir(dynamic_root):
        return users, all_posts

    for entry in sorted(os.listdir(dynamic_root)):
        if not entry.isascii() or not entry.isdecimal():
            continue
        user_dir = os.path.join(dynamic_root, entry)
        if not os.path.isdir(user_dir):
            continue
        name = user_names.get(entry, "")
        posts = collect_user_posts(entry, output_dir, name)
        if not posts:
            continue
        users.append({"mid": entry, "name": name, "post_count": len(posts)})
        all_posts.extend(posts)

    all_posts.sort(key=lambda post: (post["timestamp"], post["dynamic_id"]), reverse=True)
    return users, all_posts


def make_handler(output_dir, user_names):
    dynamic_root = os.path.realpath(os.path.join(output_dir, "dynamic"))
    cache = {"time": 0.0, "catalog": None}
    cache_lock = threading.Lock()

    def get_catalog():
        with cache_lock:
            if cache["catalog"] is None or time.monotonic() - cache["time"] > _CACHE_TTL_SECONDS:
                cache["catalog"] = collect_catalog(output_dir, user_names)
                cache["time"] = time.monotonic()
            return cache["catalog"]

    class BrowserHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            parsed = urlsplit(self.path)
            if parsed.path == "/":
                with open(_TEMPLATE_PATH, "rb") as file:
                    self._send_bytes(file.read(), "text/html; charset=utf-8")
                return
            if parsed.path == "/api/users":
                users, _ = get_catalog()
                self._send_json(users)
                return
            if parsed.path == "/api/months":
                self._handle_months(parse_qs(parsed.query))
                return
            if parsed.path == "/api/posts":
                self._handle_posts(parse_qs(parsed.query))
                return
            if parsed.path.startswith("/media/"):
                self._handle_media(parsed.path[len("/media/"):])
                return
            self.send_error(HTTPStatus.NOT_FOUND)

        def _filter_posts(self, query, include_month=True):
            mid = query.get("mid", [""])[0].strip()
            search = query.get("q", [""])[0].strip().lower()
            year_month = query.get("ym", [""])[0].strip()

            _, posts = get_catalog()
            if mid:
                posts = [post for post in posts if post["mid"] == mid]
            if search:
                posts = [
                    post for post in posts
                    if search in post["description"].lower()
                    or search in post["dynamic_id"].lower()
                    or search in post["date"].lower()
                    or search in post["author_name"].lower()
                ]
            if include_month and year_month:
                posts = [post for post in posts if post["date"].startswith(year_month)]
            return posts

        def _handle_months(self, query):
            counts = {}
            for post in self._filter_posts(query, include_month=False):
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
            self._send_json({
                "total": len(posts),
                "posts": posts[offset:offset + limit],
            })

        def _handle_media(self, raw_rel_path):
            rel_path = unquote(raw_rel_path).lstrip("/")
            candidate = os.path.realpath(os.path.join(dynamic_root, rel_path))
            if os.path.commonpath([dynamic_root, candidate]) != dynamic_root:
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

    return BrowserHandler


def main():
    parser = argparse.ArgumentParser(
        description="Browse crawled Bilibili dynamics locally",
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


if __name__ == "__main__":
    main()

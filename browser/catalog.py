from datetime import datetime
import json
import os
import re
import sys
import tempfile
import threading
import time
from urllib.parse import quote

from dynamic import storage_util
from lists.crawler import cover_filename
from users.crawler import load_profile

_LIVE_EXTENSIONS = (".mp4", ".mov", ".video")

_CACHE_TTL_SECONDS = 60
_CACHE_POLL_SECONDS = 2
_CACHE_FILENAME = ".browser_catalog.json"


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

    def raise_walk_error(error):
        raise error

    for root, _, names in os.walk(directory, onerror=raise_walk_error):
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


def collect_list_posts(mid, season_id, output_dir, author_name=""):
    root = os.path.join(output_dir, "lists")
    directory = os.path.join(root, mid, season_id)
    with open(os.path.join(directory, "metadata.json"), encoding="utf-8") as file:
        metadata = json.load(file)
    if (not isinstance(metadata, dict) or str(metadata.get("mid")) != mid
            or str(metadata.get("season_id")) != season_id
            or not isinstance(metadata.get("name"), str)
            or not isinstance(metadata.get("archives"), list)):
        raise ValueError(f"Invalid list metadata in {directory}")
    posts = []
    for archive in metadata["archives"]:
        bvid, title, timestamp, cover = (archive["bvid"], archive["title"],
                                         archive["pubdate"], archive["cover"])
        if (not isinstance(bvid, str) or not re.fullmatch(r"BV[0-9A-Za-z]+", bvid)
                or not isinstance(title, str) or type(timestamp) is not int
                or not isinstance(cover, str)):
            raise ValueError(f"Invalid list archive in {directory}")
        video_dir = os.path.join(directory, bvid)
        cover_path = os.path.join(video_dir, cover_filename(cover))
        image_url = _media_url(root, cover_path).replace("/media/", "/list-media/", 1) \
            if os.path.isfile(cover_path) else ""
        media = []
        if os.path.isdir(video_dir):
            part_pattern = re.compile(rf"video_{re.escape(bvid)}_p([1-9][0-9]*)\.mp4")
            parts = []
            for filename in os.listdir(video_dir):
                match = part_pattern.fullmatch(filename)
                if match and os.path.isfile(os.path.join(video_dir, filename)):
                    parts.append((int(match.group(1)), filename))
            for part_number, filename in sorted(parts):
                video_path = os.path.join(video_dir, filename)
                video_url = _media_url(root, video_path).replace("/media/", "/list-media/", 1)
                media_item = {"image_url": image_url, "live_url": video_url, "is_video": True}
                if len(parts) > 1 or part_number > 1:
                    media_item["part"] = part_number
                media.append(media_item)
        if not media and image_url:
            media.append({"image_url": image_url, "live_url": None, "is_video": False})
        posts.append({
            "mid": mid, "author_name": author_name, "dynamic_id": bvid,
            "t_url": f"https://www.bilibili.com/video/{bvid}",
            "timestamp": timestamp,
            "date": datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S"),
            "description": title, "media": media,
            "list_id": f"{mid}:{season_id}", "list_name": metadata["name"],
        })
    return posts


def collect_catalog(output_dir, user_names=None):
    user_names = user_names or {}
    resolved_names = {}

    def author_name(mid):
        if mid not in resolved_names:
            resolved_names[mid] = resolve_author_name(output_dir, mid, user_names)
        return resolved_names[mid]

    dynamic_root = os.path.join(output_dir, "dynamic")
    users = []
    all_posts = []
    for entry in sorted(os.listdir(dynamic_root) if os.path.isdir(dynamic_root) else []):
        if not entry.isascii() or not entry.isdecimal():
            continue
        user_dir = os.path.join(dynamic_root, entry)
        if not os.path.isdir(user_dir):
            continue
        name = author_name(entry)
        posts = collect_user_posts(entry, output_dir, name)
        if not posts:
            continue
        users.append({"mid": entry, "name": name, "post_count": len(posts)})
        all_posts.extend(posts)

    lists_root = os.path.join(output_dir, "lists")
    if os.path.isdir(lists_root):
        for mid in sorted(os.listdir(lists_root)):
            mid_dir = os.path.join(lists_root, mid)
            if not mid.isascii() or not mid.isdecimal() or not os.path.isdir(mid_dir):
                continue
            for season_id in sorted(os.listdir(mid_dir)):
                directory = os.path.join(mid_dir, season_id)
                if (not season_id.isascii() or not season_id.isdecimal()
                        or not os.path.isdir(directory)
                        or not os.path.isfile(os.path.join(directory, "metadata.json"))):
                    continue
                name = author_name(mid)
                posts = collect_list_posts(mid, season_id, output_dir, name)
                all_posts.extend(posts)
                if posts:
                    user = next((user for user in users if user["mid"] == mid), None)
                    if user:
                        user["post_count"] += len(posts)
                    else:
                        users.append({"mid": mid, "name": name,
                                      "post_count": len(posts)})
    users.sort(key=lambda user: user["mid"])
    all_posts.sort(key=lambda post: (post["timestamp"], post["dynamic_id"]), reverse=True)
    return users, all_posts


def resolve_author_name(output_dir, mid, user_names):
    name = user_names.get(mid, "")
    if name:
        return name
    profile = load_profile(output_dir, mid)
    return profile["name"] if profile else ""


class CatalogCache:
    def __init__(self, output_dir, user_names):
        self.output_dir = output_dir
        self.user_names = user_names
        self.cache_path = os.path.join(output_dir, _CACHE_FILENAME)
        self.marker_path = os.path.join(output_dir, storage_util.BROWSER_REFRESH_FILENAME)
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.stopped = threading.Event()
        self.catalog = None
        self.updated_at = None
        self.revision = None
        self.error = None
        self.refreshing = False
        self.last_attempt = time.monotonic()
        self.marker = self._marker_version()
        self._load()
        self.request_refresh()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _marker_version(self):
        try:
            return os.stat(self.marker_path).st_mtime_ns
        except FileNotFoundError:
            return None

    def _load(self):
        try:
            resolved_names = {}

            def author_name(mid):
                if mid not in resolved_names:
                    resolved_names[mid] = resolve_author_name(
                        self.output_dir, mid, self.user_names)
                return resolved_names[mid]

            with open(self.cache_path, encoding="utf-8") as file:
                data = json.load(file)
            if (not isinstance(data, dict) or data.get("version") != 1
                    or not isinstance(data.get("updated_at"), (int, float))
                    or not isinstance(data.get("revision"), str)
                    or not isinstance(data.get("users"), list)
                    or not isinstance(data.get("posts"), list)):
                raise ValueError("invalid catalog cache format")
            for user in data["users"]:
                if (not isinstance(user, dict) or not isinstance(user.get("mid"), str)
                        or not isinstance(user.get("post_count"), int)):
                    raise ValueError("invalid cached user")
                user["name"] = author_name(user["mid"])
            for post in data["posts"]:
                if (not isinstance(post, dict)
                        or not all(isinstance(post.get(key), str) for key in
                                   ("mid", "dynamic_id", "t_url", "date", "description"))
                        or not isinstance(post.get("timestamp"), int)
                        or not isinstance(post.get("media"), list)):
                    raise ValueError("invalid cached post")
                for media in post["media"]:
                    if (not isinstance(media, dict)
                            or not isinstance(media.get("image_url"), str)
                            or not (media.get("live_url") is None
                                    or isinstance(media["live_url"], str))
                            or not isinstance(media.get("is_video"), bool)):
                        raise ValueError("invalid cached media")
                post["author_name"] = author_name(post["mid"])
            self.catalog = (data["users"], data["posts"])
            self.updated_at = data["updated_at"]
            self.revision = data["revision"]
        except FileNotFoundError:
            return
        except (OSError, ValueError, UnicodeError) as exc:
            self.error = f"Could not load catalog cache: {exc}"
            print(self.error, file=sys.stderr)

    def _save(self, catalog, updated_at, revision):
        os.makedirs(self.output_dir, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix=".browser_catalog.", suffix=".tmp",
                                         dir=self.output_dir)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as file:
                json.dump({"version": 1, "updated_at": updated_at, "revision": revision,
                           "users": catalog[0], "posts": catalog[1]},
                          file, ensure_ascii=False)
            os.replace(temporary, self.cache_path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    def request_refresh(self):
        self.wake.set()

    def _run(self):
        while not self.stopped.is_set():
            if self.wake.wait(_CACHE_POLL_SECONDS):
                self.wake.clear()
                if self.stopped.is_set():
                    break
                with self.lock:
                    self.refreshing = True
                try:
                    catalog = collect_catalog(self.output_dir, self.user_names)
                    updated_at = time.time()
                    with self.lock:
                        revision = (self.revision if catalog == self.catalog
                                    else str(time.time_ns()))
                    save_error = None
                    try:
                        self._save(catalog, updated_at, revision)
                    except OSError as exc:
                        save_error = f"Could not save catalog cache: {exc}"
                        print(save_error, file=sys.stderr)
                    with self.lock:
                        self.catalog = catalog
                        self.updated_at = updated_at
                        self.revision = revision
                        self.error = save_error
                except (OSError, ValueError, TypeError, KeyError, AttributeError,
                        OverflowError) as exc:
                    message = f"Could not refresh catalog: {exc}"
                    print(message, file=sys.stderr)
                    with self.lock:
                        self.error = message
                finally:
                    with self.lock:
                        self.refreshing = False
                    self.last_attempt = time.monotonic()
            try:
                marker = self._marker_version()
                if marker != self.marker:
                    self.marker = marker
                    self.request_refresh()
            except OSError as exc:
                message = f"Could not check crawler refresh marker: {exc}"
                print(message, file=sys.stderr)
                with self.lock:
                    self.error = message
            if time.monotonic() - self.last_attempt >= _CACHE_TTL_SECONDS:
                self.request_refresh()

    def get(self):
        with self.lock:
            return self.catalog

    def status(self):
        with self.lock:
            return {"ready": self.catalog is not None, "updated_at": self.updated_at,
                    "revision": self.revision, "refreshing": self.refreshing or self.wake.is_set(),
                    "error": self.error}

    def close(self):
        self.stopped.set()
        self.wake.set()
        self.thread.join()

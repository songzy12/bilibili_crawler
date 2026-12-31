import json
import os
import re
import sys
import tempfile
import time
from urllib.parse import parse_qs, urlsplit, urlunsplit

import requests

from common import constant, crawler_util, storage_util, video

SEASON_API = "https://api.bilibili.com/x/polymer/web-space/seasons_archives_list"
PAGE_SIZE = 30
_BVID = re.compile(r"BV[0-9A-Za-z]+", re.ASCII)
_SESSION = requests.Session()


def parse_list_url(url):
    parts = urlsplit(url)
    match = re.fullmatch(r"/([0-9]+)/lists/([0-9]+)/?", parts.path, re.ASCII)
    query = parse_qs(parts.query, keep_blank_values=True)
    if (parts.scheme != "https" or parts.netloc != "space.bilibili.com"
            or not match or query != {"type": ["season"]} or parts.fragment):
        raise ValueError(f"Invalid season list URL: {url}")
    return int(match.group(1)), int(match.group(2))


def list_dir(output_dir, mid, season_id):
    return os.path.join(output_dir, "lists", str(mid), str(season_id))


def cover_filename(url):
    extension = os.path.splitext(urlsplit(url).path)[1].lower()
    if extension not in (".jpg", ".jpeg", ".png", ".webp"):
        raise ValueError(f"Unsupported cover image extension: {extension!r}")
    return "cover" + extension


def fetch_season_page(mid, season_id, page, cookie):
    response = _SESSION.get(
        SEASON_API,
        params={"mid": mid, "season_id": season_id, "page_num": page,
                "page_size": PAGE_SIZE},
        headers=crawler_util._build_headers(cookie),
        timeout=30,
    )
    response.raise_for_status()
    result = response.json()
    if not isinstance(result, dict) or "code" not in result:
        raise ValueError("Malformed season API response: missing code")
    if result["code"] != 0:
        raise ValueError(f"Season API error {result['code']}: {result.get('message')}")
    if not isinstance(result.get("data"), dict):
        raise ValueError("Malformed season API response: missing data")
    return result["data"]


def fetch_season(mid, season_id, cookie):
    archives = []
    seen = set()
    page_number = 1
    name = None
    while True:
        data = fetch_season_page(mid, season_id, page_number, cookie)
        time.sleep(constant.SLEEP_INTERVAL_AFTER_API_CALL_SECS)
        try:
            meta, page, items = data["meta"], data["page"], data["archives"]
            if (not isinstance(meta, dict) or meta["mid"] != mid
                    or meta["season_id"] != season_id or not isinstance(meta["name"], str)
                    or not isinstance(page, dict) or page["page_num"] != page_number
                    or type(page["total"]) is not int or page["total"] < 0
                    or not isinstance(items, list)):
                raise ValueError("invalid season metadata or pagination")
            name = meta["name"]
            for archive in items:
                bvid = archive["bvid"]
                title = archive["title"]
                timestamp = archive["pubdate"]
                cover = archive["pic"]
                if (not isinstance(bvid, str) or not _BVID.fullmatch(bvid)
                        or bvid in seen or not isinstance(title, str)
                        or type(timestamp) is not int or timestamp < 0
                        or not isinstance(cover, str)):
                    raise ValueError("invalid or duplicate archive")
                parts = urlsplit(cover)
                if (parts.scheme not in ("", "http", "https")
                        or (not parts.scheme and not cover.startswith("//"))
                        or not parts.hostname
                        or parts.username or parts.password or parts.port is not None
                        or not any(parts.hostname == domain
                                   or parts.hostname.endswith("." + domain)
                                   for domain in ("hdslb.com", "biliimg.com"))):
                    raise ValueError("invalid cover URL")
                cover = urlunsplit(("https", parts.netloc, parts.path, parts.query, ""))
                cover_filename(cover)
                seen.add(bvid)
                archives.append({"bvid": bvid, "title": title,
                                 "pubdate": timestamp, "cover": cover})
            if len(archives) >= page["total"]:
                break
            if not items:
                raise ValueError("season ended before the reported total")
        except (KeyError, TypeError) as exc:
            raise ValueError(f"Malformed season API response: {exc}") from exc
        page_number += 1
    return {"mid": mid, "season_id": season_id, "name": name, "archives": archives}


def save_metadata(metadata, output_dir):
    directory = list_dir(output_dir, metadata["mid"], metadata["season_id"])
    os.makedirs(directory, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".metadata.", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(metadata, file, ensure_ascii=False, indent=2)
        os.replace(temporary, os.path.join(directory, "metadata.json"))
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def video_pages(response):
    if not isinstance(response, dict) or "code" not in response:
        raise ValueError("Malformed video view response: missing code")
    if response["code"] != 0:
        raise ValueError(f"Video view API error {response['code']}: {response.get('message')}")
    try:
        pages = response["data"]["pages"]
        if not isinstance(pages, list) or not pages:
            raise ValueError("video has no pages")
        result = []
        for index, page in enumerate(pages, 1):
            if (type(page["cid"]) is not int or page["cid"] <= 0
                    or page["page"] != index):
                raise ValueError("invalid video page")
            result.append(page["cid"])
        return result
    except (KeyError, TypeError) as exc:
        raise ValueError(f"Malformed video view response: {exc}") from exc


def download_season(metadata, cookie, output_dir, video_quality):
    mid, season_id = metadata["mid"], metadata["season_id"]
    directory = list_dir(output_dir, mid, season_id)
    for archive in metadata["archives"]:
        bvid = archive["bvid"]
        video_dir = os.path.join(directory, bvid)
        os.makedirs(video_dir, exist_ok=True)
        cover_path = os.path.join(video_dir, cover_filename(archive["cover"]))
        try:
            if not os.path.exists(cover_path):
                crawler_util.download_file(archive["cover"], cover_path, cookie, "Empty cover")
                time.sleep(constant.SLEEP_INTERVAL_AFTER_PICTURE_DOWNLOAD_SECS)
        except requests.RequestException as exc:
            print(f"Warning: could not download cover for {bvid}: {exc}", file=sys.stderr)

        try:
            pages = video_pages(crawler_util.fetch_video_cid(bvid, cookie))
            time.sleep(constant.SLEEP_INTERVAL_AFTER_API_CALL_SECS)
        except (requests.RequestException, ValueError) as exc:
            print(f"Warning: could not list video pages for {bvid}: {exc}", file=sys.stderr)
            continue
        description_path = os.path.join(video_dir, "description.txt")
        if not os.path.exists(description_path):
            storage_util.dump_description(archive["title"], description_path)
        source_url = f"https://www.bilibili.com/video/{bvid}"
        for index, cid in enumerate(pages, 1):
            video.download_video(
                bvid, os.path.join(video_dir, f"video_{bvid}_p{index}.mp4"),
                cookie, video_quality, cid=cid,
                source_label=f"video {bvid} part {index}", source_url=source_url,
            )

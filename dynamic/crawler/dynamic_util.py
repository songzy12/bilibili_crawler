import sys

from . import constant


def build_dynamic_api_url(mid, offset=""):
    if offset:
        return f"{constant.DYNAMIC_API_ROOT}?host_mid={mid}&offset={offset}"
    return f"{constant.DYNAMIC_API_ROOT}?host_mid={mid}"


def has_more(resp):
    return resp["data"]["has_more"]


def build_next_dynamic_api_url(mid, resp):
    if not has_more(resp):
        return ""
    return build_dynamic_api_url(mid, resp["data"]["offset"])


def reached_time_range_cutoff(resp, time_range, skip_first=False):
    if time_range is None:
        return False

    for index, item in enumerate(resp["data"]["items"]):
        if skip_first and index == 0:
            continue
        author = item.get("modules", {}).get("module_author")
        pub_ts = author.get("pub_ts") if author is not None else None
        if pub_ts not in (None, "") and int(pub_ts) < time_range[0]:
            return True
    return False


def _in_time_range(item, time_range):
    pub_ts = int(item["modules"]["module_author"]["pub_ts"])
    return time_range is None or time_range[0] <= pub_ts <= time_range[1]


def _parse_video(item):
    module_dynamic = item["modules"]["module_dynamic"]
    archive = (module_dynamic["major"] or {}).get("archive")
    if not archive:
        return None
    cover = archive["cover"]
    if cover.startswith("//"):
        cover = "https:" + cover
    return {
        "t_url": "https://t.bilibili.com/" + item["id_str"],
        "upload_timestamp": item["modules"]["module_author"]["pub_ts"],
        "pictures": [cover],
        "video": {
            "bvid": archive["bvid"],
            "title": archive["title"],
            "duration": archive.get("duration_text", ""),
            "text": (module_dynamic.get("desc") or {}).get("text") or "",
        },
    }


def parse_video_duration(value):
    if not isinstance(value, str):
        raise ValueError("Invalid video duration")
    parts = value.split(":")
    if (len(parts) not in (2, 3) or
            any(not part.isascii() or not part.isdecimal() for part in parts)):
        raise ValueError("Invalid video duration")
    numbers = [int(part) for part in parts]
    if numbers[-1] >= 60 or (len(numbers) == 3 and numbers[-2] >= 60):
        raise ValueError("Invalid video duration")
    seconds = 0
    for number in numbers:
        seconds = seconds * 60 + number
    return seconds


def _parse_draw(item):
    major = item["modules"]["module_dynamic"]["major"]
    if major is None:
        return None
    draw = major["draw"]
    return {
        "t_url": "https://t.bilibili.com/" + item["id_str"],
        "doc_id": draw["id"],
        "upload_timestamp": item["modules"]["module_author"]["pub_ts"],
        "pictures": [picture["src"] for picture in draw["items"]],
    }


def parse_metadata(resp, time_range=None):
    metadata = {}
    skipped_ids = set()

    for item in resp["data"]["items"]:
        if item["type"] == "DYNAMIC_TYPE_AV":
            parse_item, kind = _parse_video, "video"
        elif item["type"] == "DYNAMIC_TYPE_DRAW":
            parse_item, kind = _parse_draw, "image"
        else:
            continue

        id_str = item["id_str"]
        if not _in_time_range(item, time_range):
            continue
        parsed = parse_item(item)
        if parsed is None:
            print(f"Warning: dynamic {id_str} has no {kind} details; will retry",
                  file=sys.stderr)
            skipped_ids.add(id_str)
            continue
        metadata[id_str] = parsed

    return metadata, skipped_ids


def opus_content(resp):
    if resp.get("code") != 0:
        raise ValueError(f"Opus API error {resp.get('code')}: {resp.get('message')}")
    try:
        modules = resp["data"]["item"]["modules"]
        content_modules = [
            module["module_content"]
            for module in modules
            if module["module_type"] == "MODULE_TYPE_CONTENT"
        ]
        if len(content_modules) != 1 or content_modules[0] is None:
            raise ValueError("Opus response does not contain one content module")
        return content_modules[0]["paragraphs"]
    except (KeyError, TypeError) as exc:
        raise ValueError(f"Malformed opus detail response: {exc}") from exc


def parse_opus_description(resp):
    try:
        paragraphs = []
        for paragraph in opus_content(resp):
            paragraph_type = paragraph["para_type"]
            if paragraph_type in (2, 6):
                continue
            if paragraph_type != 1:
                raise ValueError(f"Unsupported opus paragraph type: {paragraph_type}")
            words = []
            for node in paragraph["text"]["nodes"]:
                if node["type"] != "TEXT_NODE_TYPE_WORD":
                    raise ValueError(f"Unsupported opus text node type: {node['type']}")
                words.append(node["word"]["words"])
            paragraphs.append("".join(words))
        return "\n".join(paragraphs)
    except (KeyError, TypeError) as exc:
        raise ValueError(f"Malformed opus detail response: {exc}") from exc


def parse_opus_live_photos(resp):
    try:
        pictures = []
        for paragraph in opus_content(resp):
            if paragraph["para_type"] == 2:
                paragraph_pictures = paragraph["pic"]["pics"]
                if not isinstance(paragraph_pictures, list):
                    raise ValueError("Invalid opus picture list")
                pictures.extend(paragraph_pictures)
        if not pictures:
            raise ValueError("Opus response contains no pictures")
        live_photos = []
        for picture in pictures:
            live_url = picture["live_url"]
            if live_url is not None and not isinstance(live_url, str):
                raise ValueError("Invalid live photo URL")
            if live_url:
                if not isinstance(picture["url"], str) or not picture["url"]:
                    raise ValueError("Invalid live photo URL")
                live_photos.append((picture["url"], live_url))
        return live_photos
    except (KeyError, TypeError) as exc:
        raise ValueError(f"Malformed opus picture data: {exc}") from exc


def parse_video_cid(resp):
    if resp.get("code") != 0:
        raise ValueError(f"Video view API error {resp.get('code')}: {resp.get('message')}")
    try:
        return resp["data"]["cid"]
    except (KeyError, TypeError) as exc:
        raise ValueError(f"Malformed video view response: {exc}") from exc


def parse_video_urls(resp):
    if resp.get("code") != 0:
        # 87008 indicates a charging-exclusive video (充电专属).
        raise ValueError(f"Video playurl API error {resp.get('code')}: {resp.get('message')}")
    try:
        durl = resp["data"]["durl"]
        if len(durl) != 1 or not durl[0]["url"]:
            raise ValueError("Expected exactly one video segment")
        backup_urls = durl[0].get("backup_url") or []
        if not isinstance(backup_urls, list):
            raise ValueError("Invalid video backup_url list")
        urls = []
        seen = set()
        for candidate in (durl[0]["url"], *backup_urls):
            if isinstance(candidate, str) and candidate and candidate not in seen:
                seen.add(candidate)
                urls.append(candidate)
        if not urls:
            raise ValueError("Expected at least one video URL")
        return urls
    except (KeyError, TypeError) as exc:
        raise ValueError(f"Malformed video playurl response: {exc}") from exc


def parse_video_url(resp):
    return parse_video_urls(resp)[0]


def parse_dash_video_streams(resp, quality=constant.VIDEO_QUALITY):
    if resp.get("code") != 0:
        raise ValueError(f"Video playurl API error {resp.get('code')}: {resp.get('message')}")
    try:
        dash = resp["data"]["dash"]
        videos = dash["video"]
        if not isinstance(videos, list) or not all(isinstance(item, dict) for item in videos):
            raise ValueError("Invalid DASH video list")
        candidates = [item for item in videos if item.get("id") == quality]
        if not candidates:
            return None
        audio = dash["audio"]
        if not isinstance(audio, list) or not audio or not all(
                isinstance(item, dict) for item in audio):
            raise ValueError("DASH response has no audio streams")

        def rank_video(item):
            codec = item.get("codecs")
            return (isinstance(codec, str) and codec.startswith("avc"),
                    item.get("bandwidth") if type(item.get("bandwidth")) is int else 0)

        def rank_audio(item):
            return item.get("bandwidth") if type(item.get("bandwidth")) is int else 0

        def stream_urls(item):
            url = item.get("baseUrl") or item.get("base_url")
            backups = item.get("backupUrl", item.get("backup_url")) or []
            if not isinstance(url, str) or not url or not isinstance(backups, list):
                raise ValueError("Invalid DASH stream URL")
            if not all(isinstance(backup, str) and backup for backup in backups):
                raise ValueError("Invalid DASH backup URL")
            return list(dict.fromkeys([url, *backups]))

        return stream_urls(max(candidates, key=rank_video)), stream_urls(max(audio, key=rank_audio))
    except (KeyError, TypeError) as exc:
        raise ValueError(f"Malformed DASH response: {exc}") from exc

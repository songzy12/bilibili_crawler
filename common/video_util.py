from . import constant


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

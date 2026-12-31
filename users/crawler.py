import json
import os
import tempfile
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit

import requests

from common import crawler_util

PROFILE_API = "https://api.bilibili.com/x/web-interface/card"
_SESSION = requests.Session()


def profile_path(output_dir, mid):
    return os.path.join(output_dir, "users", str(mid), "profile.json")


def fetch_profile(mid, cookie):
    response = _SESSION.get(
        PROFILE_API,
        params={"mid": mid},
        headers=crawler_util._build_headers(cookie),
        timeout=30,
    )
    response.raise_for_status()
    result = response.json()
    if not isinstance(result, dict) or type(result.get("code")) is not int:
        raise ValueError(f"Malformed profile API response for user {mid}: missing code")
    if result["code"] != 0:
        raise ValueError(
            f"Profile API error for user {mid}: {result['code']} {result.get('message')}"
        )
    data = result.get("data")
    card = data.get("card") if isinstance(data, dict) else None
    if (not isinstance(card, dict)
            or str(card.get("mid")) != str(mid)
            or not all(isinstance(card.get(key), str) for key in ("name", "face", "sign"))):
        raise ValueError(f"Malformed profile API response for user {mid}: invalid card")
    return {
        "mid": mid,
        "name": card["name"],
        "avatar_url": card["face"],
        "bio": card["sign"],
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def download_avatar(profile, output_dir):
    parts = urlsplit(profile["avatar_url"])
    try:
        valid = (parts.scheme in ("", "http", "https")
                 and (parts.scheme or profile["avatar_url"].startswith("//"))
                 and parts.hostname and not parts.username and not parts.password
                 and parts.port is None
                 and any(parts.hostname == domain or parts.hostname.endswith("." + domain)
                         for domain in ("hdslb.com", "biliimg.com")))
    except ValueError as exc:
        raise ValueError(f"Invalid avatar URL for user {profile['mid']}") from exc
    if not valid:
        raise ValueError(f"Invalid avatar URL for user {profile['mid']}")
    extension = os.path.splitext(parts.path.split("@", 1)[0])[1].lower()
    if extension not in (".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif"):
        extension = ".image"
    filename = "avatar" + extension
    path = os.path.join(output_dir, "users", str(profile["mid"]), filename)
    url = urlunsplit(("https", parts.netloc, parts.path, parts.query, ""))
    crawler_util.download_file(url, path, "", "Empty avatar response")
    profile["avatar_file"] = filename
    return path


def save_profile(profile, output_dir):
    path = profile_path(output_dir, profile["mid"])
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".profile.", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(profile, file, ensure_ascii=False, indent=2)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def load_profile(output_dir, mid):
    path = profile_path(output_dir, mid)
    try:
        with open(path, encoding="utf-8") as file:
            profile = json.load(file)
    except FileNotFoundError:
        return None
    if (not isinstance(profile, dict) or str(profile.get("mid")) != str(mid)
            or not all(isinstance(profile.get(key), str)
                       for key in ("name", "avatar_url", "bio", "fetched_at"))):
        raise ValueError(f"Invalid user profile in {path}")
    return profile

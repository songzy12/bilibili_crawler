import os
import tempfile

import requests
from . import constant
from . import storage_util

_SESSION = requests.Session()


def fetch_dynamic_api(api_url, cookie):
    headers = constant.HEADERS_TEMPLATE.copy()
    headers["Cookie"] = cookie

    print(f"fetching {api_url}")
    return _SESSION.get(api_url, headers=headers).json()


def fetch_opus_detail(dynamic_id, cookie):
    headers = {"User-Agent": "Mozilla/5.0", "Referer": "https://www.bilibili.com/"}
    if cookie:
        headers["Cookie"] = cookie
    print(f"fetching details for dynamic: {dynamic_id}")
    response = _SESSION.get(
        constant.OPUS_DETAIL_API_ROOT,
        params={"id": dynamic_id},
        headers=headers,
        timeout=30,
    )
    response.raise_for_status()
    return response.json()


def download_live_photo(live_url, filepath, cookie):
    storage_util.make_parent_dirs_if_not_exist(filepath)
    headers = {"User-Agent": "Mozilla/5.0", "Referer": "https://www.bilibili.com/"}
    if cookie:
        headers["Cookie"] = cookie
    temp_path = None
    try:
        with _SESSION.get(live_url, headers=headers, stream=True, timeout=30) as response:
            response.raise_for_status()
            with tempfile.NamedTemporaryFile(dir=os.path.dirname(filepath), delete=False) as temp:
                temp_path = temp.name
                for chunk in response.iter_content(chunk_size=65536):
                    temp.write(chunk)
                if temp.tell() == 0:
                    raise requests.RequestException("Empty live photo response")
        os.replace(temp_path, filepath)
    finally:
        if temp_path and os.path.exists(temp_path):
            os.unlink(temp_path)


def fetch_picture(picture_url, cookie=None):
    # Use minimal headers suitable for CDN image fetches.
    headers = {
        "User-Agent": constant.HEADERS_TEMPLATE.get("User-Agent", ""),
        "Referer": "https://www.bilibili.com/",
    }
    if cookie:
        headers["Cookie"] = cookie

    return _SESSION.get(picture_url, headers=headers).content

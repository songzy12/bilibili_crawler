import os
import tempfile

import requests
from . import constant
from .. import storage_util

_SESSION = requests.Session()
_DEFAULT_TIMEOUT_SECS = 30
_DOWNLOAD_TIMEOUT_SECS = (15, 60)


def _build_headers(cookie):
    headers = constant.HEADERS_TEMPLATE.copy()
    headers["Referer"] = "https://www.bilibili.com/"
    headers["Cookie"] = cookie
    return headers


def fetch_dynamic_api(api_url, cookie):
    headers = _build_headers(cookie)
    print(f"fetching {api_url}")
    response = _SESSION.get(
        api_url,
        headers=headers,
        timeout=_DEFAULT_TIMEOUT_SECS,
    )
    response.raise_for_status()
    return response.json()


def fetch_opus_detail(dynamic_id, cookie):
    headers = _build_headers(cookie)
    print(f"fetching details for dynamic: {dynamic_id}")
    response = _SESSION.get(
        constant.OPUS_DETAIL_API_ROOT,
        params={"id": dynamic_id},
        headers=headers,
        timeout=_DEFAULT_TIMEOUT_SECS,
    )
    response.raise_for_status()
    return response.json()


def fetch_video_cid(bvid, cookie):
    response = _SESSION.get(
        constant.VIDEO_VIEW_API_ROOT,
        params={"bvid": bvid},
        headers=_build_headers(cookie),
        timeout=_DEFAULT_TIMEOUT_SECS,
    )
    response.raise_for_status()
    return response.json()


def fetch_video_playurl(bvid, cid, cookie):
    response = _SESSION.get(
        constant.VIDEO_PLAYURL_API_ROOT,
        params={"bvid": bvid, "cid": cid, "qn": constant.VIDEO_QUALITY, "fnval": 0},
        headers=_build_headers(cookie),
        timeout=_DEFAULT_TIMEOUT_SECS,
    )
    response.raise_for_status()
    return response.json()


def download_live_photo(live_url, filepath, cookie):
    download_file(live_url, filepath, cookie, "Empty live photo response")


def download_file(url, filepath, cookie, empty_message="Empty response"):
    storage_util.make_parent_dirs_if_not_exist(filepath)
    headers = _build_headers(cookie)
    temp_path = None
    try:
        with _SESSION.get(
            url,
            headers=headers,
            stream=True,
            timeout=_DOWNLOAD_TIMEOUT_SECS,
        ) as response:
            response.raise_for_status()
            with tempfile.NamedTemporaryFile(dir=os.path.dirname(filepath), delete=False) as temp:
                temp_path = temp.name
                for chunk in response.iter_content(chunk_size=65536):
                    temp.write(chunk)
                if temp.tell() == 0:
                    raise requests.RequestException(empty_message)
        os.replace(temp_path, filepath)
    finally:
        if temp_path and os.path.exists(temp_path):
            os.unlink(temp_path)


def fetch_picture(picture_url, cookie):
    headers = _build_headers(cookie)
    response = _SESSION.get(
        picture_url,
        headers=headers,
        timeout=_DEFAULT_TIMEOUT_SECS,
    )
    response.raise_for_status()
    return response.content

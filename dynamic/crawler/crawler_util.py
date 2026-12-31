import shutil as shutil
import subprocess as subprocess

from common import crawler_util as shared
from . import constant

_SESSION = shared._SESSION
_DEFAULT_TIMEOUT_SECS = shared._DEFAULT_TIMEOUT_SECS
_build_headers = shared._build_headers
fetch_video_cid = shared.fetch_video_cid
fetch_video_playurl = shared.fetch_video_playurl
download_file = shared.download_file


def fetch_dynamic_api(api_url, cookie):
    headers = _build_headers(cookie)
    print(f"fetching {api_url}")
    response = _SESSION.get(
        api_url,
        headers=headers,
        timeout=_DEFAULT_TIMEOUT_SECS,
    )
    response.raise_for_status()
    result = response.json()
    if not isinstance(result, dict):
        raise ValueError("Malformed dynamic API response: expected an object")
    if "code" not in result:
        raise ValueError("Malformed dynamic API response: missing code")
    if result["code"] != 0:
        raise ValueError(
            f"Dynamic API error {result['code']}: {result.get('message')}"
        )
    if not isinstance(result.get("data"), dict):
        raise ValueError("Malformed dynamic API response: missing or invalid data")
    return result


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


def fetch_picture(picture_url, cookie):
    response = _SESSION.get(
        picture_url,
        headers=_build_headers(cookie),
        timeout=_DEFAULT_TIMEOUT_SECS,
    )
    response.raise_for_status()
    return response.content


def download_live_photo(live_url, filepath, cookie):
    download_file(live_url, filepath, cookie, "Empty live photo response")


def download_video_streams(video_urls, audio_urls, filepath, cookie):
    return shared.download_video_streams(
        video_urls, audio_urls, filepath, cookie, downloader=download_file)

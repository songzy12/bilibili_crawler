import os
import shutil
import subprocess
import sys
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


def fetch_video_cid(bvid, cookie):
    response = _SESSION.get(
        constant.VIDEO_VIEW_API_ROOT,
        params={"bvid": bvid},
        headers=_build_headers(cookie),
        timeout=_DEFAULT_TIMEOUT_SECS,
    )
    response.raise_for_status()
    return response.json()


def fetch_video_playurl(bvid, cid, cookie, dash=False, quality=constant.VIDEO_QUALITY):
    response = _SESSION.get(
        constant.VIDEO_PLAYURL_API_ROOT,
        params={"bvid": bvid, "cid": cid, "qn": quality,
                "fnval": 16 if dash else 0},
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


def download_video_streams(video_urls, audio_urls, filepath, cookie):
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        raise FileNotFoundError("FFmpeg is required for DASH downloads; install ffmpeg")

    with tempfile.TemporaryDirectory(dir=os.path.dirname(filepath)) as directory:
        video_path = os.path.join(directory, "video.mp4")
        audio_path = os.path.join(directory, "audio.m4a")
        output_path = os.path.join(directory, "combined.mp4")
        for urls, path in ((video_urls, video_path), (audio_urls, audio_path)):
            for index, url in enumerate(urls):
                try:
                    download_file(url, path, cookie, "Empty DASH stream response")
                    break
                except requests.RequestException:
                    if index + 1 == len(urls):
                        raise
                    print("Warning: DASH stream download failed; trying backup URL",
                          file=sys.stderr)
        result = subprocess.run(
            [ffmpeg, "-nostdin", "-v", "error", "-y",
             "-i", video_path, "-i", audio_path, "-map", "0:v:0", "-map", "1:a:0",
             "-c", "copy", "-movflags", "+faststart", output_path],
            capture_output=True, text=True, check=False,
        )
        if result.returncode:
            raise ValueError(f"FFmpeg could not combine DASH streams: {result.stderr.strip()}")
        if not os.path.isfile(output_path) or os.path.getsize(output_path) == 0:
            raise ValueError("FFmpeg produced an empty DASH output")
        os.replace(output_path, filepath)


def fetch_picture(picture_url, cookie):
    headers = _build_headers(cookie)
    response = _SESSION.get(
        picture_url,
        headers=headers,
        timeout=_DEFAULT_TIMEOUT_SECS,
    )
    response.raise_for_status()
    return response.content

import os
import sys
import time

import requests

from . import constant, crawler_util, video_util


def download_video(bvid, filepath, cookie, video_quality=constant.VIDEO_QUALITY,
                   *, cid=None, source_label, source_url, source_kind="Source",
                   client=crawler_util):
    if os.path.exists(filepath):
        print(f"skipped: {bvid} {filepath}")
        return
    quality_label = next((name for name, value in constant.VIDEO_QUALITIES.items()
                          if value == video_quality), str(video_quality))
    try:
        try:
            if cid is None:
                cid = video_util.parse_video_cid(client.fetch_video_cid(bvid, cookie))
                time.sleep(constant.SLEEP_INTERVAL_AFTER_API_CALL_SECS)
            response = client.fetch_video_playurl(bvid, cid, cookie, quality=video_quality)
            video_urls = video_util.parse_video_urls(response)
            quality = response["data"].get("quality")
            streams = None
            if type(quality) is not int or quality < video_quality:
                time.sleep(constant.SLEEP_INTERVAL_AFTER_API_CALL_SECS)
                dash_response = client.fetch_video_playurl(
                    bvid, cid, cookie, dash=True, quality=video_quality)
                streams = video_util.parse_dash_video_streams(dash_response, video_quality)
                if streams is None:
                    print(f"Warning: {quality_label} unavailable for {source_label}; "
                          f"using combined stream quality {quality!r}\n"
                          f"{source_kind}: {source_url}", file=sys.stderr)
        finally:
            time.sleep(constant.SLEEP_INTERVAL_AFTER_API_CALL_SECS)
        print(f"crawling video: {bvid} -> storing at: {filepath}\n"
              f"{source_kind}: {source_url}", flush=True)
        last_exc = None
        try:
            if streams is not None:
                client.download_video_streams(*streams, filepath, cookie)
                return
            for index, video_url in enumerate(video_urls):
                try:
                    client.download_file(video_url, filepath, cookie, "Empty video response")
                    last_exc = None
                    break
                except requests.RequestException as exc:
                    last_exc = exc
                    if index + 1 < len(video_urls):
                        print(
                            f"Retrying video {bvid} with backup URL after error: {exc}",
                            file=sys.stderr,
                        )
            if last_exc is not None:
                raise last_exc
        finally:
            time.sleep(constant.SLEEP_INTERVAL_AFTER_PICTURE_DOWNLOAD_SECS)
    except (requests.RequestException, ValueError) as exc:
        print(f"Warning: could not download video for {source_label}: {exc}\n"
              f"{source_kind}: {source_url}\n"
              f"Video: https://www.bilibili.com/video/{bvid}",
              file=sys.stderr)

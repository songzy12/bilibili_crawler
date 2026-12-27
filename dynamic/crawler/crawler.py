import os
import sys
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit, urlunsplit

import requests

from . import constant
from . import crawler_util
from . import dynamic_util
from .. import storage_util


def update_metadata(metadata_dict,
                    mid,
                    cookie,
                    force_update_all,
                    pending_ids,
                    output_dir,
                    time_range=None):
    dynamic_api_url = dynamic_util.build_dynamic_api_url(mid)
    # Keep resolved IDs on disk until their metadata has been saved.
    persisted_pending = pending_ids.copy()
    is_first_page = True
    while dynamic_api_url != "":
        api_resp = crawler_util.fetch_dynamic_api(dynamic_api_url, cookie)
        time.sleep(constant.SLEEP_INTERVAL_AFTER_API_CALL_SECS)

        cur_metadata_dict, skipped_ids = dynamic_util.parse_metadata(
            api_resp, time_range)
        pending_ids.difference_update(cur_metadata_dict)
        pending_ids.update(skipped_ids)
        if not skipped_ids.issubset(persisted_pending):
            persisted_pending.update(skipped_ids)
            storage_util.dump_pending_ids(mid, persisted_pending, output_dir)

        if (not has_new_metadata(metadata_dict, cur_metadata_dict) and
                not force_update_all and not skipped_ids):
            print("no new metadata in the current batch, shortcutting...")
            break
        metadata_dict.update(cur_metadata_dict)

        if dynamic_util.reached_time_range_cutoff(api_resp,
                                                  time_range,
                                                  skip_first=is_first_page):
            print("Reached the start of the selected time range.")
            break
        is_first_page = False

        dynamic_api_url = dynamic_util.build_next_dynamic_api_url(mid, api_resp)

    if pending_ids:
        print(
            f"Warning: {len(pending_ids)} pending dynamics remain for user {mid}; "
            "run `python -m dynamic.retry_pending` with "
            "--cookie-file and --user-ids-file to retry them",
            file=sys.stderr,
        )
    return metadata_dict


def has_new_metadata(metadata_dict, cur_metadata_dict):
    for key in cur_metadata_dict:
        if key not in metadata_dict:
            return True
    return False


def download_picture(mid,
                     picture_url,
                     pub_ts,
                     index,
                     cookie,
                     output_dir=storage_util.DEFAULT_OUTPUT_DIR):
    filepath = storage_util.build_picture_filepath(mid, picture_url, pub_ts, index,
                                                   output_dir)
    if os.path.exists(filepath):
        print(f"skipped: {picture_url} {filepath}")
        return

    picture_content = crawler_util.fetch_picture(picture_url, cookie)
    time.sleep(constant.SLEEP_INTERVAL_AFTER_PICTURE_DOWNLOAD_SECS)

    print(f"crawling: {picture_url} -> storing at: {filepath}")
    storage_util.dump_picture(picture_content, filepath)


def _picture_retry_delay(exc, attempt):
    response = exc.response
    status = response.status_code if response is not None else None
    transient = (isinstance(exc, (requests.ConnectionError, requests.Timeout,
                                  requests.exceptions.ChunkedEncodingError)) or
                 status in (408, 429) or (status is not None and 500 <= status < 600))
    if not transient:
        return None

    delay = constant.PICTURE_RETRY_BACKOFF_SECS * 2 ** (attempt - 1)
    if status == 429:
        delay = max(delay, constant.PICTURE_RATE_LIMIT_RETRY_SECS)
        retry_after = response.headers.get("Retry-After")
        if retry_after:
            if retry_after.isascii() and retry_after.isdecimal():
                seconds = retry_after.lstrip("0") or "0"
                if len(seconds) > 6:
                    return None
                delay = max(delay, int(seconds))
            else:
                try:
                    retry_time = parsedate_to_datetime(retry_after)
                    if retry_time.tzinfo is None:
                        retry_time = retry_time.replace(tzinfo=timezone.utc)
                    delay = max(delay, (retry_time - datetime.now(timezone.utc)).total_seconds())
                except (TypeError, ValueError, OverflowError):
                    pass
    return delay if delay <= constant.PICTURE_MAX_RETRY_DELAY_SECS else None


def _download_picture_with_retry(mid, dynamic_id, picture_url, pub_ts, index, cookie,
                                 output_dir):
    for attempt in range(1, constant.PICTURE_DOWNLOAD_MAX_ATTEMPTS + 1):
        try:
            download_picture(mid, picture_url, pub_ts, index, cookie, output_dir)
            return True
        except requests.RequestException as exc:
            response = exc.response
            status = response.status_code if response is not None else None
            if status in (401, 403):
                raise
            delay = _picture_retry_delay(exc, attempt)
            if attempt < constant.PICTURE_DOWNLOAD_MAX_ATTEMPTS and delay is not None:
                print(f"Warning: picture {index} for dynamic {dynamic_id} failed "
                      f"({type(exc).__name__}); retrying in {delay:g}s", file=sys.stderr)
                time.sleep(delay)
                continue

            parts = urlsplit(picture_url)
            safe_url = urlunsplit((parts.scheme, parts.netloc.rsplit("@", 1)[-1],
                                   parts.path, "", ""))
            error = type(exc).__name__
            if status is not None:
                error += f" (HTTP {status})"
            storage_util.append_picture_failure(mid, {
                "dynamic_id": str(dynamic_id),
                "picture_index": index,
                "picture_url": safe_url,
                "error": error,
            }, output_dir)
            print(f"Warning: could not download picture {index} for dynamic "
                  f"{dynamic_id}: {error}", file=sys.stderr)
            return False


def download_live_photos(mid, dynamic_id, item, response, cookie, output_dir):
    live_photos = dynamic_util.parse_opus_live_photos(response)
    if str(response["data"]["item"]["id_str"]) != str(dynamic_id):
        raise ValueError(f"Opus response ID does not match dynamic {dynamic_id}")
    for still_url, live_url in live_photos:
        still = urlsplit(still_url)
        matches = [(index, url)
                   for index, url in enumerate(item["pictures"])
                   if (urlsplit(url).hostname, urlsplit(url).path) == (still.hostname,
                                                                       still.path)]
        if len(matches) != 1:
            raise ValueError(
                f"Cannot uniquely match live photo to a picture in dynamic {dynamic_id}"
            )
        index, picture_url = matches[0]
        picture_filepath = storage_util.build_picture_filepath(
            mid, picture_url, item["upload_timestamp"], index, output_dir)
        filepath = storage_util.build_live_photo_filepath(picture_filepath, live_url)
        if not os.path.exists(filepath):
            print(f"crawling live photo: {live_url} -> storing at: {filepath}")
            try:
                crawler_util.download_live_photo(live_url, filepath, cookie)
            finally:
                time.sleep(constant.SLEEP_INTERVAL_AFTER_PICTURE_DOWNLOAD_SECS)


def download_video(mid, dynamic_id, item, cookie, output_dir,
                   video_quality=constant.VIDEO_QUALITY, short_video_only=False):
    video = item["video"]
    pub_ts = item["upload_timestamp"]
    description_filepath = storage_util.build_description_filepath(
        mid, dynamic_id, pub_ts, output_dir)
    if not os.path.exists(description_filepath):
        text = "\n".join(part for part in (video["title"], video.get("text", "")) if part)
        storage_util.dump_description(text, description_filepath)

    if short_video_only:
        try:
            duration = dynamic_util.parse_video_duration(video.get("duration"))
        except ValueError:
            print(f"Warning: skipping video for dynamic {dynamic_id}: "
                  "duration is missing or invalid", file=sys.stderr)
            return
        if duration >= constant.SHORT_VIDEO_LIMIT_MINUTES * 60:
            print(f"skipped: {video['bvid']} (duration {video['duration']}; "
                  f"not shorter than {constant.SHORT_VIDEO_LIMIT_MINUTES} minutes)")
            return

    filepath = storage_util.build_video_filepath(mid, dynamic_id, video["bvid"], pub_ts,
                                                 output_dir)
    if os.path.exists(filepath):
        print(f"skipped: {video['bvid']} {filepath}")
        return
    quality_label = next((name for name, value in constant.VIDEO_QUALITIES.items()
                          if value == video_quality), str(video_quality))
    try:
        try:
            cid = dynamic_util.parse_video_cid(
                crawler_util.fetch_video_cid(video["bvid"], cookie))
            time.sleep(constant.SLEEP_INTERVAL_AFTER_API_CALL_SECS)
            response = crawler_util.fetch_video_playurl(
                video["bvid"], cid, cookie, quality=video_quality)
            video_urls = dynamic_util.parse_video_urls(response)
            quality = response["data"].get("quality")
            streams = None
            if type(quality) is not int or quality < video_quality:
                time.sleep(constant.SLEEP_INTERVAL_AFTER_API_CALL_SECS)
                dash_response = crawler_util.fetch_video_playurl(
                    video["bvid"], cid, cookie, dash=True, quality=video_quality)
                streams = dynamic_util.parse_dash_video_streams(dash_response, video_quality)
                if streams is None:
                    print(f"Warning: {quality_label} unavailable for dynamic {dynamic_id}; "
                          f"using combined stream quality {quality!r}\n"
                          f"Dynamic: https://t.bilibili.com/{dynamic_id}", file=sys.stderr)
        finally:
            time.sleep(constant.SLEEP_INTERVAL_AFTER_API_CALL_SECS)
        print(f"crawling video: {video['bvid']} -> storing at: {filepath}\n"
              f"Dynamic: https://t.bilibili.com/{dynamic_id}", flush=True)
        last_exc = None
        try:
            if streams is not None:
                crawler_util.download_video_streams(*streams, filepath, cookie)
                return
            for index, video_url in enumerate(video_urls):
                try:
                    crawler_util.download_file(
                        video_url, filepath, cookie, "Empty video response"
                    )
                    last_exc = None
                    break
                except requests.RequestException as exc:
                    last_exc = exc
                    if index + 1 < len(video_urls):
                        print(
                            f"Retrying video {video['bvid']} with backup URL after error: {exc}",
                            file=sys.stderr,
                        )
            if last_exc is not None:
                raise last_exc
        finally:
            time.sleep(constant.SLEEP_INTERVAL_AFTER_PICTURE_DOWNLOAD_SECS)
    except (requests.RequestException, ValueError) as exc:
        print(f"Warning: could not download video for dynamic {dynamic_id}: {exc}\n"
              f"Dynamic: https://t.bilibili.com/{dynamic_id}\n"
              f"Video: https://www.bilibili.com/video/{video['bvid']}",
              file=sys.stderr)


def download_pictures(mid,
                      metadata_dict,
                      cookie,
                      output_dir=storage_util.DEFAULT_OUTPUT_DIR,
                      download_videos=False,
                      video_quality=constant.VIDEO_QUALITY,
                      short_video_only=False):
    failed_pictures = 0
    for dynamic_id, item in metadata_dict.items():
        pub_ts = item["upload_timestamp"]
        if "video" in item:
            for index, picture_url in enumerate(item["pictures"]):
                if not _download_picture_with_retry(mid, dynamic_id, picture_url, pub_ts,
                                                    index, cookie, output_dir):
                    failed_pictures += 1
            if download_videos:
                download_video(mid, dynamic_id, item, cookie,
                               output_dir, video_quality, short_video_only)
            continue
        description_filepath = storage_util.build_description_filepath(
            mid, dynamic_id, pub_ts, output_dir)
        checked_filepath = description_filepath + ".live-checked"
        need_description = not os.path.exists(description_filepath)
        need_live_photos = not os.path.exists(checked_filepath)
        if need_description or need_live_photos:
            try:
                try:
                    response = crawler_util.fetch_opus_detail(dynamic_id, cookie)
                finally:
                    time.sleep(constant.SLEEP_INTERVAL_AFTER_API_CALL_SECS)
            except (requests.RequestException, ValueError) as exc:
                print(
                    f"Warning: could not fetch details for dynamic {dynamic_id}: {exc}",
                    file=sys.stderr,
                )
            else:
                if need_description:
                    try:
                        description = dynamic_util.parse_opus_description(response)
                    except ValueError as exc:
                        print(
                            f"Warning: could not parse description for dynamic {dynamic_id}: {exc}",
                            file=sys.stderr)
                    else:
                        storage_util.dump_description(description, description_filepath)
                if need_live_photos:
                    try:
                        download_live_photos(mid, dynamic_id, item, response, cookie,
                                             output_dir)
                    except (requests.RequestException, ValueError, KeyError,
                            TypeError) as exc:
                        print(
                            f"Warning: could not download live photos for dynamic {dynamic_id}: {exc}",
                            file=sys.stderr)
                    else:
                        storage_util.dump_description("", checked_filepath)

        for index, picture_url in enumerate(item["pictures"]):
            if not _download_picture_with_retry(mid, dynamic_id, picture_url, pub_ts,
                                                index, cookie, output_dir):
                failed_pictures += 1
    if failed_pictures:
        print(f"Warning: {failed_pictures} picture download(s) failed for user {mid}; "
              f"details appended to {storage_util.PICTURE_FAILURES_FILENAME}",
              file=sys.stderr)

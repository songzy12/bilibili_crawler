import os
import sys
import time
from urllib.parse import urlsplit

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
    unseen_pending = pending_ids.copy()
    # Keep resolved IDs on disk until their metadata has been saved.
    persisted_pending = pending_ids.copy()
    is_first_page = True
    while dynamic_api_url != "":
        api_resp = crawler_util.fetch_dynamic_api(dynamic_api_url, cookie)
        time.sleep(constant.SLEEP_INTERVAL_AFTER_API_CALL_SECS)

        cur_metadata_dict, skipped_ids = dynamic_util.parse_metadata(
            api_resp, time_range)
        unseen_pending.difference_update(cur_metadata_dict, skipped_ids)
        pending_ids.difference_update(cur_metadata_dict)
        pending_ids.update(skipped_ids)
        if not skipped_ids.issubset(persisted_pending):
            persisted_pending.update(skipped_ids)
            storage_util.dump_pending_ids(mid, persisted_pending, output_dir)

        if (not has_new_metadata(metadata_dict, cur_metadata_dict) and
                not force_update_all and not unseen_pending and not skipped_ids):
            print(f"no new metadata in the current batch, shortcutting...")
            break
        metadata_dict.update(cur_metadata_dict)

        if dynamic_util.reached_time_range_cutoff(api_resp,
                                                  time_range,
                                                  skip_first=is_first_page):
            print("Reached the start of the selected time range.")
            break
        is_first_page = False

        dynamic_api_url = dynamic_util.build_next_dynamic_api_url(mid, api_resp)

    if unseen_pending:
        print(
            f"Warning: {len(unseen_pending)} pending dynamics were not resolved "
            f"in the selected time range for user {mid}; "
            "they will be retried",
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


def download_video(mid, dynamic_id, item, cookie, output_dir):
    video = item["video"]
    pub_ts = item["upload_timestamp"]
    description_filepath = storage_util.build_description_filepath(
        mid, dynamic_id, pub_ts, output_dir)
    if not os.path.exists(description_filepath):
        text = "\n".join(part for part in (video["title"], video.get("text", "")) if part)
        storage_util.dump_description(text, description_filepath)

    filepath = storage_util.build_video_filepath(mid, dynamic_id, video["bvid"], pub_ts,
                                                 output_dir)
    if os.path.exists(filepath):
        print(f"skipped: {video['bvid']} {filepath}")
        return
    try:
        try:
            cid = dynamic_util.parse_video_cid(
                crawler_util.fetch_video_cid(video["bvid"], cookie))
            time.sleep(constant.SLEEP_INTERVAL_AFTER_API_CALL_SECS)
            video_urls = dynamic_util.parse_video_urls(
                crawler_util.fetch_video_playurl(video["bvid"], cid, cookie))
        finally:
            time.sleep(constant.SLEEP_INTERVAL_AFTER_API_CALL_SECS)
        print(f"crawling video: {video['bvid']} -> storing at: {filepath}")
        last_exc = None
        try:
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
        print(f"Warning: could not download video for dynamic {dynamic_id}: {exc}",
              file=sys.stderr)


def download_pictures(mid,
                      metadata_dict,
                      cookie,
                      output_dir=storage_util.DEFAULT_OUTPUT_DIR,
                      download_videos=False):
    for dynamic_id, item in metadata_dict.items():
        pub_ts = item["upload_timestamp"]
        if "video" in item:
            for index, picture_url in enumerate(item["pictures"]):
                download_picture(mid, picture_url, pub_ts, index, cookie, output_dir)
            if download_videos:
                download_video(mid, dynamic_id, item, cookie, output_dir)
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
            download_picture(mid, picture_url, pub_ts, index, cookie, output_dir)

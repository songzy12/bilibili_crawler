import os
import json
from datetime import datetime
from urllib.parse import urlsplit

DEFAULT_OUTPUT_DIR = "output"
URLS_FILENAME = "picture_urls.json"
PENDING_FILENAME = "pending_dynamic_ids.json"
PICTURE_FAILURES_FILENAME = "picture_failures.jsonl"
BROWSER_REFRESH_FILENAME = ".browser_refresh"


def notify_browser(output_dir):
    os.makedirs(output_dir, exist_ok=True)
    filepath = os.path.join(output_dir, BROWSER_REFRESH_FILENAME)
    with open(filepath, "a", encoding="utf-8"):
        os.utime(filepath, None)


def get_metadata_filepath(mid, output_dir=DEFAULT_OUTPUT_DIR):
    return os.path.join(output_dir, "dynamic", str(mid), URLS_FILENAME)


def load_metadata(mid, output_dir=DEFAULT_OUTPUT_DIR):
    urls_filepath = get_metadata_filepath(mid, output_dir)
    if not os.path.exists(urls_filepath):
        return {}

    with open(urls_filepath, encoding="utf-8") as f:
        return json.loads(f.read())


def dump_metadata(mid, picture_urls, output_dir=DEFAULT_OUTPUT_DIR):
    urls_filepath = get_metadata_filepath(mid, output_dir)
    make_parent_dirs_if_not_exist(urls_filepath)
    ordered = dict(sorted(
        picture_urls.items(),
        key=lambda entry: (int(entry[1]["upload_timestamp"]), int(entry[0])),
        reverse=True,
    ))
    with open(urls_filepath, mode="w", encoding="utf-8") as f:
        json.dump(ordered, f, ensure_ascii=False, indent=4)


def load_pending_ids(mid, output_dir=DEFAULT_OUTPUT_DIR):
    filepath = os.path.join(output_dir, "dynamic", str(mid), PENDING_FILENAME)
    if not os.path.exists(filepath):
        return set()

    with open(filepath, encoding="utf-8") as f:
        pending_ids = json.load(f)
    if not isinstance(pending_ids, list) or not all(isinstance(item, str) for item in pending_ids):
        raise ValueError(f"Invalid pending dynamic IDs in {filepath}")
    return set(pending_ids)


def dump_pending_ids(mid, pending_ids, output_dir=DEFAULT_OUTPUT_DIR):
    filepath = os.path.join(output_dir, "dynamic", str(mid), PENDING_FILENAME)
    make_parent_dirs_if_not_exist(filepath)
    with open(filepath, mode="w", encoding="utf-8") as f:
        json.dump(sorted(pending_ids), f, ensure_ascii=False, indent=4)


def append_picture_failure(mid, failure, output_dir=DEFAULT_OUTPUT_DIR):
    filepath = os.path.join(output_dir, "dynamic", str(mid), PICTURE_FAILURES_FILENAME)
    make_parent_dirs_if_not_exist(filepath)
    with open(filepath, mode="a", encoding="utf-8") as f:
        f.write(json.dumps(failure, ensure_ascii=False) + "\n")


def build_picture_filepath(mid, url, pub_ts, index, output_dir=DEFAULT_OUTPUT_DIR):
    pub_dt = datetime.fromtimestamp(int(pub_ts))
    picture_name = os.path.basename(url)
    return os.path.join(
        output_dir,
        "dynamic",
        str(mid),
        pub_dt.strftime("%Y/%m/%d_%H%M%S"),
        f"{index}_{picture_name}",
    )


def build_description_filepath(mid, dynamic_id, pub_ts, output_dir=DEFAULT_OUTPUT_DIR):
    pub_dt = datetime.fromtimestamp(int(pub_ts))
    return os.path.join(
        output_dir,
        "dynamic",
        str(mid),
        pub_dt.strftime("%Y/%m/%d_%H%M%S"),
        f"description_{dynamic_id}.txt",
    )


def build_video_filepath(mid, dynamic_id, bvid, pub_ts, output_dir=DEFAULT_OUTPUT_DIR):
    description_path = build_description_filepath(mid, dynamic_id, pub_ts, output_dir)
    return os.path.join(os.path.dirname(description_path), f"video_{bvid}.mp4")


def dump_description(description, filepath):
    make_parent_dirs_if_not_exist(filepath)
    with open(filepath, mode="w", encoding="utf-8") as f:
        f.write(description)


def build_live_photo_filepath(picture_filepath, live_url):
    extension = os.path.splitext(urlsplit(live_url).path)[1].lower()
    if extension not in (".mp4", ".mov"):
        extension = ".video"
    return picture_filepath + ".live" + extension


def dump_picture(picture_content, filepath):
    make_parent_dirs_if_not_exist(filepath)
    with open(filepath, "wb") as f:
        f.write(picture_content)


def make_parent_dirs_if_not_exist(filepath):
    parent_dir = os.path.dirname(filepath)
    if not os.path.exists(parent_dir):
        os.makedirs(parent_dir, exist_ok=True)

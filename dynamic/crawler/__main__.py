import argparse
import os
import time
from datetime import datetime

from . import crawler
from . import constant
from ..cli_util import parse_user_ids
from .. import storage_util


def parse_time_range(value):
    if value == "all":
        return None
    months = value[:-1]
    if (not value.endswith("m") or not months.isascii() or not months.isdecimal() or
            int(months) < 1):
        raise argparse.ArgumentTypeError(
            "expected 'all' or a positive number of months, e.g. '1m'")
    return int(months)


def format_timestamp(timestamp):
    return datetime.fromtimestamp(timestamp).astimezone().isoformat(
        sep=" ", timespec="seconds")


def main():
    parser = argparse.ArgumentParser(fromfile_prefix_chars="@")
    parser.add_argument(
        "--cookie-file",
        required=True,
        help="Path to a file containing the Bilibili Cookie",
    )
    parser.add_argument(
        "--user-ids-file",
        required=True,
        help="Path to a file with one user ID per line; # starts an optional comment",
    )
    parser.add_argument(
        "--output-dir",
        type=os.path.expanduser,
        default=storage_util.DEFAULT_OUTPUT_DIR,
        help="Output directory (default: output)",
    )
    parser.add_argument(
        "--force-rescan-metadata",
        action="store_true",
        help="Rescan metadata within the selected time range without early stopping "
             "(does not force media downloads)",
    )
    parser.add_argument(
        "--time-range",
        type=parse_time_range,
        metavar="all|Nm",
        help="Crawl all dates (default) or the last N months (30 days each), e.g. 1m",
    )
    parser.add_argument(
        "--download-videos",
        action="store_true",
        help="Also crawl video dynamics (DYNAMIC_TYPE_AV) as MP4 files",
    )
    parser.add_argument(
        "--short-video-only",
        action="store_true",
        help="With --download-videos, download only videos shorter than "
             f"{constant.SHORT_VIDEO_LIMIT_MINUTES} minutes",
    )
    parser.add_argument(
        "--video-quality",
        choices=tuple(constant.VIDEO_QUALITIES),
        default=constant.DEFAULT_VIDEO_QUALITY,
        help="Requested video quality (default: %(default)s)",
    )
    args = parser.parse_args()

    time_range = None
    if args.time_range is not None:
        now = int(time.time())
        time_range = (now - args.time_range * 30 * 24 * 60 * 60, now)

    with open(args.cookie_file, encoding="utf-8") as cookie_file:
        cookie = cookie_file.read().strip()
    if not cookie:
        raise ValueError(f"Cookie file is empty: {args.cookie_file}")

    for mid, user_name in parse_user_ids(args.user_ids_file):
        label = f" ({user_name})" if user_name else ""
        print(f"Processing user {mid}{label}")

        metadata_path = storage_util.get_metadata_filepath(mid, args.output_dir)
        print(f"Loading metadata from: {os.path.abspath(metadata_path)}", flush=True)
        metadata_dict = storage_util.load_metadata(mid, args.output_dir)
        if metadata_dict:
            timestamps = [int(item["upload_timestamp"]) for item in metadata_dict.values()]
            metadata_range = (f"{format_timestamp(min(timestamps))} to "
                              f"{format_timestamp(max(timestamps))}")
        else:
            metadata_range = "none"
        crawl_range = (f"{format_timestamp(time_range[0])} to {format_timestamp(time_range[1])}"
                       if time_range is not None else "all dates")
        print(f"Loaded metadata: {len(metadata_dict)} entries; date range: {metadata_range}\n"
              f"Configured crawl date range: {crawl_range}", flush=True)
        pending_ids = storage_util.load_pending_ids(mid, args.output_dir)
        crawler.update_metadata(metadata_dict, mid, cookie, args.force_rescan_metadata,
                                pending_ids, args.output_dir, time_range)
        storage_util.dump_metadata(mid, metadata_dict, args.output_dir)
        storage_util.dump_pending_ids(mid, pending_ids, args.output_dir)

        filtered_metadata = metadata_dict
        if time_range is not None:
            filtered_metadata = {
                dynamic_id: item
                for dynamic_id, item in metadata_dict.items()
                if time_range[0] <= int(item["upload_timestamp"]) <= time_range[1]
            }
        crawler.download_pictures(mid, filtered_metadata, cookie, args.output_dir,
                                 args.download_videos,
                                 constant.VIDEO_QUALITIES[args.video_quality],
                                 short_video_only=args.short_video_only)

    storage_util.notify_browser(args.output_dir)


if __name__ == "__main__":
    main()

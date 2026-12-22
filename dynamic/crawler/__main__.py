import argparse
import os
import time

from . import crawler
from . import constant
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


def parse_user_ids(user_ids_file):
    user_ids = []
    with open(user_ids_file, encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            user_id, separator, comment = line.partition("#")
            user_id = user_id.strip()
            if not user_id:
                continue
            if not user_id.isascii() or not user_id.isdecimal():
                raise ValueError(f"Invalid user ID in {user_ids_file}:{line_number}: "
                                 "expected digits before an optional # comment")
            user_ids.append((int(user_id), comment.strip() if separator else ""))

    if not user_ids:
        raise ValueError(f"No user IDs found in {user_ids_file}")
    return user_ids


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
        "--force-update-all",
        action="store_true",
        help="Whether to force update all picture URLs",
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
        "--video-quality",
        choices=tuple(constant.VIDEO_QUALITIES),
        default=constant.DEFAULT_VIDEO_QUALITY,
        help="Requested video quality (default: %(default)s)",
    )
    parser.add_argument(
        "--replace-videos",
        action="store_true",
        help="Replace existing videos when the requested quality is available (requires --download-videos)",
    )
    args = parser.parse_args()
    if args.replace_videos and not args.download_videos:
        parser.error("--replace-videos requires --download-videos")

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

        metadata_dict = storage_util.load_metadata(mid, args.output_dir)
        pending_ids = storage_util.load_pending_ids(mid, args.output_dir)
        crawler.update_metadata(metadata_dict, mid, cookie, args.force_update_all,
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
                                 args.download_videos, args.replace_videos,
                                 constant.VIDEO_QUALITIES[args.video_quality])

    storage_util.notify_browser(args.output_dir)


if __name__ == "__main__":
    main()

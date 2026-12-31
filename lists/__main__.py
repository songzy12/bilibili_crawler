import argparse
import os

from common import constant, storage_util
from . import crawler


def main():
    parser = argparse.ArgumentParser(
        description="Download videos from Bilibili season lists",
        fromfile_prefix_chars="@",
    )
    parser.add_argument("--cookie-file", required=True, help="Bilibili Cookie file")
    parser.add_argument("--list-url", action="append", required=True,
                        help="Season list URL; repeat for multiple lists")
    parser.add_argument("--output-dir", type=os.path.expanduser,
                        default=storage_util.DEFAULT_OUTPUT_DIR)
    parser.add_argument("--video-quality", choices=tuple(constant.VIDEO_QUALITIES),
                        default=constant.DEFAULT_VIDEO_QUALITY)
    args = parser.parse_args()
    lists = list(dict.fromkeys(crawler.parse_list_url(url) for url in args.list_url))
    with open(args.cookie_file, encoding="utf-8") as file:
        cookie = file.read().strip()
    if not cookie:
        raise ValueError(f"Cookie file is empty: {args.cookie_file}")

    for mid, season_id in lists:
        print(f"Processing season {season_id} for user {mid}", flush=True)
        metadata = crawler.fetch_season(mid, season_id, cookie)
        crawler.save_metadata(metadata, args.output_dir)
        storage_util.notify_browser(args.output_dir)
        try:
            crawler.download_season(metadata, cookie, args.output_dir,
                                    constant.VIDEO_QUALITIES[args.video_quality])
        finally:
            storage_util.notify_browser(args.output_dir)


if __name__ == "__main__":
    main()

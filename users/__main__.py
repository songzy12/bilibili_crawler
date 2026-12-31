import argparse
import os
import time

from common import constant, storage_util
from dynamic.cli_util import parse_user_ids
from . import crawler


def main():
    parser = argparse.ArgumentParser(
        description="Fetch Bilibili user profiles", fromfile_prefix_chars="@"
    )
    parser.add_argument("--cookie-file", required=True, help="Bilibili Cookie file")
    parser.add_argument("--user-ids-file", required=True, help="File containing user IDs")
    parser.add_argument("--output-dir", type=os.path.expanduser,
                        default=storage_util.DEFAULT_OUTPUT_DIR)
    args = parser.parse_args()
    with open(args.cookie_file, encoding="utf-8") as file:
        cookie = file.read().strip()
    if not cookie:
        raise ValueError(f"Cookie file is empty: {args.cookie_file}")

    users = dict(parse_user_ids(args.user_ids_file))
    for index, (mid, label) in enumerate(users.items()):
        if index:
            time.sleep(constant.SLEEP_INTERVAL_AFTER_API_CALL_SECS)
        print(f"Processing user {mid}{f' ({label})' if label else ''}", flush=True)
        profile = crawler.fetch_profile(mid, cookie)
        avatar_path = crawler.download_avatar(profile, args.output_dir)
        crawler.save_profile(profile, args.output_dir)
        storage_util.notify_browser(args.output_dir)
        print(f"Saved profile: {crawler.profile_path(args.output_dir, mid)}", flush=True)
        print(f"Saved avatar: {avatar_path}", flush=True)


if __name__ == "__main__":
    main()

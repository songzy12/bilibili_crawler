import argparse
import os

from .retry import retry_pending_metadata
from .. import storage_util
from ..cli_util import parse_user_ids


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
    args = parser.parse_args()

    with open(args.cookie_file, encoding="utf-8") as cookie_file:
        cookie = cookie_file.read().strip()
    if not cookie:
        raise ValueError(f"Cookie file is empty: {args.cookie_file}")

    for mid, user_name in parse_user_ids(args.user_ids_file):
        label = f" ({user_name})" if user_name else ""
        print(f"Retrying pending dynamics for user {mid}{label}")

        metadata_dict = storage_util.load_metadata(mid, args.output_dir)
        pending_ids = storage_util.load_pending_ids(mid, args.output_dir)
        retry_pending_metadata(metadata_dict, mid, cookie, pending_ids)
        storage_util.dump_metadata(mid, metadata_dict, args.output_dir)
        storage_util.dump_pending_ids(mid, pending_ids, args.output_dir)

    storage_util.notify_browser(args.output_dir)


if __name__ == "__main__":
    main()

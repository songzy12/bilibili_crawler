import sys
import time

from ..crawler import constant
from ..crawler import crawler_util
from ..crawler import dynamic_util


def retry_pending_metadata(metadata_dict, mid, cookie, pending_ids):
    pending_ids.difference_update(metadata_dict)
    remaining_to_find = pending_ids.copy()
    if not remaining_to_find:
        print(f"No pending dynamics to retry for user {mid}.")
        return metadata_dict

    dynamic_api_url = dynamic_util.build_dynamic_api_url(mid)
    pages_crawled = 0
    while dynamic_api_url and remaining_to_find:
        api_resp = crawler_util.fetch_dynamic_api(dynamic_api_url, cookie)
        time.sleep(constant.SLEEP_INTERVAL_AFTER_API_CALL_SECS)

        cur_metadata_dict, skipped_ids = dynamic_util.parse_metadata(api_resp)
        retry_metadata = {
            dynamic_id: item
            for dynamic_id, item in cur_metadata_dict.items()
            if dynamic_id in pending_ids
        }
        metadata_dict.update(retry_metadata)
        pending_ids.difference_update(retry_metadata)
        remaining_to_find.difference_update(cur_metadata_dict, skipped_ids)
        pages_crawled += 1
        dynamic_api_url = dynamic_util.build_next_dynamic_api_url(mid, api_resp)

    if pending_ids:
        print(
            f"Warning: {len(pending_ids)} pending dynamics remain for user {mid} "
            f"after checking {pages_crawled} page(s); they will be retained for retry",
            file=sys.stderr,
        )
    else:
        print(f"Resolved all pending dynamics for user {mid}.")
    return metadata_dict

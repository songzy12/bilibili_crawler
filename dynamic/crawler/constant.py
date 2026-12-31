from common.constant import (
    DEFAULT_VIDEO_QUALITY as DEFAULT_VIDEO_QUALITY,
    HEADERS_TEMPLATE as HEADERS_TEMPLATE,
    SLEEP_INTERVAL_AFTER_API_CALL_SECS as SLEEP_INTERVAL_AFTER_API_CALL_SECS,
    SLEEP_INTERVAL_AFTER_PICTURE_DOWNLOAD_SECS as SLEEP_INTERVAL_AFTER_PICTURE_DOWNLOAD_SECS,
    VIDEO_PLAYURL_API_ROOT as VIDEO_PLAYURL_API_ROOT,
    VIDEO_QUALITIES as VIDEO_QUALITIES,
    VIDEO_QUALITY as VIDEO_QUALITY,
    VIDEO_VIEW_API_ROOT as VIDEO_VIEW_API_ROOT,
)

DYNAMIC_API_ROOT = "https://api.bilibili.com/x/polymer/web-dynamic/v1/feed/space"
OPUS_DETAIL_API_ROOT = "https://api.bilibili.com/x/polymer/web-dynamic/v1/opus/detail"

SHORT_VIDEO_LIMIT_MINUTES = 20

# Total attempts per picture, including the initial request.
PICTURE_DOWNLOAD_MAX_ATTEMPTS = 3
# Initial retry delay; doubles after each failed attempt.
PICTURE_RETRY_BACKOFF_SECS = 2
# Minimum retry delay for HTTP 429; a longer Retry-After takes precedence.
PICTURE_RATE_LIMIT_RETRY_SECS = 60
# Skip the retry if its calculated delay exceeds this limit.
PICTURE_MAX_RETRY_DELAY_SECS = 300

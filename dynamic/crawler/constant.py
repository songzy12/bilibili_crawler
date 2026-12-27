DYNAMIC_API_ROOT = "https://api.bilibili.com/x/polymer/web-dynamic/v1/feed/space"
OPUS_DETAIL_API_ROOT = "https://api.bilibili.com/x/polymer/web-dynamic/v1/opus/detail"

VIDEO_VIEW_API_ROOT = "https://api.bilibili.com/x/web-interface/view"
VIDEO_PLAYURL_API_ROOT = "https://api.bilibili.com/x/player/playurl"
VIDEO_QUALITIES = {"720p": 64, "1080p": 80}
DEFAULT_VIDEO_QUALITY = "720p"
VIDEO_QUALITY = VIDEO_QUALITIES[DEFAULT_VIDEO_QUALITY]
SHORT_VIDEO_LIMIT_MINUTES = 20

# Pacing for API requests and picture/media downloads, respectively.
SLEEP_INTERVAL_AFTER_API_CALL_SECS = 3
SLEEP_INTERVAL_AFTER_PICTURE_DOWNLOAD_SECS = 5

# Total attempts per picture, including the initial request.
PICTURE_DOWNLOAD_MAX_ATTEMPTS = 3
# Initial retry delay; doubles after each failed attempt.
PICTURE_RETRY_BACKOFF_SECS = 2
# Minimum retry delay for HTTP 429; a longer Retry-After takes precedence.
PICTURE_RATE_LIMIT_RETRY_SECS = 60
# Skip the retry if its calculated delay exceeds this limit.
PICTURE_MAX_RETRY_DELAY_SECS = 300

HEADERS_TEMPLATE = {
    "User-Agent": "Mozilla/5.0 (X11; Ubuntu; Linux x86_64; rv:109.0) Gecko/20100101 Firefox/110.0",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1",
    "Cookie": "XXX",
}

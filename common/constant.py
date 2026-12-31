VIDEO_VIEW_API_ROOT = "https://api.bilibili.com/x/web-interface/view"
VIDEO_PLAYURL_API_ROOT = "https://api.bilibili.com/x/player/playurl"
VIDEO_QUALITIES = {"720p": 64, "1080p": 80}
DEFAULT_VIDEO_QUALITY = "720p"
VIDEO_QUALITY = VIDEO_QUALITIES[DEFAULT_VIDEO_QUALITY]

SLEEP_INTERVAL_AFTER_API_CALL_SECS = 3
SLEEP_INTERVAL_AFTER_PICTURE_DOWNLOAD_SECS = 5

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

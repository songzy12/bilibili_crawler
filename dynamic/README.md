<https://space.bilibili.com/34579852/dynamic>
<https://t.bilibili.com/1016739370268360729>

Post text is stored in a UTF-8 `description_<dynamic-id>.txt` file beside that
post's pictures, not in `picture_urls.json`. During picture downloads, missing
descriptions are fetched from the opus detail API and saved immediately,
including for previously downloaded pictures. Failed lookups are reported and
retried on the next run. Previously saved descriptions in metadata are migrated
to these text files. Unsupported text-node or paragraph types are reported
rather than saved as incomplete descriptions.

Picture downloads retry transient network failures and temporary HTTP errors up
to three attempts, with backoff. HTTP 429 retries wait at least one minute and
respect `Retry-After` up to five minutes; longer delays are recorded as
failures instead. This delay applies to that picture's retries, not other
requests. Other unsuccessful picture requests are skipped and appended
to `dynamic/<MID>/picture_failures.jsonl`, with a warning and per-user summary.
The history contains the dynamic ID, picture index, URL without credentials or
query parameters, and error type/status; it is not cleared after a later success.
Missing pictures are retried on later runs when their dynamics are in the selected
time range. HTTP 401/403 and filesystem errors still stop the crawl.

For live photos, the associated motion video is saved beside its still image,
with `.live.mp4` or `.live.mov` appended to the picture filename (or `.live.video`
when the URL has another extension). The files are separate, not a packaged
phone-compatible Live Photo. Previously downloaded posts are checked once;
failed checks or downloads are retried on the next run. Remove the post's
`description_<dynamic-id>.txt.live-checked` file to check it again.

`DYNAMIC_TYPE_AV` posts are always recorded: the cover is saved as
the picture and the title and post text as the description. With `--download-videos`,
the crawler requests a 720p video by default via the `view` and `playurl` APIs
and saves it as `video_<bvid>.mp4` beside them. It prints the original dynamic
link when a video download starts. Use `--video-quality=720p` or
`--video-quality=1080p` to choose the requested quality. If that quality is
unavailable as a combined stream,
the crawler requests separate DASH video and audio streams and combines them
without re-encoding. This requires `ffmpeg` on `PATH`; a missing executable
stops the crawl when a DASH download is needed. When no matching DASH stream is
available, new downloads use the lower-quality combined stream with a warning.
Existing video files are always skipped; delete a file manually to download it
again at another quality. Only videos in the selected time range are considered.
Add `--short-video-only` alongside `--download-videos` to download only videos
strictly shorter than 20 minutes. Videos with missing or unrecognized durations
are skipped with a warning. Covers and descriptions are still saved, metadata
and existing videos are retained, and pictures and live photos are unaffected.
To refresh missing cached durations, try `--force-rescan-metadata`.
Successful downloads are written atomically. DASH prefers H.264 when available; other
codecs may not play in every browser. Failed video downloads are retried on the next run.
Other video-like types are not handled.

## API URL

<https://api.bilibili.com/x/polymer/web-dynamic/v1/feed/space?host_mid=34579852>

## URL参数

| 参数名          | 类型 | 必要性 | 内容       | 备注                   |
| --------------- | ---- | ------ | ---------- | ---------------------- |
| offset          | num  | 非必要 | 分页偏移量 | 默认为空, 翻页时使用   |
| host_mid        | num  | 非必要 | UP主UID    | 仅新版, 如 `293793435` |
| timezone_offset | str  | 非必要 | `-480`     | 新版无                 |

## `data`

| 字段名          | 类型  | 内容                         | 备注                                               |
| --------------- | ----- | ---------------------------- | -------------------------------------------------- |
| has_more        | bool  | 是否有更多数据               |                                                    |
| items           | array | 数据数组                     |                                                    |
| offset          | str   | 偏移量                       | 等于`items`中最后一条记录的id<br/>获取下一页时使用 |
| update_baseline | str   | 更新基线                     | 等于`items`中第一条记录的id                        |
| update_num      | num   | 本次获取获取到了多少条新动态 | 在更新基线以上的动态条数                           |

## `data.items[n]`

| 字段名  | 类型 | 内容       | 备注                                           |
| ------- | ---- | ---------- | ---------------------------------------------- |
| basic   | obj  |            |                                                |
| id_str  | str  | 动态id     |                                                |
| modules | obj  | 动态信息   |                                                |
| type    | str  | 动态类型   | [动态类型](./dynamic_enum.md#动态类型)         |
| visible | bool | 是否显示   | `true`：正常显示<br/>`false`：折叠动态         |
| orig    | obj  | 原动态信息 | 仅动态类型为`DYNAMIC_TYPE_FORWARD`的情况下存在 | # 动态类型 |

### 动态类型

| 类型              | 说明     | 示例                                                            |
| ----------------- | -------- | --------------------------------------------------------------- |
| DYNAMIC_TYPE_DRAW | 带图动态 | [718384798557536290](https://t.bilibili.com/718384798557536290) |

## `data.items[n].modules.module_author`

| 字段名   | 类型 | 内容       | 备注                               |
| -------- | ---- | ---------- | ---------------------------------- |
| pub_time | str  | 更新时间   | `x分钟前`<br/>`x小时前`<br/>`昨天` |
| pub_ts   | num  | 更新时间戳 | UNIX 秒级时间戳                    |

## `data.items[n].modules.module_dynamic.desc`

| 字段 | 类型 | 内容           | 备注 |
| ---- | ---- | -------------- | ---- |
| text | str  | 动态的文字内容 |      |

## `data.items[n].modules.module_dynamic.major.draw.items[o]`

| 字段名 | 类型  | 内容     | 备注   |
| ------ | ----- | -------- | ------ |
| height | num   | 图片高度 |        |
| size   | num   | 图片大小 | 单位KB |
| src    | str   | 图片URL  |        |
| tags   | array |          |        |
| width  | num   | 图片宽度 |        |

## Reference

- <https://github.com/SocialSisterYi/bilibili-API-collect/blob/master/docs/dynamic/space.md>
- <https://github.com/SocialSisterYi/bilibili-API-collect/blob/master/docs/dynamic/all.md>
- <https://github.com/SocialSisterYi/bilibili-API-collect/blob/master/docs/dynamic/dynamic_enum.md>

## B站 爬虫

### 初始化

```
git clone --single-branch --branch main git@github.com:songzy12/bilibili-crawler.git
```

### 功能 1：爬取用户动态

根据用户 MID 爬取动态中的图片和视频封面，按发布时间分类保存；也可选择下载视频。程序处理带图动态和视频动态，筛选条件、增量扫描或内容暂不可用可能影响下载结果。

示例：https://space.bilibili.com/34579852/dynamic

运行：

将 `config_example/` 中的示例文件复制到 `config/`，然后填写：

1. `cookie.txt`：将浏览器开发者工具网络请求头中的 Cookie 粘贴为一行。不要提交或分享此文件。
2. `user_ids.txt`：每行填写一个用户 MID，可在用户主页 URL 中找到。可在 MID 后使用 `#` 添加用户备注；空行和以 `#` 开头的整行注释会被忽略。例如：

```
34579852 # 示例用户
12345678 # 另一位用户
# 这是整行注释
```

3. `dynamic_flags.txt`、`list_flags.txt`、`profile_flags.txt` 与 `webapp_flags.txt`：分别填写动态爬虫、合集爬虫、用户资料爬虫和浏览器网页应用的运行参数，每行一个参数，带值的参数使用 `--参数=值` 格式。例如：

```
--cookie-file=config/cookie.txt
--user-ids-file=config/user_ids.txt
--output-dir=~/Data/weibo
```

文件中的相对路径以当前工作目录为准。文件不会进行 shell 展开；`--output-dir` 支持 `~`。

未传入视频相关参数时，默认不下载视频；启用视频下载后，默认请求 720p，且不按时长筛选。示例 `dynamic_flags.txt` 则启用了视频下载、1080p 和短视频筛选，可按需修改。

在仓库根目录运行：

```
python -m dynamic.crawler @config/dynamic_flags.txt
```

也可使用 `./crawl_dynamic.sh`；浏览器网页应用使用 `./run_webapp.sh`（读取 `config/webapp_flags.txt`，可选 `--host`、`--port`）。仍可直接传入参数：

```
python -m dynamic.crawler --cookie-file config/cookie.txt --user-ids-file config/user_ids.txt
```

也可通过参数指定其他文件路径。每个用户的数据分别保存在 `output/dynamic/<MID>/` 下，媒体按动态发布时间保存至 `年/月/日_时分秒/` 目录，时间使用本地时区。

可通过 `--output-dir` 指定其他输出目录，例如：

```
python -m dynamic.crawler --cookie-file config/cookie.txt --user-ids-file config/user_ids.txt --output-dir ~/Data/weibo
```

此时数据保存在 `~/Data/weibo/dynamic/<MID>/` 下；不指定时仍使用 `output/`。

#### 时间范围

通过 `--time-range=1m` 仅下载运行开始前一个月内发布的动态（含边界），也可以指定其他正整数，例如 `--time-range=3m`。每个月按 30 天计算；默认值 `--time-range=all` 不限制时间范围。也可以在 `config/dynamic_flags.txt` 中设置。

该选项不会删除已有数据：范围外的已缓存动态和待重试记录会保留，之后选择 `all` 时仍可处理。

限定时间范围时，程序假设动态按发布时间倒序排列，且最多有一条置顶动态位于列表首位；遇到首条之后早于范围的动态时，处理完当前页面即停止翻页。如果排序或置顶不符合该假设，可能遗漏动态。

#### 增量扫描

无论 `all` 还是 `Nm`，默认都会在当前页没有尚未记录的元数据 ID，且没有待重试的解析失败动态时提前结束扫描；其他类型的动态不会计入。可用 `--force-rescan-metadata` 强制扫描选定范围内的全部元数据页面，但不会强制重新下载已有媒体文件。

加载每位用户的元数据时，程序会显示文件路径、已保存动态的日期范围和本次配置的爬取日期范围；时间使用本地时区并显示 UTC 偏移量。

#### 待重试动态

如果动态列表中带图或视频动态的必要信息暂不可用，程序会在标准错误输出中提示动态 ID，并将其记录在该用户目录的 `pending_dynamic_ids.json` 中。常规增量爬取不再为了查找旧待处理记录而延长扫描；这些记录仍会保留。可单独运行以下命令重试待处理动态：

```
python -m dynamic.retry_pending --cookie-file config/cookie.txt --user-ids-file config/user_ids.txt
```

重试工具会持续翻页，直到遇到所有待处理 ID 或到达动态列表末尾。只有在动态详情可用并成功解析时，记录才会从待处理列表中移除；无法解析或列表中未找到的记录会保留，供之后重试。该工具只恢复元数据；之后运行常规爬虫即可下载恢复动态中的图片。

如果动态列表接口报错，程序会显示接口返回的错误码和消息并停止，而不会将失败视为空列表。请根据错误信息检查 Cookie 是否有效或稍后重试；分享错误信息时不要附带 Cookie。若返回数据格式异常，程序也会明确报错。

#### 视频下载

启用视频下载后，默认请求 720p；可用 `--video-quality=720p` 或 `--video-quality=1080p` 选择画质。若合并音视频流不支持所选画质，会尝试 DASH 分离流，需要在 `PATH` 中安装 `ffmpeg` 进行无损合并。已有视频始终跳过；如需以其他画质重新下载，请先手动删除对应文件。`--time-range` 范围以外的视频不会处理。普通新下载仍可能因账号或视频限制获得较低画质。

使用 `--download-videos --short-video-only` 仅下载时长严格小于 20 分钟的视频（恰好 20 分钟也会跳过）。时长缺失或格式无法识别时会警告并跳过视频；封面和描述仍会保存。若已缓存的时长缺失，可尝试使用 `--force-rescan-metadata` 刷新元数据。此选项不删除已下载的视频，不影响图片或实况照片，也可写入 `config/dynamic_flags.txt`。不设置时不按时长筛选。

### 功能2：爬取指定合集

使用独立的 `lists` 爬虫下载合集内的视频和封面，不读取或修改 `user_ids.txt`，也不扫描用户动态：

```
./crawl_lists.sh
```

此脚本读取 `config/list_flags.txt`；可参考 `config_example/list_flags.txt`，每行填写一个 `--list=MID,合集ID`。也可直接传入参数：

```
python -m lists --cookie-file config/cookie.txt --list=481623535,7225190
```

例如，在 `https://space.bilibili.com/481623535/lists/7225190?type=season` 中，MID 为 `481623535`，合集 ID 为 `7225190`。可重复指定 `--list` 爬取多个合集；目前仅支持 `type=season`，不支持 `type=series`。也可使用 `--output-dir` 和 `--video-quality=720p` 或 `1080p`。数据保存在 `output/lists/<MID>/<合集ID>/<BV号>/`（或指定输出目录下）；多 P 视频分别保存。重复运行会重新获取合集成员，但跳过已有媒体，且不会删除已移出合集的文件。付费或受限视频仍需相应账号权限；下载失败会显示警告，下次运行可重试。DASH 视频合并同样需要 `ffmpeg`。

### 功能3：爬取用户资料

使用同一个用户 ID 文件和 Cookie，单独运行：

```
./crawl_profile.sh
```

此脚本读取 `config/profile_flags.txt`；可参考 `config_example/profile_flags.txt`。也可直接传入参数：

```
python -m users --cookie-file config/cookie.txt --user-ids-file config/user_ids.txt
```

可通过 `--output-dir` 指定输出目录。每个用户的资料保存到 `output/users/<MID>/profile.json`，包含用户名、头像 URL、本地头像文件名、简介和 UTC 获取时间；头像保存在同一目录下，名为 `avatar` 加图片扩展名（无法识别扩展名时为 `avatar.image`）。每次运行重新获取资料并下载头像；若头像格式改变，旧格式的文件会保留。重复的 MID 只处理一次。接口或下载错误会显示错误并停止，下载失败不会覆盖已保存的资料或头像；接口可能要求有效 Cookie 或限制访问。成功保存后会通知网页应用刷新。

### 本地浏览已爬取数据

```
python -m browser --output-dir output --port 8000
```

也可直接运行 `./run_webapp.sh`。启动后在浏览器访问 `http://127.0.0.1:8000`，支持按用户或指定合集筛选、按文本/日期/动态 ID 或 BV 号搜索、图片灯箱查看以及实况照片视频播放。合集视频与动态一同显示；作者名称优先使用用户备注，其次使用已爬取的用户名，否则显示 MID。可通过 `--user-ids-file` 指定用户备注文件（默认读取 `config/user_ids.txt`）。

网页应用将目录索引保存在输出目录的 `.browser_catalog.json`，首次建立需要扫描所有文件；之后启动会先显示已保存的索引，同时在后台刷新。页面显示索引更新时间和刷新状态，也可点击 “Refresh catalog” 手动刷新。爬虫成功完成后会通知运行中的网页应用刷新；网页应用还会每 60 秒在后台检查一次，因此外部修改可能暂时不会显示。扫描失败时保留上次成功的索引并显示错误；保存失败时显示最新扫描结果和错误提示，但重启后仍使用上次保存的索引。输出目录中的 `.browser_refresh` 是爬虫的刷新通知文件。

### 代码结构

`dynamic/crawler/`、`lists/` 和 `users/` 分别包含动态、合集和用户资料爬虫；`common/` 包含共享的下载和存储工具；
`browser/` 包含同时浏览动态和合集的网页应用及其模板。动态爬虫和浏览器通过 `dynamic/storage_util.py` 共用动态数据存储格式和路径。

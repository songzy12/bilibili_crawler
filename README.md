## B站 爬虫

### 初始化

```
git clone --single-branch --branch main git@github.com:songzy12/bilibili-crawler.git
```

### 功能1：给定用户 MID，爬取其动态下的所有图片，并发布日期保存至相应的文件夹内。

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

3. `crawler_flags.txt` 与 `webapp_flags.txt`：分别填写爬虫和浏览器网页应用的运行参数，每行一个参数，带值的参数使用 `--参数=值` 格式。例如：

```
--cookie-file=config/cookie.txt
--user-ids-file=config/user_ids.txt
--output-dir=~/Data/weibo
```

文件中的相对路径以当前工作目录为准。文件不会进行 shell 展开；`--output-dir` 支持 `~`。

在仓库根目录运行：

```
python -m dynamic.crawler @config/crawler_flags.txt
```

也可使用 `./run_crawler.sh`；浏览器网页应用使用 `./run_webapp.sh`（读取 `config/webapp_flags.txt`，可选 `--host`、`--port`）。仍可直接传入参数：

```
python -m dynamic.crawler --cookie-file config/cookie.txt --user-ids-file config/user_ids.txt
```

也可通过参数指定其他文件路径。每个用户的数据会分别保存在 `output/dynamic/<MID>/` 下。

可通过 `--output-dir` 指定其他输出目录，例如：

```
python -m dynamic.crawler --cookie-file config/cookie.txt --user-ids-file config/user_ids.txt --output-dir ~/Data/weibo
```

此时数据保存在 `~/Data/weibo/dynamic/<MID>/` 下；不指定时仍使用 `output/`。

通过 `--time-range=1m` 仅下载运行开始前一个月内发布的动态（含边界），也可以指定其他正整数，例如 `--time-range=3m`。每个月按 30 天计算；默认值 `--time-range=all` 保持原有行为。也可以在 `config/crawler_flags.txt` 中设置。该选项不会删除已有数据：范围外的已缓存动态和待重试记录会保留，之后选择 `all` 时仍可处理。限定时间范围时，程序假设动态按发布时间倒序排列，且最多有一条置顶动态位于列表首位；遇到首条之后早于范围的动态时，处理完当前页面即停止翻页。如果排序或置顶不符合该假设，可能遗漏动态。无论 `all` 还是 `Nm`，默认都会在当前页没有尚未记录的元数据 ID，且没有待重试的解析失败动态时提前结束增量扫描；其他类型的动态不会计入。可用 `--force-rescan-metadata` 强制扫描选定范围内的全部元数据页面，但不会强制重新下载已有媒体文件。

加载每位用户的元数据时，程序会显示文件路径、已保存动态的日期范围和本次配置的爬取日期范围；时间使用本地时区并显示 UTC 偏移量。

如果动态的图片详情暂不可用，程序会在标准错误输出中提示动态 ID，并将其记录在该用户目录的 `pending_dynamic_ids.json` 中。常规增量爬取不再为了查找旧待处理记录而延长扫描；这些记录仍会保留。可单独运行以下命令重试待处理动态：

```
python -m dynamic.retry_pending --cookie-file config/cookie.txt --user-ids-file config/user_ids.txt
```

重试工具会持续翻页，直到遇到所有待处理 ID 或到达动态列表末尾。只有在动态详情可用并成功解析时，记录才会从待处理列表中移除；无法解析或列表中未找到的记录会保留，供之后重试。该工具只恢复元数据；之后运行常规爬虫即可下载恢复动态中的图片。

如果动态列表接口报错，程序会显示接口返回的错误码和消息并停止，而不会将失败视为空列表。请根据错误信息检查 Cookie 是否有效或稍后重试；分享错误信息时不要附带 Cookie。若返回数据格式异常，程序也会明确报错。

视频下载默认请求 720p；可用 `--video-quality=720p` 或 `--video-quality=1080p` 选择画质。若合并音视频流不支持所选画质，会尝试 DASH 分离流，需要在 `PATH` 中安装 `ffmpeg` 进行无损合并。已有视频始终跳过；如需以其他画质重新下载，请先手动删除对应文件。`--time-range` 范围以外的视频不会处理。普通新下载仍可能因账号或视频限制获得较低画质。

使用 `--download-videos --short-video-only` 仅下载时长严格小于 20 分钟的视频（恰好 20 分钟也会跳过）。时长缺失或格式无法识别时会警告并跳过视频；封面和描述仍会保存。若已缓存的时长缺失，可尝试使用 `--force-rescan-metadata` 刷新元数据。此选项不删除已下载的视频，不影响图片或实况照片，也可写入 `config/crawler_flags.txt`。不设置时不按时长筛选。

### 本地浏览已爬取数据

```
python -m browser --output-dir output --port 8000
```

也可直接运行 `./run_webapp.sh`。启动后在浏览器访问 `http://127.0.0.1:8000`，支持按用户筛选、按文本/日期/动态 ID 搜索、图片灯箱查看以及实况照片视频播放。可通过 `--user-ids-file` 指定用户备注文件（默认读取 `config/user_ids.txt`）。

网页应用将目录索引保存在输出目录的 `.browser_catalog.json`，首次建立需要扫描所有文件；之后启动会先显示已保存的索引，同时在后台刷新。页面显示索引更新时间和刷新状态，也可点击 “Refresh catalog” 手动刷新。爬虫成功完成后会通知运行中的网页应用刷新；网页应用还会每 60 秒在后台检查一次，因此外部修改可能暂时不会显示。扫描失败时保留上次成功的索引并显示错误；保存失败时显示最新扫描结果和错误提示，但重启后仍使用上次保存的索引。输出目录中的 `.browser_refresh` 是爬虫的刷新通知文件。

### 代码结构

`dynamic/crawler/` 包含动态爬虫代码，`common/` 包含共享下载和存储工具；
`browser/` 包含本地浏览器及其模板。动态爬虫和浏览器通过 `dynamic/storage_util.py` 共用动态数据存储格式和路径。

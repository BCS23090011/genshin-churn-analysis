# YT_Official.py — 完整解释

## 这个脚本做什么？

用 YouTube Data API v3 抓取 Genshin Impact 官方 YouTube 频道的视频数据，包括每个视频的基本信息和部分评论样本，按月保存成 CSV 文件。

**一句话总结：** 官方渠道抓取，用 Google 官方 API，合法稳定，但有每日配额限制。

---

## 技术选型：为什么用 YouTube Data API？

| 方式 | 优点 | 缺点 |
|---|---|---|
| YouTube Data API（本脚本） | 官方支持、稳定、不会被封 | 每日有配额限制（10,000 units/day） |
| yt-dlp（Community.py） | 无配额限制 | 非官方，随时可能失效 |
| Selenium | 可抓渲染内容 | 速度慢，需要浏览器 |

官方频道视频数量有限，用 API 最合适。社区视频量大，才改用 yt-dlp。

---

## 数据流向

```
YouTube Data API v3
  ├── search().list()        → 找出某时间段的视频列表
  ├── videos().list()        → 获取每个视频的详细数据
  └── commentThreads().list() → 获取视频评论样本
        ↓
  按月保存 CSV
  Genshin_Official_Video_2024_07.csv
  Genshin_Official_Video_2024_08.csv
  ... 到 2026_02
```

---

## 核心函数逐一解释

### get_iso_range_for_month() — 计算月份时间范围
```python
def get_iso_range_for_month(year, month):
    s_date = f"{year}-{month:02d}-01T00:00:00Z"
    last_day = calendar.monthrange(year, month)[1]  # 自动算这个月有几天
    e_date = f"{year}-{month:02d}-{last_day}T23:59:59Z"
    return s_date, e_date
```
YouTube API 的时间参数需要 ISO 8601 格式（`2024-07-01T00:00:00Z`）。`calendar.monthrange()` 自动处理不同月份天数差异（28/29/30/31天）。

---

### refine_metadata() — 处理时长和时区
```python
def refine_metadata(iso_duration, iso_date_str):
    # PT4M20S → 4mins 20s
    duration_pattern = re.compile(r'P(?:T(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?(?:(?P<seconds>\d+)S)?)?')
    
    # UTC → UTC+8（马来西亚时间）
    utc_dt = datetime.strptime(iso_date_str, '%Y-%m-%dT%H:%M:%SZ')
    local_dt = utc_dt + timedelta(hours=8)
```
YouTube API 返回的时长格式是 ISO 8601 Duration（`PT4M20S`），需要 regex 解析成人类可读格式。时区从 UTC 转成 UTC+8（马来西亚/新加坡时间）。

---

### get_video_comments() — 评论抽样
```python
def get_video_comments(video_id, total_comment_count):
    target_count = max(20, int(total_comment_count * 0.1))  # 取总数的10%，但至少20条
    
    while request and len(comments) < target_count:
        response = request.execute()
        # ... 翻页抓取 ...
        request = youtube.commentThreads().list_next(request, response)  # 翻下一页
```
**为什么抽 10%？**
不是每个视频都需要全部评论。10% 是一个平衡点：样本量够做分析，又不会用光 API 配额。`list_next()` 是 Google API 的标准翻页方式。

---

### scrape_month_data() — 主抓取逻辑
```python
search_res = youtube.search().list(
    part="snippet",
    channelId=CHANNEL_ID,       # 只抓官方频道
    publishedAfter=start_iso,   # 月份开始
    publishedBefore=end_iso,    # 月份结束
    maxResults=50,              # API单次最多返回50
    type="video",
    order="date",
    pageToken=next_page_token   # 翻页token
).execute()
```

**两步请求：**
1. `search().list()` → 找到视频 ID 列表（只有基本信息）
2. `videos().list()` → 用 ID 获取详细数据（点赞数、时长、评论数）

为什么要两步？因为 search API 不返回统计数据，需要单独调用 videos API 才能拿到。

---

## API 配额管理

```python
time.sleep(1)  # 每月处理完休息1秒
```

YouTube API 的配额单位（units）：
- `search().list()` = 100 units/次
- `videos().list()` = 1 unit/次
- `commentThreads().list()` = 1 unit/次
- 每日免费配额 = 10,000 units

**每月大概消耗：** 约 10–20 个视频 × (100 + 1 + 翻页) ≈ 1,500–2,500 units。20 个月的数据需要约 30,000–50,000 units，需要分多天跑或申请配额提升。

---

## 主循环逻辑

```python
curr_year, curr_month = START_YEAR, START_MONTH  # 2024, 7

while (curr_year < END_YEAR) or (curr_year == END_YEAR and curr_month <= END_MONTH):
    # 处理当月
    month_data = scrape_month_data(s_date, e_date)
    
    # 按月保存
    filename = f'Genshin_Official_Video_{curr_year}_{curr_month:02d}.csv'
    
    # 时间递增（自动跨年）
    curr_month += 1
    if curr_month > 12:
        curr_month = 1
        curr_year += 1
```
按月处理 + 按月保存，原因是：如果中途出错或配额用完，已保存的月份不会丢失，下次可以从断点继续。

---

## 输出格式

```
title | publish_date_MYT | duration | likes | total_comments | sampled_comments
```

`sampled_comments` 把多条评论用 `" | "` 分隔合并成一列，方便 CSV 格式存储。

---

## 面试问答

**Q: YouTube Data API 和直接爬网页有什么区别？**
> API 是 Google 官方提供的数据接口，稳定可靠，返回结构化 JSON，不会因为网页布局变化而失效。直接爬网页（Selenium/requests）需要解析 HTML，随时可能因为 Google 更新 UI 而失效。代价是 API 有每日配额限制，大规模爬取需要申请提升或付费。

**Q: 为什么评论只抽取 10%？**
> 三个原因：一是 API 配额限制，全量抓取会很快耗尽；二是 10% 对于情感分析和主题分析已经足够，评论的主要观点通常在前几百条就已经饱和；三是节省存储和处理时间。统计学上，这叫随机抽样，只要样本量够（>30），就能代表总体分布。

**Q: 这个脚本有什么局限？**
> 主要有两个：一是只能抓取官方频道的视频，无法抓取玩家自制内容（那是 Community.py 的工作）；二是 API 配额限制使得数据收集需要分多天进行，不能一次性完成。另外评论只保存了顶层评论，没有抓取回复（sub-comments）。

---

## 文件关系
```
YouTube Data API v3
        ↓
  YT_Official.py（官方频道视频 + 评论）
        ↓
  Genshin_Official_Video_YYYY_MM.csv（多个月份文件）
        ↓
  整合后供 community_analysis_v2.py 使用
```

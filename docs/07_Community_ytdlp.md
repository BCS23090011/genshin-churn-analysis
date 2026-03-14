# Community.py — 完整解释

## 这个脚本做什么？

用 yt-dlp 按日期搜索 YouTube 上关于 Genshin Impact 的**社区视频**（非官方频道），抓取每天的视频列表和互动数据（播放量、点赞数、评论数），按月保存 CSV。

**一句话总结：** 抓全平台玩家内容，而不只是官方频道，了解玩家社区的声音。

---

## 和 YT_Official.py 的关键区别

| 维度 | YT_Official.py | Community.py |
|---|---|---|
| 抓取对象 | 官方频道视频 | 全平台搜索结果 |
| 工具 | YouTube Data API v3 | yt-dlp（第三方工具） |
| 配额限制 | 有（10,000 units/天） | 无 |
| 搜索范围 | 指定 Channel ID | 关键词搜索 |
| 每次调用 | 按月时间范围 | 按天搜索 |
| 稳定性 | 高（官方） | 中（非官方，可能失效） |

---

## 数据流向

```
yt-dlp 搜索 YouTube
  关键词: "genshin impact after:2026-01-01 before:2026-01-02"
        ↓
  按日期循环抓取（start_date → end_date）
        ↓
  按月保存 CSV（自动检测新月份创建新文件）
  Genshin_YT_Detailed_2026_01.csv
  Genshin_YT_Detailed_2026_02.csv
```

---

## 核心函数：scrape_youtube_daily_detailed()

```python
def scrape_youtube_daily_detailed(target_date_str, max_results=200):
    search_query = f"genshin impact after:{target_date_str} before:{next_day_str}"
    
    ydl_opts = {
        'quiet': True,
        'extract_flat': False,  # ← 关键！必须进入视频页才能拿到点赞/评论数
        'skip_download': True,  # 只要元数据，不下载视频
        'ignoreerrors': True,
    }
    
    search_url = f"ytsearch{max_results}:{search_query}"  # ytsearch200 = 搜索前200个
```

**`extract_flat: False` 的代价：**
- `True`（极速模式）：只返回标题、ID，不进入视频页，速度快但没有点赞/评论数
- `False`（详细模式）：每个视频都进入页面抓取完整数据，速度慢但数据完整

因为需要点赞数和评论数做互动分析，所以必须用 `False`。

---

## 日期搜索语法

```python
search_query = f"genshin impact after:{target_date_str} before:{next_day_str}"
# 例如：genshin impact after:2026-01-15 before:2026-01-16
```

YouTube 搜索支持 `after:` 和 `before:` 的日期过滤语法，这样可以精准锁定某一天发布的视频。

---

## 智能文件管理（按月自动切换）

```python
month_suffix = current_date.strftime('%Y_%m')  # 2026_01, 2026_02...
filename = f"Genshin_YT_Detailed_{month_suffix}.csv"

file_exists = os.path.isfile(filename)

with open(filename, 'a', encoding='utf-8-sig', newline='') as f:  # 追加模式
    writer = csv.DictWriter(f, fieldnames=headers)
    if not file_exists:
        writer.writeheader()  # 只在新文件时写表头
        print(f"✨ 创建新月份文件: {filename}")
    writer.writerows(daily_data)
```

**设计亮点：**
- 用 `'a'`（追加）而不是 `'w'`（覆盖），同一个月的多天数据累积到同一个文件
- `os.path.isfile()` 检查文件是否存在，只在新文件时写表头，防止重复表头
- 月份自动切换：1月的数据存 `_2026_01.csv`，2月自动创建 `_2026_02.csv`

---

## 错误处理设计

```python
ydl_opts = {
    'ignoreerrors': True,  # 某个视频失败，继续下一个
    'no_warnings': True,
}

try:
    info = ydl.extract_info(search_url, download=False)
except Exception as e:
    print(f"  ❌ {target_date_str} 失败: {e}")
    # 返回空列表，主循环继续下一天
```

**为什么 `ignoreerrors=True` 很重要？**
yt-dlp 搜索 200 个视频，其中某些视频可能已删除、私有、或地区限制。如果不设这个选项，一个视频失败就会中断整批抓取。设为 True 后，失败的视频跳过，其他的照常收集。

---

## 防封机制

```python
time.sleep(5)  # 每天处理完休息5秒
```

yt-dlp 不是 API，是模拟浏览器行为。频繁请求可能被 YouTube 识别为爬虫并临时封 IP。每天休息 5 秒是最基本的防封措施，实际上如果大规模抓取，应该用代理或更长的间隔。

---

## 输出数据字段

```python
data = {
    '日期': target_date_str,
    '标题': entry.get('title'),
    '作者': entry.get('uploader'),
    '时长(秒)': entry.get('duration'),
    '播放量': entry.get('view_count'),
    '点赞数': entry.get('like_count', 0),
    '评论数': entry.get('comment_count', 0),
    'ID': entry.get('id'),
}
```
注意：没有 URL 列（代码注释里有 `# ❌ URL 已删除`），原因是 URL 在 `community_analysis_v2.py` 里不需要，去掉可以减小文件大小。

---

## 主循环逻辑

```python
start_date = datetime(2026, 1, 1)
end_date   = datetime(2026, 2, 20)
current_date = start_date

while current_date <= end_date:
    date_str = current_date.strftime("%Y-%m-%d")
    daily_data = scrape_youtube_daily_detailed(date_str, max_results=300)
    # 保存到对应月份文件...
    current_date += timedelta(days=1)  # 日期+1天
    time.sleep(5)
```

每次循环处理一天，`timedelta(days=1)` 是 Python 标准的日期递增方式。

---

## 面试问答

**Q: yt-dlp 是什么，和 youtube-dl 有什么区别？**
> yt-dlp 是 youtube-dl 的 fork（分支版本），修复了很多 youtube-dl 的 bug，更新更积极。它本质上是一个命令行工具，可以从 YouTube 下载视频，但也可以只提取元数据（`skip_download=True`），非常适合爬取视频信息。

**Q: `extract_flat` 设为 False 有什么性能代价？**
> 每个视频都需要单独发一个 HTTP 请求进入视频页面。如果搜索 300 个结果，就需要 300 次请求，每次大约 1–2 秒，一天的数据就需要 5–10 分钟。相比 API 方式更慢，但不受配额限制。在 50 天的数据范围内，总时间大约 4–8 小时。

**Q: 这个方法抓到的数据可信吗？**
> yt-dlp 是社区维护的工具，其准确性依赖于 YouTube 页面的结构。点赞数有时候 YouTube 会隐藏（显示为 0），所以部分视频的 `like_count` 可能不准。评论数通常是可靠的，因为它显示在页面上。使用前需要检查数据质量。

---

## 文件关系
```
yt-dlp + YouTube 搜索
        ↓
  Community.py（社区视频互动数据）
        ↓
  Genshin_YT_Detailed_YYYY_MM.csv
        ↓
  整合后供 community_analysis_v2.py 使用
```

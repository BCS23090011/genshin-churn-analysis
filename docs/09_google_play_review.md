# google_play_review.py — 完整解释

## 这个脚本做什么？

用 `google-play-scraper` 库抓取 Google Play 上 Genshin Impact 的玩家评论，支持多语言（英文、简体中文、繁体中文）和多地区（美国、英国、新加坡、马来西亚、台湾、香港），去重后保存成 CSV。

**一句话总结：** 抓取 Google Play 上玩家给的一星到五星评论，用评分直接衡量玩家满意度。

---

## 为什么 Google Play 评论特别有价值？

Google Play 评论有**明确的星级评分**（1–5星），这是其他平台没有的。Bilibili 和 YouTube 的评论是中性文本，需要 NLP 才能判断正负面。Google Play 评分可以直接作为量化的满意度指标，在 `community_analysis_v2.py` 里直接用 `score <= 2` 标记为负面信号，不需要任何文本处理。

---

## 数据流向

```
Google Play（com.miHoYo.GenshinImpact）
  × 6 个地区 (us, gb, sg, my, tw, hk)
  × 3 种语言 (en, zh-CN, zh-TW)
        ↓
  翻页抓取，日期过滤（2024/7 → 2026/2）
  去重（seen_review_ids）
        ↓
  Genshin_reviews_multi_lang.csv
```

---

## 核心库：google-play-scraper

```python
from google_play_scraper import Sort, reviews

result, continuation_token = reviews(
    app_package_name,       # 'com.miHoYo.GenshinImpact'
    lang=lang,              # 'en', 'zh-CN', 'zh-TW'
    country=country,        # 'us', 'my', 'sg'...
    sort=Sort.NEWEST,       # 从最新排列
    count=100,              # 每次抓100条
    continuation_token=continuation_token  # 翻页token
)
```

`continuation_token` 是翻页的关键：第一次调用返回 token，下次调用传入 token，就能继续上次的位置继续翻页，直到 token 为 `None`（没有更多了）。

---

## 多地区 × 多语言的嵌套循环

```python
target_langs    = ['en', 'zh-CN', 'zh-TW']
target_countries = ['us', 'gb', 'sg', 'my', 'tw', 'hk']

for country in target_countries:
    for lang in target_langs:
        # 对每个组合独立翻页抓取
```

**为什么要多地区多语言？**
- 不同地区的 Google Play 页面会显示不同的评论（地区化内容）
- 马来西亚玩家（`my`）可能写中文或英文，新加坡（`sg`）也是双语
- 涵盖多个地区确保不遗漏主要玩家群体

**6 × 3 = 18 种组合**，每种组合分别翻页，然后去重合并。

---

## 日期过滤逻辑

```python
for rev in result:
    rev_date = rev['at']  # datetime 对象
    
    if start_date <= rev_date <= end_date:  # 只保留目标时间段
        # 保存这条评论

if oldest_in_batch < start_date:  # 如果这批最旧的已经早于目标开始日期
    break  # 停止翻页（更早的数据不需要了）
```

**两层过滤：**
1. 逐条过滤：只保存在 2024/7/1 到 2026/2/28 之间的评论
2. 批次终止：当这批数据中最旧的评论已经早于开始日期，停止翻页（再翻下去全是更早的数据，浪费时间）

---

## 去重机制

```python
seen_review_ids = set()  # 用 set 存储已见过的评论 ID

if rev_id not in seen_review_ids:
    seen_review_ids.add(rev_id)
    collected_reviews.append(...)
```

**为什么需要去重？**
18 种地区/语言组合可能抓到同一条评论（比如一个马来西亚用户用英文写的评论，可能在 `my+en` 和 `sg+en` 两个组合里都出现）。用 `set` 存储已见过的 `reviewId`，O(1) 时间复杂度检查是否重复。

---

## 输出数据字段

```python
{
    'reviewId':              rev_id,        # 唯一ID
    'region':                country.upper(),
    'language':              lang,
    'userName':              rev['userName'],
    'score':                 rev['score'],   # 1-5 星
    'at':                    rev_date,       # 评论日期
    'content':               rev['content'], # 评论文本
    'thumbsUpCount':         rev['thumbsUpCount'],
    'reviewCreatedVersion':  rev.get('reviewCreatedVersion', 'Unknown')
}
```

`reviewCreatedVersion` 是评论者当时使用的 app 版本，可以用来对应游戏版本更新和评分变化的关系。

---

## 礼貌等待

```python
time.sleep(1.5)  # 每批次之间等待1.5秒
```
google-play-scraper 本质上是向 Google 服务器发请求，频繁请求可能被限速或封 IP，适当延迟是必要的。

---

## 和其他平台的对比

| 维度 | Google Play | Bilibili | YouTube/Hoyolab |
|---|---|---|---|
| 有评分 | ✅ 1–5星 | ❌ | ❌ |
| 语言 | 多语言 | 主要中文 | 英文为主 |
| 用户群 | 手机用户 | 中国用户 | 全球 |
| 去重需求 | 高（多地区重复） | 低 | 低 |
| 数量 | 大 | 中 | 中 |

---

## 面试问答

**Q: 为什么 Google Play 评论可以直接用评分做分析，而其他平台不行？**
> Google Play 评论自带 1–5 星的明确量化评分，代表用户的整体满意度。其他平台（Bilibili、YouTube、Hoyolab）只有文本评论，需要做情感分析（Sentiment Analysis）才能判断正负面，这需要额外的 NLP 模型，且准确率不能保证。有了星级评分，直接用 `score <= 2` 就能定义负面评论，简单可靠。

**Q: `continuation_token` 是什么原理？**
> 翻页机制的设计模式叫 cursor pagination（游标分页）。服务器在每次响应里返回一个"游标"（token），代表"当前位置"。下次请求带上这个 token，服务器就知道从哪里继续返回。相比 `page=1, page=2` 的传统分页，游标分页在数据动态更新的场景下更准确，因为页码会因新内容插入而错位，游标不会。

**Q: 用 Python set 去重的时间复杂度是多少，为什么选 set？**
> Python set 的 `in` 操作是 O(1) 平均时间复杂度（基于哈希表实现）。如果用 list，`in` 是 O(n)，在数万条评论里每次都要遍历整个列表会很慢。我们有 18 种组合 × 每组几百到几千条 = 可能几万条数据，用 set 才能保证性能。

**Q: 多地区抓取有没有什么道德/法律问题？**
> google-play-scraper 抓的是 Google Play 的公开评论，用户在发布评论时本身是公开的。这属于合法的公开数据收集，类似于手动去网站上看评论。但大规模自动化抓取可能违反 Google 的服务条款，实际使用时需要注意限制请求频率，并仅用于研究目的。

---

## 文件关系
```
Google Play（com.miHoYo.GenshinImpact）
        ↓
  google_play_review.py（多语言多地区评论 + 星级评分）
        ↓
  Genshin_reviews_multi_lang.csv
        ↓
  community_analysis_v2.py 中直接用 score 做 churn signal
```

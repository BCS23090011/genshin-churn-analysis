# Bilibili_Video_Scraping.py — 完整解释

## 这个脚本做什么？

用 Bilibili 的公开 API（WBI 签名版）搜索关键词"原神"，抓取每天发布的视频信息（标题、作者、播放量、点赞、评论数等），按月保存 CSV。

**一句话总结：** 用 requests 直接调 B站 API，抓取原神相关视频的元数据，分析玩家社区的讨论量和热度趋势。

---

## 和 selenium_B.py 的区别

| 维度 | Bilibili_Video_Scraping.py（本脚本） | selenium_B.py |
|---|---|---|
| 抓取对象 | 全站视频搜索结果（用户投稿） | 官方账号动态 + 评论内容 |
| 工具 | requests（HTTP 请求） | Selenium（控制浏览器） |
| 速度 | 快 | 慢 |
| 需要登录 | 需要 Cookie | 需要扫码登录 |
| 数据内容 | 视频元数据（量化） | 动态帖子 + 完整评论文本 |

---

## 最难的部分：WBI 签名算法

B站在 2023 年引入了 WBI 签名机制，所有搜索 API 请求必须带上签名才能返回数据，否则会被拦截。

```python
def get_mixin_key(orig: str):
    mixinKeyEncTab = [46, 47, 18, 2, 53, 8, 23, 32, 15, 50, ...]  # 固定的乱序表
    return reduce(lambda s, i: s + orig[i], mixinKeyEncTab, '')[:32]

def enc_wbi(params: dict, img_key: str, sub_key: str):
    mixin_key = get_mixin_key(img_key + sub_key)
    params['wts'] = round(time.time())          # 当前时间戳
    params = dict(sorted(params.items()))       # 按 key 排序
    query = urllib.parse.urlencode(params)
    query = query.replace('+', '%20').replace('*', '%2A').replace('%7E', '~')
    w_rid = hashlib.md5((query + mixin_key).encode()).hexdigest()  # MD5 签名
    params['w_rid'] = w_rid
    return params
```

**签名流程（白板讲解）：**
1. 从 B站 nav API 获取两个动态密钥（`img_key` 和 `sub_key`，每天会变）
2. 用固定的乱序表对密钥进行混淆，生成 `mixin_key`
3. 把所有请求参数按字母排序，加上当前时间戳
4. 用 URL encoding 处理特殊字符
5. 把参数字符串 + mixin_key 做 MD5 哈希，得到 `w_rid`
6. 把 `w_rid` 和 `wts` 加进请求参数

**为什么要这么复杂？**
B站用这个机制来区分正常用户请求和爬虫请求。密钥每天更新（动态从 nav API 获取），乱序表是固定的（但经过逆向工程），MD5 保证参数不被篡改。

---

## 获取 WBI 密钥

```python
def get_wbi_keys(headers):
    resp = requests.get('https://api.bilibili.com/x/web-interface/nav', headers=headers)
    json_content = resp.json()
    wbi_img = json_content['data']['wbi_img']
    img_key = wbi_img['img_url'].split('/')[-1].split('.')[0]  # 从图片URL提取key
    sub_key = wbi_img['sub_url'].split('/')[-1].split('.')[0]
    return img_key, sub_key
```

密钥藏在 nav API 返回的图片 URL 里。URL 格式是 `https://i0.hdslb.com/bfs/wbi/XXXXXXXX.png`，取文件名去掉扩展名就是密钥。

---

## 核心抓取函数：crawl_one_day()

```python
def crawl_one_day(date_obj, img_key, sub_key, csv_writer, headers):
    start_ts = int(date_obj.timestamp())         # 当天 00:00:00 的 Unix 时间戳
    end_ts = int((date_obj + timedelta(days=1)).timestamp()) - 1  # 当天 23:59:59
    
    for page in range(1, 100):  # 最多翻100页
        params = {
            'search_type': 'video',
            'keyword': '原神',
            'order': 'pubdate',             # 按发布日期排序
            'pubtime_begin_s': str(start_ts),
            'pubtime_end_s': str(end_ts),
            'page': str(page),
            'page_size': '42',              # 每页42条
        }
        signed_params = enc_wbi(params, img_key, sub_key)  # 签名
        response = requests.get('https://api.bilibili.com/x/web-interface/wbi/search/type', 
                                params=signed_params, headers=headers)
```

**为什么用 Unix 时间戳？**
B站 API 的时间过滤用的是 Unix 时间戳（从 1970-01-01 起的秒数），不是人类日期格式。Python 的 `datetime.timestamp()` 自动转换。

**翻页逻辑：**
每页返回 42 条，B站搜索结果一天可能有几百条甚至上千条原神相关视频，所以最多翻 100 页。如果某页返回空，说明当天数据已经全部抓完，`break` 退出。

---

## 数据清洗

```python
'标题': index.get('title', '').replace('<em class="keyword">', '').replace('</em>', ''),
```
B站 API 返回的标题里，搜索关键词（"原神"）会被 `<em class="keyword">` 标签包裹，用于网页显示时高亮。爬取时需要去掉这些 HTML 标签，否则标题会包含 HTML 代码。

---

## Cookie 的作用

```python
headers = {
    'Cookie': "buvid3=...; SESSDATA=...; bili_jct=...",
    'User-Agent': 'Mozilla/5.0...'
}
```

**为什么需要 Cookie？**
B站的搜索 API 对未登录用户有更严格的限制（返回结果更少、更容易被封）。使用已登录用户的 Cookie 可以让请求看起来像正常用户行为。

**Cookie 会过期！**
注释里说"一个一个月抓，避免 Cookie 过期"，是因为 B站的 SESSDATA 通常有效期几个月，长时间不更新会失效。分月抓取可以定期更新 Cookie。

---

## 按月管理

```python
def run_monthly_crawl(year, month):
    filename = f'原神数据_{year}_{month:02d}.csv'  # 中文文件名
    days_in_month = calendar.monthrange(year, month)[1]  # 这月有几天
    
    for day in range(1, days_in_month + 1):
        current_date = datetime.datetime(year, month, day)
        crawl_one_day(current_date, ...)
        time.sleep(2)  # 每天之间休息2秒
```

每月一个文件，按天循环，每天完成后休息 2 秒防封。

---

## 防封设计总结

| 机制 | 位置 | 目的 |
|---|---|---|
| `time.sleep(0.5)` | 翻页之间 | 避免同一天内请求太快 |
| `time.sleep(2)` | 每天之间 | 避免连续多天请求太快 |
| `time.sleep(5)` | 每月之间 | 月份切换时的长休息 |
| Cookie 登录 | headers | 模拟正常用户，降低被检测概率 |
| WBI 签名 | enc_wbi() | 满足 B站 API 的安全要求 |

---

## 面试问答

**Q: 什么是 WBI 签名，为什么 B站需要它？**
> WBI 是 B站的反爬虫机制。它要求每个 API 请求都带上一个基于时间戳和动态密钥生成的 MD5 签名。由于密钥每天更新，无法提前计算，请求者必须先调用另一个 API 获取当天的密钥，再用固定算法生成签名。这大大增加了自动爬取的难度，因为需要先完整实现这套算法。

**Q: Unix 时间戳是什么？**
> Unix 时间戳是从 1970 年 1 月 1 日 00:00:00 UTC 到某个时刻的秒数。是计算机系统中最通用的时间表示方式，与时区无关，便于计算时间差。Python 用 `datetime.timestamp()` 转换，`datetime.fromtimestamp()` 反向转换。

**Q: 你为什么一个月一个月分开抓，而不是直接设定大时间范围一次抓完？**
> 三个原因：一是 Cookie 有效期限制，分月抓取可以定期更新；二是容错性，如果某个月中途出错，已完成的月份数据不受影响；三是可以监控进度，每月完成后可以检查数据质量再继续。

**Q: 这个脚本只抓了元数据，没有评论内容，为什么？**
> 这个脚本的目的是宏观分析——了解每天原神相关内容的数量、热度趋势（播放量、点赞、评论数变化）。评论的文本内容由 selenium_B.py 负责，专门针对官方账号的动态评论做深度分析。两个脚本分工不同，避免单个脚本过于复杂。

---

## 文件关系
```
B站搜索 API（WBI 签名）
        ↓
  Bilibili_Video_Scraping.py（全站视频元数据）
        ↓
  原神数据_YYYY_MM.csv（每月一个文件）
        ↓
  整合后供 community_analysis_v2.py 使用
```

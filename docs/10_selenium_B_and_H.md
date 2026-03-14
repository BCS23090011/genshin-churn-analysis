# selenium_B.py & selenium_H.py — 完整解释

## 这两个脚本做什么？

两个脚本都用 Selenium 控制真实浏览器来抓取**官方账号的帖子和评论文本**。

| 脚本 | 平台 | 目标 |
|---|---|---|
| `selenium_B.py` | Bilibili | 原神官方账号动态（帖子）+ 评论内容 |
| `selenium_H.py` | Hoyolab | 原神官方资讯页帖子 + 评论内容 |

**一句话总结：** 这两个网站的评论渲染在浏览器里（JavaScript 动态加载），普通 requests 抓不到，必须用 Selenium 控制真实浏览器才能读取。

---

## 为什么必须用 Selenium？

| 方式 | Bilibili 动态 | Hoyolab 帖子 |
|---|---|---|
| requests + BeautifulSoup | ❌ 评论用 Shadow DOM 渲染 | ❌ 内容用 JS 动态加载 |
| Selenium | ✅ 完整渲染 | ✅ 完整渲染 |

**Shadow DOM** 是现代网页开发中的封装技术，把组件的 HTML 结构隐藏在独立的 DOM 树里，普通的 `document.querySelector()` 找不到这些元素。Bilibili 的评论组件（`<bili-comments>`）就用了 Shadow DOM。

---

## selenium_B.py — Bilibili 官方动态爬虫

### 总体流程

```
1. 启动 Chrome（反检测配置）
2. 打开 Bilibili 官方账号动态页
3. 等待用户手动扫码登录（20秒）
4. 自动向下滚动，加载历史动态直到目标日期
5. 解析每条动态的基本信息
6. 进入评论区，翻页抓取评论
7. 保存 JSON
```

### 反检测浏览器配置

```python
options = webdriver.ChromeOptions()
options.add_argument("--user-agent=Mozilla/5.0...")  # 伪装成普通浏览器
options.add_argument("--disable-blink-features=AutomationControlled")  # 隐藏自动化标志
options.add_experimental_option("excludeSwitches", ["enable-automation"])
```

**为什么要这样配置？**
Selenium 默认会在浏览器里设置 `navigator.webdriver = true` 标志，网站可以检测到这是自动化程序并拒绝访问。这些配置尽量隐藏自动化痕迹，让请求看起来像普通用户。

### 滚动加载历史动态

```python
stop_signals = ["2025年10月", "2025-10", "2025年9月", "2025-09"]

for scroll_count in range(max_scrolls):
    self.driver.execute_script("window.scrollBy(0, 2000)")
    time.sleep(2)
    
    time_elements = self.driver.find_elements(By.CSS_SELECTOR, ".bili-dyn-time")
    last_date = time_elements[-1].text.strip()
    
    for signal in stop_signals:
        if signal in last_date:
            target_found = True
            break
```

Bilibili 动态页是无限滚动加载（Infinite Scroll）的设计——滚到底部时自动加载更多历史内容。脚本持续向下滚动，同时检查最后一条动态的日期，当出现目标日期之前的内容时停止。

### Shadow DOM 穿透（最难的技术部分）

```python
js_surgical_extract = """
var results = [];

function walk(node) {
    if (!node) return;
    if (node.tagName && node.tagName.toLowerCase() === 'bili-comment-renderer') {
        extractText(node);  // 找到评论组件，提取文字
    }
    if (node.shadowRoot) {
        Array.from(node.shadowRoot.children).forEach(walk);  // 进入 Shadow DOM
    }
    if (node.children) {
        Array.from(node.children).forEach(walk);  // 遍历普通子节点
    }
}

function extractText(rendererNode) {
    if (!rendererNode.shadowRoot) return;
    var richText = rendererNode.shadowRoot.querySelector('bili-rich-text');
    if (richText && richText.shadowRoot) {
        var p = richText.shadowRoot.querySelector('p#contents');  // 评论文字在这里
        if (p) results.push(p.innerText);
    }
}

walk(document.body);
return results;
"""
raw_texts = self.driver.execute_script(js_surgical_extract)
```

**Shadow DOM 穿透原理：**
- 普通 CSS selector 无法跨越 Shadow DOM 边界
- 需要用 JavaScript 手动检查每个节点的 `.shadowRoot` 属性
- `walk()` 函数递归遍历整个 DOM 树，包括所有 Shadow DOM 边界
- 找到 `bili-comment-renderer` 组件后，再深入两层 Shadow DOM 才能找到 `p#contents`

**为什么叫"手术刀精准提取"？**
因为 B站评论组件的结构是：
```
<bili-comments>
  └── (shadow root)
      └── <bili-comment-renderer>
          └── (shadow root)
              └── <bili-rich-text>
                  └── (shadow root)
                      └── <p id="contents">评论文字在这里</p>
```
需要穿透 3 层 Shadow DOM 才能拿到文字。

### 评论数量控制

```python
target_limit = max(20, int(total * 0.1))  # 10%，最少20条
```

和 YT_Official.py 同样的抽样策略：取总评论数的 10% 但至少 20 条，平衡数据量和抓取时间。

---

## selenium_H.py — Hoyolab 官方帖子爬虫

### 总体流程

```
1. 启动 Chrome（反检测配置）
2. 打开 Hoyolab 官方资讯页
3. 等待用户手动登录（60秒，比 Bilibili 更长）
4. 自动滚动加载历史帖子到目标日期
5. 收集所有帖子的链接
6. 逐个进入详情页抓取内容 + 数据指标 + 评论
7. 保存 JSON
```

### Hoyolab 的特殊登录要求

```python
print("⚠️ 请在 60秒内 完成登录 (获取 Cookies)...")
time.sleep(60)
```

Hoyolab 比 Bilibili 需要更长的等待时间（60 秒 vs 20 秒），因为它是米游社海外版，登录后还需要加载更多资源。

### 滚动到目标日期

```python
if "2025-10" in last_date or "2025/10" in last_date or "2025年10月" in last_date:
    # 保险起见，再滚一下
    self.driver.execute_script("window.scrollBy(0, 1000)")
    time.sleep(2)
    target_found = True
    break
```

和 Bilibili 类似，通过检查最旧卡片的日期来决定何时停止滚动。支持多种日期格式（`-`、`/`、中文年月），因为 Hoyolab 的日期显示格式可能因语言设置而不同。

### 帖子详情页抓取

```python
def scrape_detail(self, url, basic_info):
    self.driver.execute_script(f"window.open('{url}', '_blank');")  # 新标签页打开
    self.driver.switch_to.window(self.driver.window_handles[-1])     # 切换到新标签
    time.sleep(10)
    
    # 抓正文
    content_elements = self.driver.find_elements(By.CSS_SELECTOR, 
        ".mhy-img-text-article__content.ql-editor p")
    
    # 抓数据指标（点赞/评论/收藏/分享）
    stats_items = self.driver.find_elements(By.CSS_SELECTOR, 
        ".mhy-article-page-stats .mhy-article-page-stats__item")
    data['like']          = stats_items[0].text
    data['comment_count'] = stats_items[1].text
    data['fav']           = stats_items[2].text
    data['share']         = stats_items[3].text
```

**为什么开新标签页而不是直接跳转？**
如果直接跳转到详情页，列表页的滚动位置会丢失，回退时需要重新加载。开新标签页后，可以关掉详情页标签，切回原来的列表页，保持位置不变。

### Hoyolab 评论的抓取策略

```python
def fetch_hoyolab_comments(self, limit):
    while len(comments) < limit:
        self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
        time.sleep(10)  # 等待10秒！
        
        comment_ps = self.driver.find_elements(By.CSS_SELECTOR, 
            ".reply-card .reply-card__content-inner-wrapper .reply-card__content__detail p")
        
        # 检查是否到底（页面高度不再变化）
        new_height = self.driver.execute_script("return document.body.scrollHeight")
        if new_height == last_height:
            no_change_count += 1
            if no_change_count >= 3:
                break
```

Hoyolab 评论加载很慢，每次滚动后需要等 10 秒（相比 Bilibili 的 1.5 秒）。"到底"的判断方式是：页面高度连续 3 次不变化，说明没有更多评论了。

---

## 两个脚本的共同设计模式

### 1. 人工介入窗口
```python
# selenium_B.py
time.sleep(20)  # 20秒登录窗口

# selenium_H.py  
time.sleep(60)  # 60秒登录窗口
```
Selenium 爬虫无法自动登录（会触发验证码），需要人工在等待期间完成登录操作。

### 2. 安全滚动上限
```python
max_scrolls = 500  # selenium_B
max_scrolls = 1500  # selenium_H
```
防止无限滚动导致程序死循环。

### 3. 容错设计
```python
try:
    info = self.extract_dynamic_info(dynamic)
    if info:
        results.append(info)
except Exception as e:
    continue  # 某条动态失败，跳过继续
```

### 4. 保存 JSON（不是 CSV）
```python
with open(f'genshin_final_{int(time.time())}.json', 'w', encoding='utf-8') as f:
    json.dump(data, f, ensure_ascii=False, indent=2)
```
评论是嵌套数据（一个帖子有多条评论），JSON 比 CSV 更适合存储这种层级结构。文件名加时间戳（`int(time.time())`）防止覆盖。

---

## 面试问答

**Q: 什么是 Shadow DOM，为什么普通 CSS selector 找不到里面的元素？**
> Shadow DOM 是 Web Components 标准的一部分，允许把组件的内部 HTML 结构封装在独立的 DOM 树里，与主文档的 CSS 和 JavaScript 隔离。标准的 `document.querySelector()` 不会穿越 Shadow DOM 边界，需要先通过 `.shadowRoot` 属性访问内部 DOM。B站用它来封装评论组件，防止外部样式污染，同时客观上也增加了爬取的难度。

**Q: Selenium 和 requests 最根本的区别是什么？**
> requests 只发送 HTTP 请求并返回服务器响应的原始 HTML，无法执行 JavaScript。Selenium 控制一个真实的浏览器，完整运行页面的 JavaScript，渲染动态内容（如 Vue/React 组件、无限滚动、Shadow DOM），然后才读取 DOM。代价是速度慢很多，需要安装浏览器驱动。

**Q: 为什么 Hoyolab 需要等 10 秒加载评论，Bilibili 只需要 1.5 秒？**
> 取决于服务器响应速度和前端加载机制。Hoyolab 服务器在境外，网络延迟更高。同时 Hoyolab 的评论是逐批异步加载的，每次滚动触发新的 API 请求，需要等待请求完成才能读取新评论。Bilibili 的服务器在国内，响应更快。等待时间是通过实际测试调整出来的经验值。

**Q: 你的脚本里保存文件时用了时间戳命名（`time.time()`），为什么？**
> 防止覆盖。如果脚本运行多次（比如中途出错后重跑），每次都会生成一个新文件，而不是覆盖之前保存的数据。时间戳保证文件名唯一。这是一个简单实用的防数据丢失策略。

---

## 文件关系
```
Bilibili 官方账号动态
        ↓
  selenium_B.py（动态帖子 + 评论文本）
        ↓
  genshin_final_XXXXXXXXXX.json

Hoyolab 官方资讯页
        ↓
  selenium_H.py（帖子内容 + 互动数据 + 评论）
        ↓
  hoyolab_data_XXXXXXXXXX.json
        ↓
  整合后供 community_analysis_v2.py 使用
```

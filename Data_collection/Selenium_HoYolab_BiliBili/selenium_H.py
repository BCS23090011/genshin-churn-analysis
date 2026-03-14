from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import time
import json
import math

class HoyolabScraper:
    def __init__(self):
        # 保持和你之前一样的设置
        options = webdriver.ChromeOptions()
        options.add_argument("--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
        options.add_argument("--disable-blink-features=AutomationControlled")
        options.add_experimental_option("excludeSwitches", ["enable-automation"])
        self.driver = webdriver.Chrome(options=options)
        self.wait = WebDriverWait(self.driver, 10)

    def run(self):
        try:
            print("🚀 启动 Hoyolab 爬虫...")
            # 这里的 URL 是官方资讯页 (Sort by News)
            self.driver.get("https://www.hoyolab.com/circles/2/27/official?page_type=27&page_sort=news")
            
            print("\n⚠️ 请在 60秒内 完成登录 (获取 Cookies)...")
            time.sleep(60) 

            # ================= 1. 获取列表页链接 =================
            # ================= 1. 获取列表页链接 (自动回溯到 2024年6月) =================
            print("\n📜 开始扫描列表页 (目标: 回溯到 2024年6月)...")
            
            max_scrolls = 1500 # 防止死循环的安全上限
            target_found = False
            
            for scroll_count in range(max_scrolls):
                # 1. 往下滚
                self.driver.execute_script("window.scrollBy(0, 1500)")
                time.sleep(3) # 给它一点时间加载 (Hoyolab有时候卡)
                
                # 2. 每滚 1 次检查一下最后一个帖子的日期
                if scroll_count % 1 == 0:
                    try:
                        current_cards = self.driver.find_elements(By.CSS_SELECTOR, ".mhy-news-card")
                        if current_cards:
                            last_card = current_cards[-1]
                            last_date = last_card.find_element(By.CSS_SELECTOR, ".mhy-news-card__time").text.strip()
                            
                            print(f"   -> 正在回溯... 当前最旧日期: {last_date}   ", end="\r")
                            
                            # 【修正逻辑】
                            # 1. 兼容两种格式 '-' 和 '/'
                            # 2. 只有看到 2025-10 (十月)，才说明 2025-11 (十一月) 已经全部跑完了。
                            
                            if "2025-10" in last_date or "2025/10" in last_date or "2025年10月" in last_date:
                                # 保险起见，再滚一下
                                self.driver.execute_script("window.scrollBy(0, 1000)")
                                time.sleep(2)
                                print(f"\n✅ 发现 2025年10月数据 ({last_date})，准备抓取。")
                                target_found = True
                                break
                                
                    except Exception as e:
                        pass # 偶尔报错没事，继续滚
            
            if not target_found:
                print("\n⚠️ 达到滚动上限或未找到目标日期，直接开始抓取...")
            
            # 休息一下准备开始解析
            time.sleep(20)

            # 抓取卡片
            # 注意：Hoyolab 的卡片 class 是 mhy-news-card
            cards = self.driver.find_elements(By.CSS_SELECTOR, ".mhy-news-card")
            
            post_links = []
            for card in cards:
                try:
                    # 获取标题和时间
                    title = card.find_element(By.CSS_SELECTOR, ".mhy-news-card__title").text
                    date = card.find_element(By.CSS_SELECTOR, ".mhy-news-card__time").text
                    
                    # 获取跳转链接 href
                    # 通常在 .mhy-router-link 或者卡片本身的 href
                    link_elem = card.find_element(By.XPATH, ".//a[contains(@class, 'mhy-router-link')]")
                    url = link_elem.get_attribute("href")
                    
                    post_links.append({
                        "title": title,
                        "date": date,
                        "url": url
                    })
                except Exception as e:
                    continue

            print(f"🎉 扫描到 {len(post_links)} 个帖子，准备逐个抓取...")

            # ================= 2. 进入详情页抓取 =================
            results = []
            for idx, post in enumerate(post_links):
                print(f"[{idx+1}/{len(post_links)}] 正在抓取: {post['title']} ...")
                detail_data = self.scrape_detail(post["url"], post)
                if detail_data:
                    results.append(detail_data)
                
                # 稍微休息，防封
                time.sleep(10)

            # 保存
            with open(f'hoyolab_data_{int(time.time())}.json', 'w', encoding='utf-8-sig') as f:
                json.dump(results, f, ensure_ascii=False, indent=2)
            print("\n✅ 全部完成！")

        finally:
            self.driver.quit()

    def scrape_detail(self, url, basic_info):
        # 打开新标签页，防止列表页位置丢失
        self.driver.execute_script(f"window.open('{url}', '_blank');")
        self.driver.switch_to.window(self.driver.window_handles[-1])
        time.sleep(10) # 等待加载

        data = basic_info.copy()
        
        try:
            # --- A. 抓取正文 ---
            # 也就是 .ql-editor 里面的 p
            content_elements = self.driver.find_elements(By.CSS_SELECTOR, ".mhy-img-text-article__content.ql-editor p")
            data['content'] = "\n".join([p.text for p in content_elements if p.text.strip()])

            # --- B. 抓取数据指标 (Like, Comment, Fav, Share) ---
            #
            # 它们都在 .mhy-article-page-stats 下面的 item 里
            stats_items = self.driver.find_elements(By.CSS_SELECTOR, ".mhy-article-page-stats .mhy-article-page-stats__item")
            
            # Hoyolab 的顺序通常是固定的： [0]点赞, [1]评论, [2]收藏, [3]分享
            # 我们先给默认值
            data['like'] = "0"
            data['comment_count'] = "0"
            data['fav'] = "0"
            data['share'] = "0"

            if len(stats_items) >= 4:
                data['like'] = stats_items[0].text.strip()
                data['comment_count'] = stats_items[1].text.strip()
                data['fav'] = stats_items[2].text.strip()
                data['share'] = stats_items[3].text.strip()
            
            # --- C. 抓取评论 (Smart Scroll) ---
            total_comments = int(data['comment_count'].replace(",", "") or 0)
            
            # 你的要求：10% 或者 最少 20条
            target_limit = max(20, int(total_comments * 0.1))
            # 设个上限防止太久 (例如最多抓100条用于测试)
            target_limit = min(target_limit, 100) 

            print(f"   -> 目标评论数: {target_limit} (总数: {total_comments})")
            data['comments'] = self.fetch_hoyolab_comments(target_limit)

        except Exception as e:
            print(f"   ❌ 抓取失败: {e}")
        
        # 关闭当前标签页，切回主列表
        self.driver.close()
        self.driver.switch_to.window(self.driver.window_handles[0])
        return data

    def fetch_hoyolab_comments(self, limit):
        comments = []
        last_height = 0
        no_change_count = 0

        # 评论容器
        # 这里的策略是：直接滚到底部，然后解析页面上存在的 .reply-card
        
        while len(comments) < limit:
            # 1. 滚动页面 (Hoyolab 评论是在主页面的下方加载的)
            self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            time.sleep(10)
            
            # 2. 抓取当前页面所有评论卡片
            # 结构: reply-card -> ... -> p
            # CSS: .reply-card .reply-card__content__detail p
            comment_ps = self.driver.find_elements(By.CSS_SELECTOR, ".reply-card .reply-card__content-inner-wrapper .reply-card__content__detail p")
            
            current_texts = [p.text.strip() for p in comment_ps if p.text.strip()]
            
            # 简单的去重添加
            for text in current_texts:
                if text not in comments:
                    comments.append(text)
            
            print(f"   -> 已收集 {len(comments)} / {limit} 条...", end="\r")

            # 3. 检查是否到底 (Standard scroll check)
            new_height = self.driver.execute_script("return document.body.scrollHeight")
            if new_height == last_height:
                no_change_count += 1
                if no_change_count >= 3: # 3次没动静就停
                    break
            else:
                no_change_count = 0
            last_height = new_height

        return comments[:limit]

if __name__ == "__main__":
    scraper = HoyolabScraper()
    scraper.run()
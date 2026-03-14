from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from selenium.webdriver.common.action_chains import ActionChains
import time
import json
import math

class BilibiliGenshinScraper:
    def __init__(self):
        self.driver = webdriver.Chrome()
        self.wait = WebDriverWait(self.driver, 10)
    
    def setup_browser(self):
        options = webdriver.ChromeOptions()
        options.add_argument("--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
        options.add_argument("--disable-blink-features=AutomationControlled")
        options.add_experimental_option("excludeSwitches", ["enable-automation"])
        self.driver = webdriver.Chrome(options=options)
        self.wait = WebDriverWait(self.driver, 10)
    
    def get_genshin_official_dynamics(self):
        try:
            print("🚀 正在启动...")
            self.driver.get("https://space.bilibili.com/401742377/dynamic")
            
            print("\n⚠️⚠️⚠️【关键步骤】请在 20秒内 扫码登录！")
            time.sleep(20) 

            # ==================== 滚动逻辑 (目标：2024年7月) ====================
            print("\n📉 开始回溯历史动态 (目标：2024年7月)...")
            
            # 【修正1】这里必须设置一个很大的数，否则还没翻到去年就停了
            max_scrolls = 500
            target_found = False
            
            for scroll_count in range(max_scrolls):
                self.driver.execute_script("window.scrollBy(0, 2000)")
                time.sleep(2) # 稍微快一点
                
                # 每滚 1 次检查一下日期
                if scroll_count % 1 == 0:
                    try:
                        time_elements = self.driver.find_elements(By.CSS_SELECTOR, ".bili-dyn-time")
                        if time_elements:
                            last_date = time_elements[-1].text.strip()
                            print(f"   -> 翻页中... 当前最旧动态: {last_date}   ", end="\r")
                            
                            # 【修正逻辑】
                            # 目标：抓取 2025年11月 的所有数据。
                            # 停止信号：只有当我们看到 "2025年10月" 或者 "9月" 时，才能确定 11月 已经全部加载完了。
                            # 绝对不能写 "2025" in last_date，否则 12月的时候就停了。
                            
                            stop_signals = ["2025年10月", "2025-10", "2025/10", "2025年9月", "2025-09"]
                            
                            # 检查是否遇到了 10月或更早的日期
                            for signal in stop_signals:
                                if signal in last_date:
                                    print(f"\n✅ 发现截止日期 ({last_date})，说明 2025-11 已全部加载！")
                                    target_found = True
                                    break
                            
                            if target_found:
                                break
                    except:
                        pass 
            
            if not target_found:
                print("\n⚠️ 滚动结束 (可能未完全到达或已到底)，开始抓取...")
            else:
                print("✅ 滚动完成，准备解析数据...")

            # ==================== 解析逻辑 ====================
            dynamics = self.driver.find_elements(By.CSS_SELECTOR, ".bili-dyn-list__item")
            if not dynamics:
                dynamics = self.driver.find_elements(By.CSS_SELECTOR, ".bili-dyn-item")

            total = len(dynamics)
            print(f"🎉 找到 {total} 条动态，开始抓取...")
            
            results = []
            for i, dynamic in enumerate(dynamics): 
                try:
                    print(f"[{i+1}/{total}] 正在处理...", end="\r")
                    info = self.extract_dynamic_info(dynamic)
                    if info:
                        results.append(info)
                        print(f"[{i+1}/{total}] {info['publish_time']} | 👍点赞:{info['like_count']} | 💬评论数:{info['comment_count']} | 📝已抓内容:{len(info['comments'])}条")
                    time.sleep(1.5) 
                except Exception as e:
                    continue
            return results
        except Exception as e:
            print(f"❌ 发生错误: {e}")
            return []
        finally:
            self.save_data()
            print("10秒后关闭...")
            time.sleep(10)
            self.driver.quit()

    def extract_dynamic_info(self, card):
        try:
            self.driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", card)
            info = {}
            try: info['publish_time'] = card.find_element(By.CSS_SELECTOR, ".bili-dyn-time").text
            except: info['publish_time'] = "未知"
            try: info['content'] = card.find_element(By.CSS_SELECTOR, ".bili-rich-text__content").text
            except: info['content'] = ""
            
            try:
                like_text = card.find_element(By.CSS_SELECTOR, ".bili-dyn-action.like").text.strip()
                if "万" in like_text: info['like_count'] = str(int(float(like_text.replace("万", ""))*10000))
                else: info['like_count'] = like_text
            except: info['like_count'] = "0"

            # --- 计算 Limit ---
            target_limit = 20
            try:
                cmt_text = card.find_element(By.CSS_SELECTOR, ".bili-dyn-action.comment").text.strip()
                total = 0
                if cmt_text and cmt_text != '评论':
                    if "万" in cmt_text: total = int(float(cmt_text.replace("万", ""))*10000)
                    else: total = int(cmt_text)
                info['comment_count'] = str(total)
                
                if total > 0:
                    target_limit = int(total * 0.1)
                    #下限最低20
                    if target_limit < 20: target_limit = 20

                    # if target_limit > 2000: target_limit = 2000
            except:
                info['comment_count'] = "0"
                target_limit = 20 # 出错就默认抓 20 条
            
            info['target_count'] = target_limit
            # 【修正3】这里调用的是下面那个“精准版”抓取函数
            info['comments'] = self.fetch_comments(card, limit=target_limit)
            return info
        except: return None

    def fetch_comments(self, card, limit=20):
        """
        【精准版】跳转新页面，并使用 Shadow DOM 手术刀精准提取 p#contents
        """
        comments = []
        try:
            # 1. 点击评论按钮
            btn = card.find_element(By.CSS_SELECTOR, ".bili-dyn-action.comment")
            self.driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", btn)
            time.sleep(0.5)
            
            actions = ActionChains(self.driver)
            actions.move_to_element(btn).pause(0.5).click().perform()
            
            # 2. 等待加载
            time.sleep(2)

            # 3. 寻找“查看更多”跳转按钮
            js_find_button = """
            var card = arguments[0];
            var root = card.querySelector('bili-comments') || card.querySelector('bili-comment-thread-renderer');
            if (!root || !root.shadowRoot) return null;
            
            var btn = root.shadowRoot.querySelector('.bottombar.clickable') || 
                      root.shadowRoot.querySelector('.view-more-btn');
            return btn;
            """
            more_btn = self.driver.execute_script(js_find_button, card)
            
            if more_btn:
                original_window = self.driver.current_window_handle
                
                # 点击跳转
                self.driver.execute_script("arguments[0].click()", more_btn)
                time.sleep(3) # 等待新窗口打开
                
                # 切换窗口
                all_windows = self.driver.window_handles
                if len(all_windows) > 1:
                    self.driver.switch_to.window(all_windows[-1])
                    
                    print(f"   🚀 跳转详情页，目标: {limit} 条")
                    
                    no_change_counter = 0
                    last_count = 0
                    
                    # --- 循环滚动 + 精准抓取 ---
                    while len(comments) < limit:
                        # 1. 滚到底部加载更多
                        self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                        time.sleep(1.5) 
                        
                        # 2. 执行 JS 手术刀 (去 CSS 乱码)
                        js_surgical_extract = """
                        var results = [];
                        
                        function walk(node) {
                            if (!node) return;
                            if (node.tagName && node.tagName.toLowerCase() === 'bili-comment-renderer') {
                                extractText(node);
                            }
                            if (node.shadowRoot) {
                                Array.from(node.shadowRoot.children).forEach(walk);
                            }
                            if (node.children) {
                                Array.from(node.children).forEach(walk);
                            }
                        }

                        function extractText(rendererNode) {
                            if (!rendererNode.shadowRoot) return;
                            var richText = rendererNode.shadowRoot.querySelector('bili-rich-text');
                            if (richText && richText.shadowRoot) {
                                var p = richText.shadowRoot.querySelector('p#contents');
                                if (p) {
                                    results.push(p.innerText); 
                                }
                            }
                        }

                        walk(document.body);
                        return results;
                        """
                        
                        raw_texts = self.driver.execute_script(js_surgical_extract)
                        
                        # 3. 数据清洗并去重
                        if raw_texts:
                            valid_new = self.clean_data(raw_texts)
                            for t in valid_new:
                                if t not in comments:
                                    comments.append(t)
                        
                        # 4. 检查是否到底
                        current_total = len(comments)
                        if current_total == last_count:
                            no_change_counter += 1
                        else:
                            no_change_counter = 0
                        last_count = current_total
                        
                        if no_change_counter >= 5: 
                            break
                    
                    # 关掉新窗口，回家
                    self.driver.close()
                    self.driver.switch_to.window(original_window)

            # 4. 如果没跳转，尝试原地抓一点 (备用)
            if not comments: 
                comments.extend(self.extract_text_from_shadow(card))

            # 最终截取
            comments = comments[:limit]

            # 收起 (回到主列表)
            actions.move_to_element(btn).click().perform()
            
        except Exception:
            pass
            
        return comments

    def extract_text_from_shadow(self, card):
        """ 辅助函数：原地吸尘器 (逻辑同上) """
        js_script = """
        var card = arguments[0];
        var results = [];
        function walk(node) {
            if (!node) return;
            if (node.tagName && node.tagName.toLowerCase() === 'bili-comment-renderer') {
                if (node.shadowRoot) {
                    var rich = node.shadowRoot.querySelector('bili-rich-text');
                    if (rich && rich.shadowRoot) {
                         var p = rich.shadowRoot.querySelector('p#contents');
                         if(p) results.push(p.innerText);
                    }
                }
            }
            if (node.shadowRoot) Array.from(node.shadowRoot.children).forEach(walk);
            if (node.children) Array.from(node.children).forEach(walk);
        }
        var root = card.querySelector('bili-comments') || card.querySelector('bili-comment-thread-renderer');
        if(root) walk(root);
        return results;
        """
        raw_data = self.driver.execute_script(js_script, card)
        return self.clean_data(raw_data) if raw_data else []

    def clean_data(self, text_list):
        """ 辅助函数：统一清洗 """
        junk = ["回复", "点赞", "举报", "查看更多", "查看全部"]
        valid = []
        for t in text_list:
            if not t: continue
            t = t.strip()
            if len(t) > 1 and not t.isdigit() and t not in junk:
                valid.append(t)
        return valid
    
    def save_data(self):
        if hasattr(self, 'data') and self.data:
            with open(f'genshin_backup_{int(time.time())}.json', 'w', encoding='utf-8') as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)

    def run(self):
        self.setup_browser()
        data = self.get_genshin_official_dynamics()
        with open(f'genshin_final_{int(time.time())}.json', 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        print("保存完毕")

if __name__ == "__main__":
    scraper = BilibiliGenshinScraper()
    scraper.run()
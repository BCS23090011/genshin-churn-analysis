import requests 
import datetime
import csv
import time
import hashlib
import urllib.parse
import calendar # 引入日历模块，用来自动算一个月有多少天
from functools import reduce

# ==========================================
# 1. WBI 签名算法 (保持不变，不用动)
# ==========================================
def get_mixin_key(orig: str):
    mixinKeyEncTab = [
        46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35, 27, 43, 5, 49,
        33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13, 37, 48, 7, 16, 24, 55, 40,
        61, 26, 17, 0, 1, 60, 51, 30, 4, 22, 25, 54, 21, 56, 59, 6, 63, 57, 62, 11,
        36, 20, 34, 44, 52
    ]
    return reduce(lambda s, i: s + orig[i], mixinKeyEncTab, '')[:32]

def enc_wbi(params: dict, img_key: str, sub_key: str):
    mixin_key = get_mixin_key(img_key + sub_key)
    curr_time = round(time.time())
    params['wts'] = curr_time 
    params = dict(sorted(params.items()))
    query = urllib.parse.urlencode(params)
    query = query.replace('+', '%20').replace('*', '%2A').replace('%7E', '~')
    w_rid = hashlib.md5((query + mixin_key).encode(encoding='utf-8')).hexdigest()
    params['w_rid'] = w_rid
    return params

def get_wbi_keys(headers):
    try:
        resp = requests.get('https://api.bilibili.com/x/web-interface/nav', headers=headers)
        resp.raise_for_status()
        json_content = resp.json()
        wbi_img = json_content['data']['wbi_img']
        img_key = wbi_img['img_url'].split('/')[-1].split('.')[0]
        sub_key = wbi_img['sub_url'].split('/')[-1].split('.')[0]
        return img_key, sub_key
    except Exception as e:
        print(f"获取密钥失败: {e}")
        return None, None

# ==========================================
# 2. 爬取单日数据的函数
# ==========================================
def crawl_one_day(date_obj, img_key, sub_key, csv_writer, headers):
    """爬取具体某一天的数据"""
    
    # 计算当天的开始和结束时间戳
    start_ts = int(date_obj.timestamp())
    end_ts = int((date_obj + datetime.timedelta(days=1)).timestamp()) - 1
    
    date_str = date_obj.strftime('%Y-%m-%d')
    print(f"   > 正在扫描日期: {date_str} ...", end="")

    total_added = 0
    
    # 每天最多翻 30 页 (一般原神一天也就几百条，够用了)
    for page in range(1, 100):
        params = {
            'search_type': 'video',
            'page': str(page),  
            'page_size': '42',
            'keyword': '原神',
            'order': 'pubdate',
            'pubtime_begin_s': str(start_ts),
            'pubtime_end_s': str(end_ts),
            'platform': 'pc',
            'highlight': '1',
            'single_column': '0',
            'source_tag': '3',
            'gaia_vtoken': '',
        }

        signed_params = enc_wbi(params, img_key, sub_key)

        try:
            response = requests.get('https://api.bilibili.com/x/web-interface/wbi/search/type', params=signed_params, headers=headers)
            
            if response.status_code != 200:
                break

            JsonData = response.json()
            
            # 如果没有 result 字段，或者 result 为空，说明翻到底了
            if 'data' not in JsonData or 'result' not in JsonData['data']:
                 break
            
            result = JsonData['data']['result']
            if isinstance(result, dict) and 'video' in result: result = result['video']
            if not isinstance(result, list) or len(result) == 0:
                 break

            for index in result:
                if not isinstance(index, dict): continue
                
                # 数据清洗
                send_date = index.get('senddate')
                dit = {
                    '标题': index.get('title', '').replace('<em class="keyword">', '').replace('</em>', ''),
                    '作者': index.get('author'),
                    '日期': str(datetime.datetime.fromtimestamp(send_date)) if send_date else '',
                    '时长': index.get('duration'),
                    'Tag': index.get('tag'),
                    '播放': index.get('play'),
                    '点赞': index.get('like'),
                    '收藏': index.get('favorites'),
                    '评论': index.get('review'),
                }
                csv_writer.writerow(dit)
                total_added += 1
            
            # 简单的防封延迟
            time.sleep(0.5) 

        except Exception:
            break
    
    print(f" 完成! 共获取 {total_added} 条")
    return total_added

# ==========================================
# 3. 主逻辑：按月管理
# ==========================================
def run_monthly_crawl(year, month):
    # --- 请替换你的 Cookie ---
    headers = {
        'Cookie': "YOUR_BILIBILI_COOKIE_HERE",
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
    }

    # 1. 获取加密钥匙
    print(f"正在初始化 {year}年{month}月 的任务...")
    img_key, sub_key = get_wbi_keys(headers)
    if not img_key:
        print("❌ 密钥获取失败，请检查网络或Cookie")
        return

    # 2. 创建CSV文件 (以月份命名)
    filename = f'原神数据_{year}_{month:02d}.csv'
    header_list = ['标题', '作者', '日期', '时长', 'Tag', '播放', '点赞', '收藏', '评论']
    
    f = open(filename, mode='w', encoding='utf-8-sig', newline='')
    csv_writer = csv.DictWriter(f, fieldnames=header_list)
    csv_writer.writeheader()

    # 3. 计算这个月有多少天 (例如 7月有31天，2月有28或29天)
    # monthrange 返回 (weekday, days_in_month)
    days_in_month = calendar.monthrange(year, month)[1]

    print(f"✅ 开始爬取 {filename}，本月共 {days_in_month} 天")

    # 4. 循环每一天
    for day in range(1, days_in_month + 1):
        current_date = datetime.datetime(year, month, day)
        
        # 执行当天的爬取
        crawl_one_day(current_date, img_key, sub_key, csv_writer, headers)
        
        # ⚠️ 每爬完一天，休息一下，避免被封
        time.sleep(2)

    f.close()
    print(f"\n🎉 {year}年{month}月 数据爬取完成！文件已保存为: {filename}")

if __name__ == '__main__':
    
    # --- 1. 设置时间范围 ---       #一个一个月 抓避免cookie 过期
    start_year, start_month = 2026, 2   # 开始：2024年7月
    end_year, end_month = 2026, 2    # 结束：2025年11月

    print(f"🚀 任务启动：将爬取 {start_year}.{start_month} -> {end_year}.{end_month} 的全部数据")

    # --- 2. 循环逻辑 (自动跨年) ---
    current_year = start_year
    current_month = start_month

    # 当 "当前年月" 早于或等于 "结束年月" 时，继续循环
    while (current_year < end_year) or (current_year == end_year and current_month <= end_month):
        
        print(f"\n>>> 正在处理月份: {current_year}年 {current_month}月")
        
        # 调用你上面定义好的按月爬取函数
        # 注意：run_monthly_crawl 函数里记得要换好你的最新 Cookie
        run_monthly_crawl(current_year, current_month)
        
        # --- 月份递增逻辑 ---
        current_month += 1
        if current_month > 12:      # 如果超过12月
            current_month = 1       # 月份归 1
            current_year += 1       # 年份 +1

        # ⚠️ 每爬完一个月，长休息 5 秒，防止太猛被 B站封锁
        print("😴 本月完成，休息 5 秒...")
        time.sleep(5)

    print("\n🏆 所有月份任务全部完成！")
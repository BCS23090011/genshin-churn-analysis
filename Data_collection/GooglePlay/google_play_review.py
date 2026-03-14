from google_play_scraper import Sort, reviews
from datetime import datetime
import pandas as pd
import time

# --- 1. 配置参数 ---
app_package_name = 'com.miHoYo.GenshinImpact'

# 定义你要抓取的语言列表 (英文, 简体中文, 繁体中文)
target_langs = ['en', 'zh-CN', 'zh-TW']

# 定义你要抓取的代表性国家/地区列表
# 建议涵盖主要中英文玩家群体所在区，避免把全球两百多个国家全写上导致被封IP
target_countries = ['us', 'gb', 'sg', 'my', 'tw', 'hk'] 

# 设置目标日期范围 (2024/7/1 到 2026/2/28)
start_date = datetime(2024, 7, 1)
end_date = datetime(2026, 2, 28)

# --- 2. 初始化变量 ---
collected_reviews = []
# 用于去重，防止不同地区抓到同一条评论
seen_review_ids = set() 

print(f"开始抓取 {app_package_name} 的多语言/多地区评论...")

# --- 3. 嵌套循环：遍历每个国家和每种语言 ---
for country in target_countries:
    for lang in target_langs:
        print(f"\n>>> 正在抓取: 国家={country.upper()}, 语言={lang}")
        
        continuation_token = None
        is_fetching = True
        
        while is_fetching:
            try:
                result, continuation_token = reviews(
                    app_package_name,
                    lang=lang,
                    country=country,
                    sort=Sort.NEWEST,
                    count=100,
                    continuation_token=continuation_token
                )
            except Exception as e:
                print(f"抓取 {country}-{lang} 时发生错误: {e}")
                break # 跳过当前组合，继续下一个
            
            if not result:
                print("当前组合没有更多评论。")
                break
                
            oldest_in_batch = result[-1]['at']
            
            for rev in result:
                rev_date = rev['at']
                rev_id = rev['reviewId'] # 获取评论唯一ID
                
                # 如果时间符合，且这条评论以前没抓过 (去重)
                if start_date <= rev_date <= end_date and rev_id not in seen_review_ids:
                    seen_review_ids.add(rev_id)
                    collected_reviews.append({
                        'reviewId': rev_id, # 保存ID方便后续查证
                        'region': country.upper(),
                        'language': lang,
                        'userName': rev['userName'],
                        'score': rev['score'],
                        'at': rev_date.strftime('%Y-%m-%d %H:%M:%S'),
                        'content': rev['content'],
                        'thumbsUpCount': rev['thumbsUpCount'],
                        'reviewCreatedVersion': rev.get('reviewCreatedVersion', 'Unknown')
                    })
                    
            print(f"  已抓取到 {len(collected_reviews)} 条有效评论... (当前批次最晚时间: {oldest_in_batch.strftime('%Y-%m-%d')})")
            
            # --- 时间判定 ---
            if oldest_in_batch < start_date:
                print(f"  已触及早于 2024年7月 的评论，结束当前 {country}-{lang} 的抓取。")
                break
                
            if continuation_token is None:
                break

            # 礼貌等待，防止被 Google 屏蔽
            time.sleep(1.5) 

# --- 4. 数据保存 ---
if collected_reviews:
    df = pd.DataFrame(collected_reviews)
    filename = f"Genshin_reviews_multi_lang.csv"
    df.to_csv(filename, index=False, encoding='utf-8-sig')
    print(f"\n🎉 大功告成！去重后共抓取 {len(df)} 条有效评论，已保存至 {filename}")
else:
    print("\n在指定时间段内没有任何评论。")
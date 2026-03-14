import yt_dlp
import csv
import time
import os  # 👈 需要引入 os 来检查文件是否存在
from datetime import datetime, timedelta

def scrape_youtube_daily_detailed(target_date_str, max_results=200):
    """
    抓取指定日期的数据 (详细版：包含点赞和评论)
    """
    target_date_obj = datetime.strptime(target_date_str, "%Y-%m-%d")
    next_day_obj = target_date_obj + timedelta(days=1)
    next_day_str = next_day_obj.strftime("%Y-%m-%d")
    
    search_query = f"genshin impact after:{target_date_str} before:{next_day_str}"
    
    ydl_opts = {
        'quiet': True,
        'extract_flat': False,  # ❌ 关闭极速模式，必须进入视频页面才能拿到点赞/评论
        'skip_download': True,
        'ignoreerrors': True,
        'no_warnings': True,
    }

    results = []
    search_url = f"ytsearch{max_results}:{search_query}"
    
    print(f"🚀 [YT] 正在深挖日期: {target_date_str} (目标: Top {max_results})...")
    
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        try:
            info = ydl.extract_info(search_url, download=False)
            
            if 'entries' in info:
                for i, entry in enumerate(info['entries']):
                    if not entry: continue
                    
                    if i % 10 == 0:
                        print(f"  ...已处理 {i}/{len(info['entries'])} 个视频")

                    data = {
                        '日期': target_date_str,
                        '标题': entry.get('title'),
                        '作者': entry.get('uploader'),
                        '时长(秒)': entry.get('duration'),
                        '播放量': entry.get('view_count'),
                        '点赞数': entry.get('like_count', 0),
                        '评论数': entry.get('comment_count', 0),
                        'ID': entry.get('id')
                        # ❌ URL 已删除
                    }
                    results.append(data)
                    
            print(f"  ✅ {target_date_str} 获取成功: {len(results)} 条")
            
        except Exception as e:
            print(f"  ❌ {target_date_str} 失败: {e}")
            
    return results

# ==========================================
# 主逻辑
# ==========================================
if __name__ == "__main__":
    # 设定你要抓取的总时间范围
    start_date = datetime(2026, 1, 1) 
    end_date = datetime(2026, 2, 20)
    
    current_date = start_date
    
    # ❌ URL 已从表头删除
    headers = ['日期', '标题', '作者', '时长(秒)', '播放量', '点赞数', '评论数', 'ID']

    print(f"📂 任务开始：从 {start_date.strftime('%Y-%m-%d')} 到 {end_date.strftime('%Y-%m-%d')}")
    print("⚠️ 模式：详细抓取 (无URL, 含点赞评论)")

    while current_date <= end_date:
        date_str = current_date.strftime("%Y-%m-%d")
        
        # 1. 【关键修改】在循环内部决定文件名
        # 这样每换一个月，文件名就会自动变成 _2024_08.csv, _2024_09.csv ...
        month_suffix = current_date.strftime('%Y_%m')
        filename = f"Genshin_YT_Detailed_{month_suffix}.csv"
        
        # 2. 检查文件是否存在
        # 如果是该月的第一条数据（或者文件还没创建），需要先写入表头
        file_exists = os.path.isfile(filename)
        
        # 3. 执行抓取
        daily_data = scrape_youtube_daily_detailed(date_str, max_results=300)
        
        if daily_data:
            # 追加模式 'a' 打开文件
            with open(filename, 'a', encoding='utf-8-sig', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=headers)
                
                # 如果是新文件，先写表头
                if not file_exists:
                    writer.writeheader()
                    print(f"✨ 创建新月份文件: {filename}")
                
                writer.writerows(daily_data)
        
        current_date += timedelta(days=1)
        
        print("😴 休息 5 秒...")
        time.sleep(5)

    print("\n🎉 所有日期处理完毕！")
import json
import csv
import re
import calendar
import time
from datetime import datetime, timedelta
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

# ================= 配置区 =================
API_KEY = 'AYOUR_YOUTUBE_API_KEY_HERE'  # 请替换为你的真实 API Key
CHANNEL_ID = 'UCiS882YPwZt1NfaM0gR0D9Q' # 对应 https://www.youtube.com/@GenshinImpact

# 设置抓取的时间范围 (按月循环)
START_YEAR, START_MONTH = 2024, 7
END_YEAR, END_MONTH = 2026, 2
# ==========================================

youtube = build('youtube', 'v3', developerKey=API_KEY)

def get_iso_range_for_month(year, month):
    """根据年份和月份，计算该月第一天和最后一天，返回 API 所需的 ISO 时间格式"""
    # 起始：该月 1 号 00:00:00
    s_date = f"{year}-{month:02d}-01T00:00:00Z"
    
    # 结束：该月最后一天 23:59:59
    last_day = calendar.monthrange(year, month)[1]
    e_date = f"{year}-{month:02d}-{last_day}T23:59:59Z"
    
    return s_date, e_date

def refine_metadata(iso_duration, iso_date_str):
    """处理时长格式 (PT4M20S -> 4mins 20s) 和 时区 (UTC -> UTC+8)"""
    # 处理时长
    duration_pattern = re.compile(r'P(?:T(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?(?:(?P<seconds>\d+)S)?)?')
    match = duration_pattern.match(iso_duration)
    
    duration_human = "0seconds"
    if match:
        parts = match.groupdict()
        time_strings = []
        if parts['hours']: time_strings.append(f"{parts['hours']}hrs")
        if parts['minutes']: time_strings.append(f"{parts['minutes']}mins")
        if parts['seconds']: time_strings.append(f"{parts['seconds']}seconds")
        duration_human = " ".join(time_strings) if time_strings else "0seconds"

    # 处理日期 (UTC+8)
    utc_dt = datetime.strptime(iso_date_str, '%Y-%m-%dT%H:%M:%SZ')
    local_dt = utc_dt + timedelta(hours=8)
    date_human = local_dt.strftime('%Y-%m-%d %H:%M')

    return duration_human, date_human

def get_video_comments(video_id, total_comment_count):
    """取 20 条或总数的 10% (以较大者为准)"""
    if total_comment_count == 0:
        return []

    target_count = max(20, int(total_comment_count * 0.1))
    comments = []
    
    try:
        request = youtube.commentThreads().list(
            part="snippet",
            videoId=video_id,
            maxResults=100,
            textFormat="plainText"
        )
        
        while request and len(comments) < target_count:
            response = request.execute()
            for item in response.get('items', []):
                comment_text = item['snippet']['topLevelComment']['snippet']['textDisplay']
                clean_text = comment_text.replace('\n', ' ').replace(',', '，')
                comments.append(clean_text)
                if len(comments) >= target_count: break
            
            if len(comments) < target_count:
                request = youtube.commentThreads().list_next(request, response)
            else:
                break
    except Exception:
        # 评论获取失败通常不影响主流程，忽略或简单打印即可
        return []
    
    return comments[:target_count]

def scrape_month_data(start_iso, end_iso):
    """抓取指定时间段内的所有视频数据"""
    month_videos = []
    next_page_token = None
    
    while True:
        try:
            # 搜索该时间段的视频
            search_res = youtube.search().list(
                part="snippet",
                channelId=CHANNEL_ID,
                publishedAfter=start_iso,
                publishedBefore=end_iso,
                maxResults=50,
                type="video",
                order="date",
                pageToken=next_page_token
            ).execute()
            
            if 'items' not in search_res:
                break
                
            items = search_res.get('items', [])
            if not items: break

            for item in items:
                v_id = item['id']['videoId']
                v_title = item['snippet']['title']
                
                try:
                    # 获取详细数据 (统计、时长)
                    v_detail = youtube.videos().list(
                        part="contentDetails,statistics,snippet", id=v_id
                    ).execute()['items'][0]
                except Exception:
                    print(f"  [跳过] 获取视频详情失败: {v_id}")
                    continue

                stats = v_detail.get('statistics', {})
                total_comments = int(stats.get('commentCount', 0))
                clean_dur, local_date = refine_metadata(
                    v_detail['contentDetails']['duration'], 
                    v_detail['snippet']['publishedAt']
                )

                print(f"  > [{local_date}] {v_title[:30]}... ({total_comments}评论)")
                
                # 获取评论采样
                sampled = get_video_comments(v_id, total_comments)

                month_videos.append({
                    'title': v_title,
                    'publish_date_MYT': local_date,
                    'duration': clean_dur,
                    'likes': stats.get('likeCount', 0),
                    'total_comments': total_comments,
                    'sampled_comments': " | ".join(sampled) if sampled else "None"
                })

            next_page_token = search_res.get('nextPageToken')
            if not next_page_token: break
            
        except HttpError as e:
            print(f"❌ API 错误: {e}")
            break
            
    return month_videos

def main():
    print(f"🔍 正在验证频道 ID: {CHANNEL_ID} ...")
    try:
        channel_response = youtube.channels().list(part="snippet", id=CHANNEL_ID).execute()
        if not channel_response.get('items'):
            print("❌ 错误：找不到频道，请检查 API Key 或 Channel ID。")
            return
        ch_title = channel_response['items'][0]['snippet']['title']
        print(f"✅ 成功锁定频道: {ch_title}")
    except HttpError as e:
        print(f"❌ API 连接失败: {e}")
        return

    # ================= 主循环逻辑 =================
    curr_year, curr_month = START_YEAR, START_MONTH

    while (curr_year < END_YEAR) or (curr_year == END_YEAR and curr_month <= END_MONTH):
        print(f"\n📅 正在处理: {curr_year}年 {curr_month}月 ...")
        
        # 1. 获取当月的 ISO 时间范围
        s_date, e_date = get_iso_range_for_month(curr_year, curr_month)
        
        # 2. 执行抓取
        month_data = scrape_month_data(s_date, e_date)
        
        # 3. 按月保存 CSV
        if month_data:
            filename = f'Genshin_Official_Video_{curr_year}_{curr_month:02d}.csv'
            with open(filename, 'w', newline='', encoding='utf-8-sig') as f:
                writer = csv.DictWriter(f, fieldnames=month_data[0].keys())
                writer.writeheader()
                writer.writerows(month_data)
            print(f"✅ 已保存: {filename} (共 {len(month_data)} 条视频)")
        else:
            print(f"⚠️ {curr_year}年 {curr_month}月 无视频发布。")

        # 4. 时间递增
        curr_month += 1
        if curr_month > 12:
            curr_month = 1
            curr_year += 1
            
        # 避免 API 速率过快 (虽然 Google API 配额主要限制总量，但适当暂停是好习惯)
        time.sleep(1)

    print("\n🎉 所有月份处理完毕！")

if __name__ == "__main__":
    main()
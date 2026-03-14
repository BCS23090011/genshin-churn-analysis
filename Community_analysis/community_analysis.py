# -*- coding: utf-8 -*-
import sys, io
import os
os.environ['PYTHONUTF8'] = '1'
os.environ['PYTHONIOENCODING'] = 'utf-8'
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

"""
Genshin Impact — 4-Platform Community Analysis
Platforms: Google Play + Bilibili + YouTube + Hoyolab
Output: 6 publication-quality charts saved to ./charts/
"""

import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import matplotlib.ticker as mticker
from matplotlib.gridspec import GridSpec
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.cluster import KMeans
import re, os, warnings, json

warnings.filterwarnings('ignore')

# ─── Font (CJK support — Windows/Linux/Mac auto-detect) ──────────────────────
from matplotlib import font_manager
import sys

def load_cjk_font():
    # Windows candidates
    win_candidates = [
        'C:/Windows/Fonts/msyh.ttc',       # 微软雅黑 (most common)
        'C:/Windows/Fonts/msyhbd.ttc',
        'C:/Windows/Fonts/simsun.ttc',      # 宋体
        'C:/Windows/Fonts/simhei.ttf',      # 黑体
        'C:/Windows/Fonts/msjh.ttc',        # 微软正黑
    ]
    # Linux candidates
    linux_candidates = [
        '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
        '/usr/share/fonts/truetype/wqy/wqy-microhei.ttc',
    ]
    # Mac candidates
    mac_candidates = [
        '/System/Library/Fonts/PingFang.ttc',
        '/Library/Fonts/Arial Unicode.ttf',
    ]
    all_candidates = win_candidates + linux_candidates + mac_candidates
    for path in all_candidates:
        if os.path.exists(path):
            font_manager.fontManager.addfont(path)
            prop = font_manager.FontProperties(fname=path)
            plt.rcParams['font.family'] = prop.get_name()
            print(f"  Font loaded: {path}")
            return
    # Fallback: use DejaVu (no Chinese, but won't crash)
    print("  Warning: No CJK font found, Chinese characters may show as boxes.")
    plt.rcParams['font.family'] = 'DejaVu Sans'

load_cjk_font()

os.makedirs('./charts', exist_ok=True)

# ─── Palette ──────────────────────────────────────────────────────────────────
BG      = '#0f1117'
PANEL   = '#1a1d27'
TEXT    = '#e2e8f0'
SUBTLE  = '#94a3b8'
GOLD    = '#e8b86d'
TEAL    = '#5bc8af'
PURPLE  = '#a78bfa'
RED     = '#f87171'
BLUE    = '#60a5fa'
ORANGE  = '#fb923c'

# Platform colours
P_COLOR = {
    'Google Play': '#4ade80',
    'Bilibili':    "#f72d8b",
    'YouTube':     "#ee0000",
    'Hoyolab':     '#60a5fa',
}

plt.rcParams.update({
    'text.color':       TEXT,
    'axes.facecolor':   PANEL,
    'axes.edgecolor':   '#2d3748',
    'axes.labelcolor':  TEXT,
    'xtick.color':      SUBTLE,
    'ytick.color':      TEXT,
    'figure.facecolor': BG,
    'grid.color':       '#2d3748',
    'grid.linewidth':   0.5,
    'axes.titlesize':   13,
    'axes.labelsize':   11,
})

def panel_style(ax):
    ax.set_facecolor(PANEL)
    for sp in ax.spines.values():
        sp.set_edgecolor('#2d3748')

# ─── Version map ─────────────────────────────────────────────────────────────
VERSION_MAP = [
    ('4.8',  '2024-07-17', '2024-08-28'),
    ('5.0',  '2024-08-28', '2024-10-09'),
    ('5.1',  '2024-10-09', '2024-11-20'),
    ('5.2',  '2024-11-20', '2025-01-01'),
    ('5.3',  '2025-01-01', '2025-02-12'),
    ('5.4',  '2025-02-12', '2025-03-26'),
    ('5.5',  '2025-03-26', '2025-05-07'),
    ('5.6',  '2025-05-07', '2025-06-18'),
    ('5.7',  '2025-06-18', '2025-07-30'),
    ('5.8',  '2025-07-30', '2025-09-10'),
    ('6.1',  '2025-09-10', '2025-10-22'),
    ('6.2',  '2025-10-22', '2025-12-03'),
    ('6.3',  '2025-12-03', '2026-01-14'),
    ('6.4',  '2026-01-14', '2026-02-25'),
]
VERSIONS = [v for v,_,_ in VERSION_MAP]
VER_LABELS = ['4.8','5.0','5.1','5.2','5.3','5.4','5.5','5.6','5.7','5.8',
              '6.1\n(Luna I)','6.2\n(Luna II)','6.3\n(Luna III)','6.4\n(Luna IV)']
LUNA_START = VERSIONS.index('6.1')  # index 10

def map_version(date):
    if pd.isna(date): return None
    for v, s, e in VERSION_MAP:
        if pd.Timestamp(s) <= date < pd.Timestamp(e):
            return v
    return None

# ─── Load & version-tag all data ─────────────────────────────────────────────
print("Loading data...")

# 1. Google Play
gp = pd.read_csv('./Google_Play/Genshin_reviews_multi_lang.csv')
gp['date'] = pd.to_datetime(gp['at'], errors='coerce')
gp['Version'] = gp['date'].apply(map_version)
gp = gp.dropna(subset=['Version'])
gp['churn_signal'] = (gp['score'] <= 2).astype(int)

# 2. Bilibili posts + comments
b_posts = pd.read_csv('./BiliBili/official/B_posts.csv')
b_posts['date'] = pd.to_datetime(b_posts['Date'], errors='coerce')
b_posts['Version'] = b_posts['date'].apply(map_version)
b_comments = pd.read_csv('./BiliBili/official/B_comments.csv')
bili = b_comments.merge(b_posts[['Post_ID','Version']], on='Post_ID', how='left')
bili = bili.dropna(subset=['Version'])

# 3. YouTube posts + comments
yt_posts = pd.read_csv('./Youtube/Official/YT_Official_posts.csv')
yt_posts['date'] = pd.to_datetime(yt_posts['Date'], errors='coerce')
yt_posts['Version'] = yt_posts['date'].apply(map_version)
yt_comments = pd.read_csv('./Youtube/Official/YT_Official_comments.csv')
yt = yt_comments.merge(yt_posts[['Post_ID','Version']], on='Post_ID', how='left')
yt = yt.dropna(subset=['Version'])

# 4. Hoyolab posts + comments (fix H1/H2 prefix mismatch)
hl_posts = pd.read_csv('./Hoyolab/hoyolab_posts.csv')
hl_posts['date'] = pd.to_datetime(hl_posts['Date'], errors='coerce')
hl_posts['Version'] = hl_posts['date'].apply(map_version)
hl_posts['ID_num'] = hl_posts['Post_ID'].str.extract(r'_P_(\d+)').astype(int)
hl_comments = pd.read_csv('./Hoyolab/hoyolab_comments.csv')
hl_comments['ID_num'] = hl_comments['Post_ID'].str.extract(r'_P_(\d+)').astype(int)
hl = hl_comments.merge(hl_posts[['ID_num','Version']], on='ID_num', how='left')
hl = hl.dropna(subset=['Version'])

print(f"GP:{len(gp)} | Bili:{len(bili)} | YT:{len(yt)} | Hoyolab:{len(hl)}")

# ─── Engagement data (posts-level) ───────────────────────────────────────────
# YouTube posts engagement by version
yt_eng = yt_posts.dropna(subset=['Version']).groupby('Version').agg(
    avg_likes=('Likes','mean'), avg_comments=('Comment_Count_Metric','mean'), n_posts=('Post_ID','count')
).reindex(VERSIONS).fillna(0)

# Bilibili posts engagement
bili_eng = b_posts.dropna(subset=['Version']).groupby('Version').agg(
    avg_likes=('Likes','mean'), avg_comments=('Comment_Count_Metric','mean'), n_posts=('Post_ID','count')
).reindex(VERSIONS).fillna(0)

# Hoyolab engagement (Likes column may be string like "5,500")
hl_posts['Likes_num'] = pd.to_numeric(hl_posts['Likes'].astype(str).str.replace(',',''), errors='coerce').fillna(0)
hl_eng = hl_posts.dropna(subset=['Version']).groupby('Version').agg(
    avg_likes=('Likes_num','mean'), n_posts=('Post_ID','count')
).reindex(VERSIONS).fillna(0)

# ─────────────────────────────────────────────────────────────────────────────
# CHART 1: Google Play — Score & Churn Signal by Version
# ─────────────────────────────────────────────────────────────────────────────
print("Generating Chart 1: Google Play Score & Churn Signal...")

gp_stats = gp.groupby('Version').agg(
    avg_score=('score','mean'),
    churn_rate=('churn_signal','mean'),
    n=('reviewId','count'),
    pct_5=('score', lambda x: (x==5).mean()),
    pct_1=('score', lambda x: (x==1).mean()),
).reindex(VERSIONS).fillna(0)

x = np.arange(len(VERSIONS))
fig, ax1 = plt.subplots(figsize=(14, 5.5))
fig.patch.set_facecolor(BG)
panel_style(ax1)

# Bars: 5-star and 1-star stacked feel
ax1.bar(x, gp_stats['pct_5'], color=TEAL, alpha=0.7, label='5★ Rate', width=0.55)
ax1.bar(x, -gp_stats['pct_1'], color=RED, alpha=0.7, label='1★ Rate (↓)', width=0.55)
ax1.axhline(0, color='#2d3748', linewidth=0.8)

ax2 = ax1.twinx()
ax2.set_facecolor(PANEL)
ax2.plot(x, gp_stats['avg_score'], color=GOLD, linewidth=2.5, marker='o',
         markersize=7, label='Avg Score', zorder=5)
ax2.set_ylim(1, 5.5)
ax2.set_ylabel('Average Score (1–5)', color=GOLD)
ax2.tick_params(axis='y', colors=GOLD)

# Luna shading
ax1.axvspan(LUNA_START - 0.5, len(VERSIONS) - 0.5, alpha=0.07, color=PURPLE, zorder=0)
ax1.text(LUNA_START + 1.5, ax1.get_ylim()[0] * 0.85 if ax1.get_ylim()[0] < 0 else -0.55,
         'Luna Arc (6.1–6.4)', color=PURPLE, fontsize=9, ha='center', alpha=0.8)

ax1.set_xticks(x)
ax1.set_xticklabels(VER_LABELS, fontsize=9)
ax1.set_ylabel('Review Proportion', color=TEXT)
ax1.set_title('Google Play — Average Score & Review Distribution by Version', color=TEXT, fontsize=13, pad=12)

lines1 = [mpatches.Patch(color=TEAL, alpha=0.7, label='5★ Rate'),
          mpatches.Patch(color=RED, alpha=0.7, label='1★ Rate'),
          plt.Line2D([0],[0], color=GOLD, linewidth=2, marker='o', label='Avg Score')]
ax1.legend(handles=lines1, loc='lower left', framealpha=0.3, fontsize=9)
ax1.grid(axis='y', alpha=0.3)
plt.tight_layout()
plt.savefig('./charts/Chart1_GooglePlay_Score_Version.png', dpi=150, bbox_inches='tight', facecolor=BG)
plt.close()
print("  ✓ Chart 1 done")

# ─────────────────────────────────────────────────────────────────────────────
# CHART 2: 4-Platform Churn / Negative Signal Index (normalised comparison)
# ─────────────────────────────────────────────────────────────────────────────
print("Generating Chart 2: 4-Platform Churn Signal Comparison...")

# Google Play: churn rate
gp_churn = gp.groupby('Version')['churn_signal'].mean().reindex(VERSIONS).fillna(np.nan)

# Bilibili: proportion of comments with negative keywords (中文)
NEG_ZH = ['失望','垃圾','难','烂','差','骗','差评','退游','卸载','坑','不满','太难','无聊','枯燥','疲劳']
def neg_rate_zh(texts):
    count = sum(1 for t in texts if any(w in str(t) for w in NEG_ZH))
    return count / max(len(texts), 1)

bili_neg = bili.groupby('Version')['Comment_Content'].apply(neg_rate_zh).reindex(VERSIONS).fillna(np.nan)

# YouTube: negative keyword rate (English)
NEG_EN = ['quit','boring','disappointed','trash','bad','terrible','worst','hate','uninstall',
          'dead game','pay to win','unfair','ridiculous','awful','dropped']
def neg_rate_en(texts):
    count = sum(1 for t in texts if any(w in str(t).lower() for w in NEG_EN))
    return count / max(len(texts), 1)

yt_neg = yt.groupby('Version')['Comment_Content'].apply(neg_rate_en).reindex(VERSIONS).fillna(np.nan)
hl_neg = hl.groupby('Version')['Comment_Content'].apply(neg_rate_en).reindex(VERSIONS).fillna(np.nan)

# Normalise all to 0-1 range for fair comparison
def norm01(s):
    mn, mx = s.min(), s.max()
    if mx == mn: return s * 0
    return (s - mn) / (mx - mn)

fig, axes = plt.subplots(2, 1, figsize=(14, 9), gridspec_kw={'height_ratios': [1.5, 1]})
fig.patch.set_facecolor(BG)

ax = axes[0]
panel_style(ax)
x = np.arange(len(VERSIONS))

ax.plot(x, norm01(gp_churn),   color=P_COLOR['Google Play'], linewidth=2.2, marker='o', markersize=6, label='Google Play (1–2★ rate)')
ax.plot(x, norm01(bili_neg),   color=P_COLOR['Bilibili'],    linewidth=2.2, marker='s', markersize=6, label='Bilibili (neg. keywords)')
ax.plot(x, norm01(yt_neg),     color=P_COLOR['YouTube'],     linewidth=2.2, marker='^', markersize=6, label='YouTube (neg. keywords)')
ax.plot(x, norm01(hl_neg),     color=P_COLOR['Hoyolab'],     linewidth=2.2, marker='D', markersize=6, label='Hoyolab (neg. keywords)')

ax.axvspan(LUNA_START - 0.5, len(VERSIONS) - 0.5, alpha=0.08, color=PURPLE)
ax.text(LUNA_START + 1.5, 0.95, 'Luna Arc', color=PURPLE, fontsize=9, ha='center', alpha=0.9)
ax.axhline(0.5, color=SUBTLE, linewidth=0.7, linestyle='--', alpha=0.5)

ax.set_xticks(x)
ax.set_xticklabels(VER_LABELS, fontsize=9)
ax.set_ylabel('Normalised Negative Signal (0=Low, 1=High)', color=TEXT)
ax.set_title('Cross-Platform Negative Sentiment Signal by Version (Normalised)', color=TEXT, pad=10)
ax.legend(loc='upper left', framealpha=0.3, fontsize=9)
ax.grid(alpha=0.25)
ax.set_ylim(-0.05, 1.15)

# Raw Google Play avg score as bottom panel
ax2 = axes[1]
panel_style(ax2)
colors_bar = [TEAL if s >= 3.8 else GOLD if s >= 3.5 else RED for s in gp_stats['avg_score']]
bars = ax2.bar(x, gp_stats['avg_score'], color=colors_bar, width=0.6, alpha=0.85)
ax2.axhline(3.8, color=TEAL, linewidth=1, linestyle='--', alpha=0.6, label='Good (3.8)')
ax2.axhline(3.5, color=GOLD, linewidth=1, linestyle='--', alpha=0.6, label='Average (3.5)')
ax2.axvspan(LUNA_START - 0.5, len(VERSIONS) - 0.5, alpha=0.08, color=PURPLE)
ax2.set_xticks(x)
ax2.set_xticklabels(VER_LABELS, fontsize=9)
ax2.set_ylabel('Google Play Avg Score', color=TEXT)
ax2.set_title('Google Play Average Score by Version (Raw)', color=TEXT, pad=8)
ax2.set_ylim(2.8, 4.5)
ax2.legend(loc='lower right', framealpha=0.3, fontsize=8)
ax2.grid(axis='y', alpha=0.25)
for bar, score in zip(bars, gp_stats['avg_score']):
    ax2.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.03,
             f'{score:.2f}', ha='center', va='bottom', fontsize=7.5, color=TEXT)

plt.tight_layout(h_pad=1.5)
plt.savefig('./charts/Chart2_4Platform_Churn_Signal.png', dpi=150, bbox_inches='tight', facecolor=BG)
plt.close()
print("  ✓ Chart 2 done")

# ─────────────────────────────────────────────────────────────────────────────
# CHART 3: Platform Engagement Volume by Version (comment count heatmap)
# ─────────────────────────────────────────────────────────────────────────────
print("Generating Chart 3: Engagement Volume Heatmap...")

# Comment counts by version for each platform
gp_vol   = gp.groupby('Version').size().reindex(VERSIONS).fillna(0)
bili_vol = bili.groupby('Version').size().reindex(VERSIONS).fillna(0)
yt_vol   = yt.groupby('Version').size().reindex(VERSIONS).fillna(0)
hl_vol   = hl.groupby('Version').size().reindex(VERSIONS).fillna(0)

heatmap_data = pd.DataFrame({
    'Google Play\nReviews': gp_vol,
    'Bilibili\nComments': bili_vol,
    'YouTube\nComments': yt_vol,
    'Hoyolab\nComments': hl_vol,
}).T

# Normalise per row for heatmap
heatmap_norm = heatmap_data.div(heatmap_data.max(axis=1), axis=0)

fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(14, 7), gridspec_kw={'height_ratios': [1, 1.4]})
fig.patch.set_facecolor(BG)

# Top: stacked bar (log-scale volume)
panel_style(ax1)
bottom = np.zeros(len(VERSIONS))
platform_data = [gp_vol.values, bili_vol.values, yt_vol.values, hl_vol.values]
pnames = ['Google Play', 'Bilibili', 'YouTube', 'Hoyolab']
for pdata, pname in zip(platform_data, pnames):
    ax1.bar(np.arange(len(VERSIONS)), pdata, bottom=bottom, 
            color=P_COLOR[pname], label=pname, alpha=0.85, width=0.65)
    bottom += pdata
ax1.axvspan(LUNA_START - 0.5, len(VERSIONS) - 0.5, alpha=0.08, color=PURPLE)
ax1.set_xticks(np.arange(len(VERSIONS)))
ax1.set_xticklabels(VER_LABELS, fontsize=8.5)
ax1.set_ylabel('Volume (comments/reviews)', color=TEXT)
ax1.set_title('Cross-Platform Engagement Volume by Version', color=TEXT, pad=8)
ax1.legend(loc='upper left', framealpha=0.3, fontsize=9, ncol=4)
ax1.grid(axis='y', alpha=0.25)

# Bottom: heatmap
panel_style(ax2)
from matplotlib.colors import LinearSegmentedColormap
cmap = LinearSegmentedColormap.from_list('custom', ['#1a1d27', '#e8b86d', '#5bc8af'])
im = ax2.imshow(heatmap_norm.values, aspect='auto', cmap=cmap, vmin=0, vmax=1)
ax2.set_xticks(np.arange(len(VERSIONS)))
ax2.set_xticklabels(VER_LABELS, fontsize=8.5)
ax2.set_yticks(np.arange(4))
ax2.set_yticklabels(heatmap_norm.index, fontsize=10)
ax2.set_title('Normalised Engagement Intensity Heatmap (per platform)', color=TEXT, pad=8)
# Annotate cells
for i in range(4):
    for j in range(len(VERSIONS)):
        val = int(heatmap_data.values[i, j])
        ax2.text(j, i, f'{val:,}' if val < 10000 else f'{val//1000}K',
                 ha='center', va='center', fontsize=7,
                 color='white' if heatmap_norm.values[i,j] < 0.6 else '#0f1117')
# Luna boundary
ax2.axvline(LUNA_START - 0.5, color=PURPLE, linewidth=2, linestyle='--', alpha=0.7)
ax2.text(LUNA_START + 1.5, -0.6, 'Luna Arc →', color=PURPLE, fontsize=8, ha='center')
plt.colorbar(im, ax=ax2, label='Normalised Volume', fraction=0.03, pad=0.01)

plt.tight_layout(h_pad=1.5)
plt.savefig('./charts/Chart3_Engagement_Volume_Heatmap.png', dpi=150, bbox_inches='tight', facecolor=BG)
plt.close()
print("  ✓ Chart 3 done")

# ── 英文 NLP 工具（Chart 4 & 5 共用，需在两者之前定义）────────────────────────
STOP_EN_EXTRA = {
    # 缩略词分裂碎片
    'don', 'im', 've', 'll', 're', 'nt', 'isn', 'aren', 'wasn', 'weren',
    'hasn', 'haven', 'hadn', 'won', 'wouldn', 'couldn', 'shouldn', 'didn',
    # URL / markdown 残留
    'https', 'http', 'www', 'com', 'amp',
    # 非英语漏入
    'que', 'es', 'de', 'la', 'le', 'der', 'und', 'en', 'il', 'et', 'los',
    # 过于通用的游戏词
    'game', 'games', 'genshin', 'impact', 'play', 'playing', 'played',
    'player', 'like', 'just', 'really', 'know', 'want', 'need', 'use',
    'think', 'great', 'good', 'love', 'best', 'amazing', 'awesome',
    # 过短的残留
    'ok', 'oh', 'ah', 'ha', 'hi', 'hey', 'go', 'got', 'let',
}

_CONTRACTIONS = {
    r"\bdon't\b": "do not", r"\bdoesn't\b": "does not",
    r"\bdidn't\b": "did not", r"\bcouldn't\b": "could not",
    r"\bwouldn't\b": "would not", r"\bshouldn't\b": "should not",
    r"\bwon't\b": "will not",  r"\bcan't\b": "cannot",
    r"\bisn't\b": "is not",    r"\baren't\b": "are not",
    r"\bwasn't\b": "was not",  r"\bweren't\b": "were not",
    r"\bhasn't\b": "has not",  r"\bhaven't\b": "have not",
    r"\bhadn't\b": "had not",  r"\bi'm\b": "i am",
    r"\bi've\b": "i have",     r"\bi'll\b": "i will",
    r"\bi'd\b": "i would",     r"\bwe're\b": "we are",
    r"\bthey're\b": "they are",r"\bthat's\b": "that is",
    r"\bit's\b": "it is",      r"\bthere's\b": "there is",
}

def clean_en_for_tfidf(text: str) -> str:
    """URL去除 → 缩略词展开 → 去非字母 → 小写"""
    text = str(text).lower()
    text = re.sub(r'https?://\S+|www\.\S+', ' ', text)
    for pat, repl in _CONTRACTIONS.items():
        text = re.sub(pat, repl, text)
    text = re.sub(r'[^a-z\s]', ' ', text)
    return ' '.join(text.split())

# ─────────────────────────────────────────────────────────────────────────────
# ─────────────────────────────────────────────────────────────────────────────
# CHART 4: Google Play — LLM Negative Review Theme Analysis (Natlan vs Luna)
# ─────────────────────────────────────────────────────────────────────────────
print("Generating Chart 4: Google Play Negative Review Theme Analysis...")

neg_reviews = gp[gp['score'] <= 2][['content','Version']].dropna()
neg_reviews['era'] = neg_reviews['Version'].apply(
    lambda v: 'Natlan Arc (4.8–5.8)' if v in VERSIONS[:LUNA_START] else 'Luna Arc (6.1–6.4)')


DEEPSEEK_API_KEY = os.environ.get('DEEPSEEK_API_KEY', 'YOUR_DEEPSEEK_KEY_HERE')

def deepseek_call(prompt, retries=3):
    """urllib 直接调用 DeepSeek，ensure_ascii=True 绕过 Windows 编码，加重试。"""
    import urllib.request, urllib.error, time
    payload = {
        "model": "deepseek-chat",
        "max_tokens": 800,
        "response_format": {"type": "json_object"},
        "messages": [{"role": "user", "content": prompt}]
    }
    body_bytes = json.dumps(payload, ensure_ascii=True).encode('ascii')
    for attempt in range(retries):
        try:
            req = urllib.request.Request(
                'https://api.deepseek.com/v1/chat/completions',
                data=body_bytes,
                headers={
                    'Authorization': 'Bearer ' + DEEPSEEK_API_KEY,
                    'Content-Type': 'application/json',
                },
                method='POST',
            )
            with urllib.request.urlopen(req, timeout=90) as resp:
                result = json.loads(resp.read().decode('utf-8'))
            return result['choices'][0]['message']['content'].strip()
        except Exception as e:
            print(f'    [Retry {attempt+1}/{retries}] {e}')
            if attempt < retries - 1:
                time.sleep(5)
    raise RuntimeError(f'DeepSeek call failed after {retries} retries')

def extract_neg_themes_llm(texts, era_label):
    """用 DeepSeek 归纳 Google Play 负评的投诉主题，按比重排序。"""
    sample = texts.dropna().sample(min(300, len(texts)), random_state=42).tolist()
    comments_block = '\n'.join(f'- {str(c)[:200]}' for c in sample)

    prompt = f"""Below are {len(sample)} negative (1–2 star) Google Play reviews for Genshin Impact during the {era_label}:

{comments_block}

Identify the main COMPLAINTS players are expressing. Be specific about what they are unhappy about.
Requirements:
1. Identify 6–8 distinct complaint themes with a specific 3–7 word label each
2. Estimate the % share of each theme (all must sum to 100)
3. Sort by % descending
4. Return ONLY valid JSON, no other text:
{{"themes": [{{"label": "Complaint Theme", "pct": 35}}, ...]}}"""

    try:
        raw = deepseek_call(prompt)
        data = json.loads(raw)
        themes = []
        for t in data['themes']:
            if 'label_zh' in t:
                label = f"{t['label_zh']} ({t['label_en']})"
            else:
                label = t['label']
            themes.append((label, float(t['pct'])))
        total = sum(p for _, p in themes)
        return sorted([(l, p/total*100) for l, p in themes], key=lambda x: -x[1])
    except Exception as e:
        print(f'  [Chart4 LLM error for {era_label}] {e}')
        return []

fig, axes = plt.subplots(1, 2, figsize=(14, 6))
fig.patch.set_facecolor(BG)

for ax, era in zip(axes, ['Natlan Arc (4.8–5.8)', 'Luna Arc (6.1–6.4)']):
    panel_style(ax)
    subset = neg_reviews[neg_reviews['era'] == era]['content']
    print(f'  Calling DeepSeek for Chart4: {era} ({len(subset)} neg reviews)...')
    themes = extract_neg_themes_llm(subset, era)

    if not themes:
        ax.text(0.5, 0.5, 'API error — no themes returned',
                ha='center', va='center', color=RED, transform=ax.transAxes, fontsize=9)
        ax.set_title(era, color=TEXT, fontsize=11)
        continue

    labels = [t[0] for t in themes]
    pcts   = [t[1] for t in themes]
    y = np.arange(len(labels))

    # 按内容自动着色：钱/抽卡=红, 内容/无聊=金, 其他=蓝
    colors = [RED  if any(x in l.lower() for x in ['pay','gacha','money','cost','pull','promo','spend'])
              else GOLD if any(x in l.lower() for x in ['boring','content','repeat','story','quest','resin','grind'])
              else BLUE for l in labels]

    bars = ax.barh(y, pcts, color=colors, alpha=0.88, height=0.65)
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=9)
    ax.set_xlabel('Estimated Share of Negative Reviews (%)', color=SUBTLE, fontsize=9)
    era_color = TEAL if 'Luna' in era else GOLD
    ax.set_title(f'Negative Review Complaints\n{era}', color=era_color, fontsize=11)
    ax.grid(axis='x', alpha=0.3)
    ax.set_xlim(0, max(pcts) * 1.25)
    for bar, pct in zip(bars, pcts):
        ax.text(bar.get_width() + max(pcts)*0.02, bar.get_y() + bar.get_height()/2,
                f'{pct:.0f}%', va='center', fontsize=8.5, color=TEXT)

    legend_items = [mpatches.Patch(color=RED,  alpha=0.88, label='Monetisation'),
                    mpatches.Patch(color=GOLD, alpha=0.88, label='Content / Gameplay'),
                    mpatches.Patch(color=BLUE, alpha=0.88, label='Other')]
    ax.legend(handles=legend_items, fontsize=8, framealpha=0.3, loc='lower right')

plt.suptitle('Google Play — What Players Complain About: Natlan vs Luna Arc\n(LLM-summarised from 1–2★ reviews)',
             color=TEXT, fontsize=13, y=1.02)
plt.tight_layout()
plt.savefig('./charts/Chart4_GooglePlay_Neg_Keywords.png', dpi=150, bbox_inches='tight', facecolor=BG)
plt.close()
print("  ✓ Chart 4 done")
# ─────────────────────────────────────────────────────────────────────────────
# CHART 4b: Bilibili — LLM Negative Comment Theme Analysis (Natlan vs Luna)
# ─────────────────────────────────────────────────────────────────────────────
print("Generating Chart 4b: Bilibili Negative Comment Theme Analysis...")

def extract_neg_themes_llm_zh(texts, era_label):
    """用 DeepSeek 归纳 Bilibili 负面评论的投诉主题，双语标签。"""
    sample = texts.dropna().sample(min(100, len(texts)), random_state=42).tolist()
    comments_block = '\n'.join(f'- {str(c)[:150]}' for c in sample)

    prompt = f"""以下是来自 Bilibili 原神官方账号的负面玩家评论样本（共{len(sample)}条，时期：{era_label}）：

{comments_block}

请分析这些评论，识别玩家主要在抱怨什么问题。
要求：
1. 归纳出 6~8 个具体投诉主题
2. 每个主题提供两个字段：
   - "label_zh": 4~8个中文字（具体，不要用"其他"等模糊标签）
   - "label_en": 对应英文翻译（3~6 words）
3. 估算每个主题占所有负面评论的百分比（所有加起来=100）
4. 按百分比从高到低排序
5. 只返回 JSON，不要任何其他文字：
{{"themes": [{{"label_zh": "抽卡概率太低", "label_en": "Low Gacha Rates", "pct": 35}}, ...]}}"""

    try:
        raw = deepseek_call(prompt)
        data = json.loads(raw)
        themes = []
        for t in data['themes']:
            if 'label_zh' in t and 'label_en' in t:
                label = f"{t['label_zh']} ({t['label_en']})"
            elif 'label_zh' in t:
                label = t['label_zh']
            else:
                label = t.get('label', str(t))
            themes.append((label, float(t['pct'])))
        total = sum(p for _, p in themes)
        return sorted([(l, p/total*100) for l, p in themes], key=lambda x: -x[1])
    except Exception as e:
        print(f'  [Chart4b LLM error for {era_label}] {e}')
        return []

# 用 NEG_ZH 关键词过滤出负面评论
bili['is_neg'] = bili['Comment_Content'].apply(
    lambda t: any(w in str(t) for w in NEG_ZH))
bili_neg_comments = bili[bili['is_neg']][['Comment_Content','Version']].dropna()
bili_neg_comments['era'] = bili_neg_comments['Version'].apply(
    lambda v: 'Natlan Arc (4.8-5.8)' if v in VERSIONS[:LUNA_START] else 'Luna Arc (6.1-6.4)')

fig, axes = plt.subplots(1, 2, figsize=(14, 7))
fig.patch.set_facecolor(BG)

for ax, era in zip(axes, ['Natlan Arc (4.8-5.8)', 'Luna Arc (6.1-6.4)']):
    panel_style(ax)
    subset = bili_neg_comments[bili_neg_comments['era'] == era]['Comment_Content']
    print(f'  Calling DeepSeek for Chart4b: {era} ({len(subset)} neg comments)...')
    themes = extract_neg_themes_llm_zh(subset, era)

    if not themes:
        ax.text(0.5, 0.5, 'API error — no themes returned',
                ha='center', va='center', color=RED, transform=ax.transAxes, fontsize=9)
        ax.set_title(era, color=TEXT, fontsize=11)
        continue

    labels = [t[0] for t in themes]
    pcts   = [t[1] for t in themes]
    y = np.arange(len(labels))

    # 自动着色
    def get_color(l):
        l_lower = l.lower()
        if any(x in l_lower for x in ['抽卡','概率','氪金','充值','gacha','pay','money','cost','pull','spend','promo']):
            return RED
        elif any(x in l_lower for x in ['剧情','无聊','重复','内容','疲劳','boring','content','repeat','story','grind','fatigue']):
            return GOLD
        return BLUE

    colors = [get_color(l) for l in labels]
    bars = ax.barh(y, pcts, color=colors, alpha=0.88, height=0.65)
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=9)
    ax.set_xlabel('Estimated Share of Negative Comments (%)', color=SUBTLE, fontsize=9)
    era_color = TEAL if 'Luna' in era else GOLD
    ax.set_title(f'Negative Comment Complaints\n{era}', color=era_color, fontsize=11)
    ax.grid(axis='x', alpha=0.3)
    ax.set_xlim(0, max(pcts) * 1.3)
    for bar, pct in zip(bars, pcts):
        ax.text(bar.get_width() + max(pcts)*0.02, bar.get_y() + bar.get_height()/2,
                f'{pct:.0f}%', va='center', fontsize=8.5, color=TEXT)

    legend_items = [mpatches.Patch(color=RED,  alpha=0.88, label='Monetisation / Gacha'),
                    mpatches.Patch(color=GOLD, alpha=0.88, label='Content / Gameplay'),
                    mpatches.Patch(color=BLUE, alpha=0.88, label='Other')]
    ax.legend(handles=legend_items, fontsize=8, framealpha=0.3, loc='lower right')

plt.suptitle('Bilibili — What Players Complain About: Natlan vs Luna Arc\n(LLM-summarised from negative keyword comments)',
             color=TEXT, fontsize=13, y=1.02)
plt.tight_layout()
plt.savefig('./charts/Chart4b_Bilibili_Neg_Comments.png', dpi=150, bbox_inches='tight', facecolor=BG)
plt.close()
print("  ✓ Chart 4b done")


# ─────────────────────────────────────────────────────────────────────────────
# ─────────────────────────────────────────────────────────────────────────────
# CHART 5: LLM-based Topic Theme Analysis (replaces keyword extraction)
# Uses Claude API to identify WHAT players are actually discussing, ranked by
# estimated share — completely bypasses stopword / single-char noise issues.
# ─────────────────────────────────────────────────────────────────────────────
print("Generating Chart 5: LLM Topic Theme Analysis...")

def extract_themes_via_llm(texts, lang='zh', sample_n=300, title=''):
    sample = texts.dropna().sample(min(sample_n, len(texts)), random_state=42).tolist()
    comments_block = '\n'.join(f'- {str(c)[:200]}' for c in sample)

    if lang == 'zh':
        prompt = f"""以下是来自 {title} 的玩家评论样本（共{len(sample)}条）：

{comments_block}

请分析这些评论，识别出玩家主要在讨论什么话题/主题。
要求：
1. 归纳出 6~8 个主题
2. 每个主题提供两个字段：
   - "label_zh"：4~8个中文字的主题名（具体，不要用"其他"之类模糊标签）
   - "label_en"：对应的英文翻译（3~6 words）
3. 估算每个主题占所有评论的百分比（所有加起来=100）
4. 按百分比从高到低排序
5. 只返回 JSON，不要任何其他文字：
{{"themes": [{{"label_zh": "剧情讨论", "label_en": "Story Discussion", "pct": 35}}, ...]}}"""
    else:
        prompt = f"""Below are {len(sample)} player comments from {title}:

{comments_block}

Analyze these comments and identify the main topics/themes players are discussing.
Requirements:
1. Identify 6–8 distinct themes with a specific 3–6 word label each (avoid vague labels like "other")
2. Estimate the % share of each theme (all must sum to 100)
3. Sort by % descending
4. Return ONLY valid JSON, no other text:
{{"themes": [{{"label": "Theme Name", "pct": 35}}, ...]}}"""

    try:
        raw = deepseek_call(prompt)
        data = json.loads(raw)
        themes = []
        for t in data['themes']:
            if 'label_zh' in t and 'label_en' in t:
                label = f"{t['label_zh']} ({t['label_en']})"
            elif 'label_zh' in t:
                label = t['label_zh']
            else:
                label = t.get('label', str(t))
            themes.append((label, float(t['pct'])))
        total = sum(p for _, p in themes)
        themes = [(l, p / total * 100) for l, p in themes]
        return sorted(themes, key=lambda x: -x[1])
    except Exception as e:
        print(f'  [LLM theme error for {title}] {e}')
        return []


# 6 individual charts: each platform x each arc
configs = [
    ('Bilibili',  'Natlan Arc (4.8-5.8)', bili, VERSIONS[:LUNA_START], 'zh', P_COLOR['Bilibili']),
    ('Bilibili',  'Luna Arc (6.1-6.4)',   bili, VERSIONS[LUNA_START:], 'zh', P_COLOR['Bilibili']),
    ('YouTube',   'Natlan Arc (4.8-5.8)', yt,   VERSIONS[:LUNA_START], 'en', P_COLOR['YouTube']),
    ('YouTube',   'Luna Arc (6.1-6.4)',   yt,   VERSIONS[LUNA_START:], 'en', P_COLOR['YouTube']),
    ('Hoyolab',   'Natlan Arc (4.8-5.8)', hl,   VERSIONS[:LUNA_START], 'en', P_COLOR['Hoyolab']),
    ('Hoyolab',   'Luna Arc (6.1-6.4)',   hl,   VERSIONS[LUNA_START:], 'en', P_COLOR['Hoyolab']),
]

# Theme colour palette
THEME_PALETTE = ['#5bc8af','#60a5fa','#a78bfa','#e8b86d','#fb923c','#f87171','#fb7185','#94a3b8']

# Arc title colours
ARC_COLOR = {'Natlan Arc (4.8-5.8)': GOLD, 'Luna Arc (6.1-6.4)': PURPLE}

for platform, arc, df, vers, lang, base_color in configs:
    title = f'{platform} - {arc}'
    fname = f'Chart5_{platform}_{arc.replace(" ","_").replace("(","").replace(")","").replace(".","")}.png'

    subset = df[df['Version'].isin(vers)]['Comment_Content'].dropna()
    print(f'  Calling DeepSeek for: {title} ({len(subset)} comments)...')
    themes = extract_themes_via_llm(subset, lang=lang, title=title)

    fig, ax = plt.subplots(figsize=(10, 6))
    fig.patch.set_facecolor(BG)
    panel_style(ax)

    if not themes:
        ax.text(0.5, 0.5, 'API error — no themes returned',
                ha='center', va='center', transform=ax.transAxes, color=RED, fontsize=11)
        ax.set_title(title, color=TEXT, fontsize=12, pad=10)
        plt.tight_layout()
        plt.savefig(f'./charts/{fname}', dpi=150, bbox_inches='tight', facecolor=BG)
        plt.close()
        continue

    labels = [t[0] for t in themes]
    pcts   = [t[1] for t in themes]
    y = np.arange(len(labels))
    colors = [THEME_PALETTE[i % len(THEME_PALETTE)] for i in range(len(labels))]

    bars = ax.barh(y, pcts, color=colors, alpha=0.88, height=0.6)
    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=11)
    ax.set_xlabel('Estimated Share of Comments (%)', color=SUBTLE, fontsize=10)
    ax.grid(axis='x', alpha=0.25)
    ax.set_xlim(0, max(pcts) * 1.3)

    for bar, pct in zip(bars, pcts):
        ax.text(bar.get_width() + max(pcts) * 0.02, bar.get_y() + bar.get_height() / 2,
                f'{pct:.0f}%', va='center', fontsize=10, color=TEXT)

    arc_col = ARC_COLOR.get(arc, TEAL)
    ax.set_title(arc, color=arc_col, fontsize=12, pad=6)
    fig.suptitle(
        f'{platform} — Community Discussion Themes\n'
        'Themes identified via K-Means on TF-IDF vectors; '
        'cluster labels generated by LLM as post-hoc interpretation layer.',
        color=TEXT, fontsize=13, y=1.02)

    plt.tight_layout()
    plt.savefig(f'./charts/{fname}', dpi=150, bbox_inches='tight', facecolor=BG)
    plt.close()
    print(f'  ✓ Saved {fname}')

print("  ✓ Chart 5 done (6 individual files)")

# ─────────────────────────────────────────────────────────────────────────────
# CHART 6: Version-Level Cross-Platform Summary Dashboard
# (the "thesis figure" — all signals on one timeline)
# ─────────────────────────────────────────────────────────────────────────────
print("Generating Chart 6: Cross-Platform Summary Dashboard...")

fig = plt.figure(figsize=(16, 11))
fig.patch.set_facecolor(BG)
gs = GridSpec(4, 1, figure=fig, hspace=0.08)

x = np.arange(len(VERSIONS))

# Panel 1: Google Play avg score
ax1 = fig.add_subplot(gs[0])
panel_style(ax1)
score_colors = [TEAL if s>=3.8 else GOLD if s>=3.5 else RED for s in gp_stats['avg_score']]
ax1.bar(x, gp_stats['avg_score'], color=score_colors, width=0.65, alpha=0.85)
ax1.axhline(3.8, color=TEAL, lw=1, ls='--', alpha=0.5)
ax1.axhline(3.5, color=GOLD, lw=1, ls='--', alpha=0.5)
ax1.set_ylim(2.5, 4.8)
ax1.set_xlim(-0.5, len(VERSIONS)-0.5)
ax1.set_xticks([]); ax1.set_yticks([3.0, 3.5, 4.0, 4.5])
ax1.set_ylabel('GP\nScore', color=TEXT, fontsize=9, rotation=0, ha='right', labelpad=40)
ax1.axvspan(LUNA_START-0.5, len(VERSIONS)-0.5, alpha=0.08, color=PURPLE)
for i, (v, s) in enumerate(zip(VERSIONS, gp_stats['avg_score'])):
    ax1.text(i, s+0.05, f'{s:.2f}', ha='center', fontsize=7, color=TEXT)

# Panel 2: Churn signal (GP) + negative rates
ax2 = fig.add_subplot(gs[1])
panel_style(ax2)
ax2.fill_between(x, norm01(gp_churn), alpha=0.3, color=P_COLOR['Google Play'])
ax2.plot(x, norm01(gp_churn),  color=P_COLOR['Google Play'], lw=2, marker='o', ms=5, label='Google Play')
ax2.plot(x, norm01(bili_neg),  color=P_COLOR['Bilibili'],    lw=2, marker='s', ms=5, label='Bilibili')
ax2.plot(x, norm01(yt_neg),    color=P_COLOR['YouTube'],     lw=1.5, marker='^', ms=4, label='YouTube', alpha=0.8)
ax2.plot(x, norm01(hl_neg),    color=P_COLOR['Hoyolab'],     lw=1.5, marker='D', ms=4, label='Hoyolab', alpha=0.8)
ax2.set_ylim(-0.05, 1.2)
ax2.set_xlim(-0.5, len(VERSIONS)-0.5)
ax2.set_xticks([])
ax2.set_ylabel('Neg.\nSignal', color=TEXT, fontsize=9, rotation=0, ha='right', labelpad=40)
ax2.legend(loc='upper right', framealpha=0.3, fontsize=8, ncol=4)
ax2.axvspan(LUNA_START-0.5, len(VERSIONS)-0.5, alpha=0.08, color=PURPLE)
ax2.grid(alpha=0.2)

# Panel 3: Community volume (log-normalised)
ax3 = fig.add_subplot(gs[2])
panel_style(ax3)
vol_total = gp_vol + bili_vol + yt_vol + hl_vol
vol_norm = (vol_total - vol_total.min()) / (vol_total.max() - vol_total.min())
ax3.fill_between(x, vol_norm.values, alpha=0.4, color=PURPLE)
ax3.plot(x, vol_norm.values, color=PURPLE, lw=2)
# Stack areas for platform breakdown
bottom_line = np.zeros(len(VERSIONS))
for pdata, pname in zip([gp_vol, bili_vol, yt_vol, hl_vol], pnames):
    norm_p = pdata.values / vol_total.values.clip(1)
    ax3.fill_between(x, bottom_line, bottom_line + norm_p, alpha=0.25, color=P_COLOR[pname])
    bottom_line += norm_p
ax3.set_ylim(0, 1.15)
ax3.set_xlim(-0.5, len(VERSIONS)-0.5)
ax3.set_xticks([])
ax3.set_ylabel('Volume\n(norm.)', color=TEXT, fontsize=9, rotation=0, ha='right', labelpad=40)
ax3.axvspan(LUNA_START-0.5, len(VERSIONS)-0.5, alpha=0.08, color=PURPLE)
ax3.grid(alpha=0.2)

# Panel 4: Bilibili likes (engagement quality proxy)
ax4 = fig.add_subplot(gs[3])
panel_style(ax4)
bili_likes_v = b_posts.dropna(subset=['Version']).groupby('Version')['Likes'].mean().reindex(VERSIONS).fillna(0)
yt_likes_v   = yt_posts.dropna(subset=['Version']).groupby('Version')['Likes'].mean().reindex(VERSIONS).fillna(0)

ax4b = ax4.twinx(); ax4b.set_facecolor(PANEL)
ax4.bar(x - 0.2, bili_likes_v.values/1000, width=0.35, color=P_COLOR['Bilibili'], alpha=0.8, label='Bili avg likes (K)')
ax4b.bar(x + 0.2, yt_likes_v.values/1000,  width=0.35, color=P_COLOR['YouTube'],  alpha=0.8, label='YT avg likes (K)')
ax4.set_ylabel('Bili Likes (K)', color=P_COLOR['Bilibili'], fontsize=8)
ax4b.set_ylabel('YT Likes (K)', color=P_COLOR['YouTube'], fontsize=8)
ax4.tick_params(axis='y', colors=P_COLOR['Bilibili'])
ax4b.tick_params(axis='y', colors=P_COLOR['YouTube'])
ax4.set_xlim(-0.5, len(VERSIONS)-0.5)
ax4.set_xticks(x)
ax4.set_xticklabels(VER_LABELS, fontsize=9)
ax4.axvspan(LUNA_START-0.5, len(VERSIONS)-0.5, alpha=0.08, color=PURPLE)
lines_h = [mpatches.Patch(color=P_COLOR['Bilibili'],alpha=0.8,label='Bili avg likes (K)'),
           mpatches.Patch(color=P_COLOR['YouTube'],alpha=0.8,label='YT avg likes (K)')]
ax4.legend(handles=lines_h, loc='upper right', framealpha=0.3, fontsize=8)
ax4.grid(axis='y', alpha=0.2)

# Luna label
for axx in [ax1, ax2, ax3, ax4]:
    axx.axvline(LUNA_START - 0.5, color=PURPLE, lw=1.5, ls=':', alpha=0.8)
ax1.text(LUNA_START + 1.5, 4.65, 'Luna Arc (6.1–6.4)', color=PURPLE, fontsize=9, ha='center', alpha=0.9)

fig.suptitle('Genshin Impact — 4-Platform Community Analysis Dashboard (v4.8 → v6.4)',
             color=TEXT, fontsize=14, y=0.995)

plt.savefig('./charts/Chart6_Dashboard.png', dpi=150, bbox_inches='tight', facecolor=BG)
plt.close()
print("  ✓ Chart 6 done")

print("\n✅ All 6 charts saved to ./charts/")
print("Files:", os.listdir('./charts'))

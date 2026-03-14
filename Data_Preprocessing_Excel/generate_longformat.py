
import pandas as pd
import re
from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

# ── CONFIG ───────────────────────────────────────────────
INPUT_FILE  = 'Customer_Profile_Tableau.xlsx'
OUTPUT_FILE = 'Customer_Profile_Tableau_LongFormat.xlsx'

# ── 多选列定义 ────────────────────────────────────────────

# Active 多选列 + 保留的 ID 列
ACTIVE_MULTI_COLS = [
    'Watch_Motivation',
    'Why_Not_Watch',
    'Content_Enjoyed',
    'Why_Challenge_Abyss',
    'Why_Not_Challenge_Abyss',
    'Pull_Factors',
    'Stay_Motivated',
    'Desired_Improvements',
    'Why_Other_HoYoverse',
    'Why_Only_Genshin',
    'HoYoverse_Games_Playing',
    'NonHoYoverse_Games',   # ✅ 新增
]

# Churn 多选列
CHURN_MULTI_COLS = [
    'Why_Not_Playing',
    'Why_Stop_Watch',
    'Why_Not_Return',
    'Why_Other_HoYoverse',
    'Why_Stop_HoYoverse',
    'Encourage_Return',
    'HoYoverse_Games_Playing',
    'NonHoYoverse_Games',   # ✅ 新增
]

# ── 选项清理字典（针对 NonHoYoverse_Games 逗号切断问题）────
# 左边 = 被逗号切断后的残缺片段，右边 = 修正后的完整名称
# None = 垃圾数据，直接丢弃
OPTION_CLEAN_MAP = {
    # ── Why_Not_Playing 碎片修复 ──────────────────────────
    'Exploration feels tiring':                 'Exploration feels tiring, rewards not worth the effort',
    'rewards not worth the effort':             'Exploration feels tiring, rewards not worth the effort',
    'Didnt get the character I wanted':         "Didn't get the character I wanted / ran out of Primogems",
    'ran out of Primogems':                     "Didn't get the character I wanted / ran out of Primogems",
    'Quests not fully voiced':                  'Quests not fully voiced / lost interest',
    'lost interest':                            'Quests not fully voiced / lost interest',
    # ── Why_Challenge_Abyss 碎片修复 ──────────────────────
    'For self-challenge / I enjoy the combat. (': 'For self-challenge / I enjoy the combat',
    # ── Why_Not_Challenge_Abyss 碎片修复 ──────────────────
    'My character levels were too low':         "My character levels were too low / I didn't want to struggle",
    'I didnt want to struggle':                 "My character levels were too low / I didn't want to struggle",
    "I didn't want to struggle":                "My character levels were too low / I didn't want to struggle",
    'I didnt have a team suitable for the challenge': "I didn't have a team suitable for the challenge",
    # ── Why_Not_Watch 碎片修复 ──────────────────────────────
    'focus only on gameplay':                    'No time to follow news, focus only on gameplay',
    'No time to follow news':                    'No time to follow news, focus only on gameplay',
    'Spending pressure (gacha':                 'Spending pressure (gacha, monetization)',
    'monetization)':                            'Spending pressure (gacha, monetization)',
    'Disappointed with HoYoverse as a company (e.g.': 'Disappointed with HoYoverse as a company',
    ' decisions':                               None,
    ' communication':                           None,
    ' player treatment). / /HoYoverse':         None,
    'Switched to other games (e.g.':            'Switched to other games (e.g., Wuthering Waves)',
    ' Wuthering Waves or other non-HoYoverse games)': 'Switched to other games (e.g., Wuthering Waves)',
    # Why_Stop_HoYoverse — 还没修好的残缺片段
    'Switched to other games (e.g':             'Switched to other games (e.g., Wuthering Waves)',
    'Wuthering Waves or other non-HoYoverse games)': 'Switched to other games (e.g., Wuthering Waves)',
    'Disappointed with HoYoverse as a company (e.g': 'Disappointed with HoYoverse as a company',
    'decisions':                                None,
    'communication':                            None,
    'player treatment). / /HoYoverse':          None,
    # ── NonHoYoverse_Games 碎片修复 ──────────────────────
    'GFL (2':                               "Girls' Frontline 2",
    'Honkai-like games (e.g.':              'Honkai-like Games',
    'Honkai-like games (e.g':              'Honkai-like Games',    # 新碎片
    'Punishing: Gray Raven':                'Honkai-like Games',
    'Uma':                                  'Uma Musume',
    'Una Musume':                           'Uma Musume',
    'Umamusume Pretty Derby':               'Uma Musume',
    'Umamusume: Pretty Derby':              'Uma Musume',
    'Fate/Grand OrderFGO':                  'Fate/Grand Order',
    'Open-world ARPGs ARPG':               'Open-world ARPGs',
    'Gacha RPGs from other developers RPG': 'Other Gacha RPGs',
    '1999':                                 'Reverse: 1999',
    '1999)':                                'Reverse: 1999',       # 碎片
    'ZZZ':                                  'Zenless Zone Zero',
    # 自由填写 → 归类
    'infold (love and deepspace)':          'Love and Deepspace',
    'Otome game: Love and Deepspace':       'Love and Deepspace',
    'MinecraftClash of Clans':              'Others',
    'MapleSEA':                             'Others',
    'MapleStorySEA (PC only game)':         'Others',
    'Honor of King':                        'Honor of Kings',
    'sd gundam':                            'Others',
    'Forza Horizon':                        'Others',
    'Oh My Anne':                           'Others',
    'Roblox - Bee Swarm Simulators':        'Others',
    'TEKKEN':                               'Others',
    'Duent night abyss':                    'Others',
    'PTCGP':                                'Others',
    'Final Fantasy franchise':              'Others',
    'Tomb Raider franchise':                'Others',
    'nintendo games':                       'Others',
    'play station games':                   'Others',
    'chess.com':                            None,
    'phigros':                              'Others',
    'homescape':                            'Others',
    'GTA Online':                           'Others',
    'PokemonZA':                            'Others',
    'Asphalt unite':                        'Others',
    'MLBB':                                 'Others',
    'Not at the moment':                    None,
    'No':                                   None,
    'no':                                   None,
    'One gacha game to focus on is enough. Genshin only used 5% of my gaming time': None,
    'ZZZ':                                  'Zenless Zone Zero',
    # 垃圾数据
    'btw your grouping here is bad':        None,
    'either use category OR game name':     None,
    'not both':                             None,
    'In the future I\'ll maybe play silver palace': None,
    'DNA':                                  None,
    'Chess':                                None,
    '400)':                                 None,   # 受访者乱填
}

# ── 分隔符规则 ────────────────────────────────────────────
# 大多数 survey 选项以句号结尾，选项之间用 "., " 分隔（正确方式）
# 游戏名列表没有句号，直接用普通逗号分隔
COMMA_ONLY_COLS = {
    # ── Active — 普通逗号分隔（选项本身无逗号，无句号）──────────
    'HoYoverse_Games_Playing',
    'NonHoYoverse_Games',
    'Content_Enjoyed',
    'Watch_Motivation',
    'Why_Not_Watch',
    'Pull_Factors',
    'Why_Challenge_Abyss',      # 选项有句号但用 ". , " 而非 "., "
    'Why_Not_Challenge_Abyss',
    # ── Churn — 普通逗号分隔 ──────────────────────────────────
    'Why_Not_Playing',
    'Why_Stop_HoYoverse',
}

# ID 列 — 保留作为 context/filter 用
ACTIVE_ID_COLS = ['Player_Status', 'Age', 'Gender', 'Play_Duration', 'Play_Status']
CHURN_ID_COLS  = ['Player_Status', 'Age', 'Gender', 'Play_Duration', 'Platform']


# ── HELPER ───────────────────────────────────────────────

def to_long_format(df, multi_cols, id_cols):
    """
    把多选列 explode 成 long format。

    原始格式（一行多个选项）:
        Row 1 | Content_Enjoyed = "Exploring new regions, Story quests & characters"

    Long format（每个选项一行）:
        Row 1 | Question = "Content_Enjoyed" | Option = "Exploring new regions"
        Row 1 | Question = "Content_Enjoyed" | Option = "Story quests & characters"

    Parameters:
        df         : DataFrame（原始 sheet）
        multi_cols : list of str，要 explode 的多选列名
        id_cols    : list of str，要保留的 context 列（用于 Tableau filter）

    Returns:
        long_df : 合并所有多选列的 long format DataFrame
    """
    long_frames = []

    for col in multi_cols:
        if col not in df.columns:
            print(f"  ⚠️  Column not found, skipped: {col}")
            continue

        # 只取 ID 列 + 当前多选列
        temp = df[id_cols + [col]].copy()

        # ✅ 核心修复：选择正确的分隔符
        # 游戏名列表（无句号）→ 普通逗号分割
        # 其他 survey 选项（句号结尾）→ 用 "., " 分割，避免选项内的逗号被误切
        if col in COMMA_ONLY_COLS:
            # ✅ 先替换选项内部含逗号的已知游戏名，避免被误切
            PROTECT_MAP = {
                'Honkai-like games (e.g., Punishing: Gray Raven': 'Honkai-like Games',
                ' Punishing: Gray Raven': None,  # 切出来的碎片 → 丢弃
            }
            def comma_split(x):
                if str(x) in ('nan', 'None', ''):
                    return []
                s = str(x)
                # 保护含逗号的游戏名
                s = s.replace('Honkai-like games (e.g., Punishing: Gray Raven', 'HONKAILIKE_PLACEHOLDER')
                # 保护含逗号的 Why_Not_Challenge_Abyss 选项
                s = s.replace("My character levels were too low, I didn't want to struggle", 'LOWLEVEL_PLACEHOLDER')
                # 保护括号内的中文（中文逗号 ，不影响，但英文逗号在括号里要保护）
                import re
                # 去掉括号内的中文说明 (xxx) 避免影响分割
                s = re.sub(r'\s*\([^)]*[\u4e00-\u9fff][^)]*\)', '', s)
                parts = [p.strip() for p in s.split(',') if p.strip()]
                result = []
                for p in parts:
                    p = p.replace('HONKAILIKE_PLACEHOLDER', 'Honkai-like Games')
                    p = p.replace('LOWLEVEL_PLACEHOLDER', "My character levels were too low, I didn't want to struggle")
                    # 清理末尾句号
                    p = p.rstrip('.').strip()
                    if p:
                        result.append(p)
                return result
            temp[col] = temp[col].astype(str).apply(comma_split)
        else:
            def normalize_and_split(x):
                import re
                if str(x) in ('nan', 'None', ''):
                    return []
                s = str(x)
                # ✅ 先保护 "e.g., " 和 "i.e., " 不被误切
                s = s.replace('e.g., ', 'EG_PLACEHOLDER ')
                s = s.replace('i.e., ', 'IE_PLACEHOLDER ')
                # ✅ 预处理：统一各种 separator 变体 → 标准 "., "
                s = re.sub(r'\.\s*/\s*,\s*', '., ', s)      # ". /, " → "., "
                s = re.sub(r'\.\s+,\s*', '., ', s)           # ". , "  → "., "
                s = re.sub(r'\.\s+\d+\)?\s*,\s*', '., ', s) # ". 10), " → "., "
                s = re.sub(r'\.\s*\([^)]+\)\s*,\s*', '., ', s) # ". ( 160120 ), " → "., "
                # 末尾垃圾清理
                s = re.sub(r'\.\s*/?\s*$', '', s)
                s = re.sub(r'\.\s+\d+\)?\s*$', '', s)
                s = re.sub(r'\.\s*\([^)]+\)\s*$', '', s)
                # ✅ 分割
                parts = [part.strip().rstrip('.').strip()
                         for part in s.split('., ')
                         if part.strip()]
                # ✅ 还原 placeholder
                parts = [p.replace('EG_PLACEHOLDER ', 'e.g., ')
                          .replace('IE_PLACEHOLDER ', 'i.e., ')
                         for p in parts]
                return parts
            temp[col] = temp[col].astype(str).apply(normalize_and_split)

        # Explode — 每个选项变成独立一行
        exploded = temp.explode(col)

        # 清理空白
        exploded[col] = exploded[col].astype(str).str.strip()

        # ✅ Regex 清理尾巴垃圾（针对 Encourage_Return 等选项的 form 编号残留）
        # 移除：" /"、" 10)"、" 10 "、"( 160120 )"、" improve combat" 等
        import re
        def clean_trailing(val):
            if not isinstance(val, str):
                return val
            val = re.sub(r'\s*/\s*$', '', val)           # 末尾 " /"
            val = re.sub(r'\s+\d+\)?\s*$', '', val)      # 末尾 " 10)" 或 " 10"
            val = re.sub(r'\s*\([\s\d]+\)\s*$', '', val) # 末尾 "( 160120 )"
            val = val.strip().rstrip('.')                  # 末尾多余句号
            return val.strip()
        exploded[col] = exploded[col].map(clean_trailing)

        # 去掉空值和 'nan'
        exploded = exploded[
            exploded[col].notna() &
            (exploded[col] != '') &
            (exploded[col] != 'nan')
        ]

        # ✅ 应用选项清理字典（修正 COMMA_ONLY_COLS 的残缺片段 + 丢弃垃圾数据）
        exploded[col] = exploded[col].map(
            lambda x: OPTION_CLEAN_MAP.get(x, x)
        )
        # 丢弃被标记为 None 的垃圾选项
        exploded = exploded[exploded[col].notna()]

        # ✅ 去除同一受访者内的重复选项
        exploded = exploded.drop_duplicates()

        # 重命名为通用列名
        exploded = exploded.rename(columns={col: 'Option'})
        exploded['Question'] = col   # 记录来源问题

        long_frames.append(exploded)

    if not long_frames:
        return pd.DataFrame()

    # 合并所有多选列的 long format
    long_df = pd.concat(long_frames, ignore_index=True)

    # 调整列顺序：ID 列在前，Question 和 Option 在后
    col_order = id_cols + ['Question', 'Option']
    return long_df[col_order]


# ── EXCEL STYLING ─────────────────────────────────────────

def style_sheet(ws, header_color):
    """Apply colour-coded header + alternating rows to a worksheet."""
    border = Border(
        bottom=Side(style='thin', color='CCCCCC'),
        right =Side(style='thin', color='CCCCCC')
    )
    header_fill = PatternFill('solid', start_color=header_color)
    header_font = Font(bold=True, color='FFFFFF', name='Calibri', size=10)

    # Header row
    for cell in ws[1]:
        cell.font      = header_font
        cell.fill      = header_fill
        cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        cell.border    = border
    ws.row_dimensions[1].height = 40

    # Data rows — alternating colour
    for ri, row in enumerate(ws.iter_rows(min_row=2), start=2):
        bg = PatternFill('solid', start_color='F5F5F5' if ri % 2 == 0 else 'FFFFFF')
        for cell in row:
            cell.font      = Font(name='Calibri', size=10)
            cell.fill      = bg
            cell.alignment = Alignment(vertical='center')
            cell.border    = border

    # Auto column width
    for col in ws.columns:
        ltr = get_column_letter(col[0].column)
        max_len = max((len(str(c.value)) if c.value else 0) for c in col)
        ws.column_dimensions[ltr].width = min(max(max_len * 0.8, 12), 50)

    ws.freeze_panes = 'B2'


# ── MAIN ─────────────────────────────────────────────────

if __name__ == '__main__':

    # Load input file
    print(f"Reading: {INPUT_FILE}")
    sheets = pd.read_excel(INPUT_FILE, sheet_name=None)

    active_df = sheets.get('Active_Players')
    churn_df  = sheets.get('Churn_Players')

    if active_df is None or churn_df is None:
        raise ValueError("Sheet names must be 'Active_Players' and 'Churn_Players'")

    print(f"  Active_Players : {active_df.shape}")
    print(f"  Churn_Players  : {churn_df.shape}")

    # Convert to long format
    print("\nConverting to long format...")
    active_long = to_long_format(active_df, ACTIVE_MULTI_COLS, ACTIVE_ID_COLS)
    churn_long  = to_long_format(churn_df,  CHURN_MULTI_COLS,  CHURN_ID_COLS)

    print(f"  Active_MultiSelect : {active_long.shape}")
    print(f"  Churn_MultiSelect  : {churn_long.shape}")

    # Preview unique questions
    print(f"\n  Active questions covered:")
    for q in active_long['Question'].unique():
        n = active_long[active_long['Question'] == q].shape[0]
        print(f"    {q} ({n} rows)")

    print(f"\n  Churn questions covered:")
    for q in churn_long['Question'].unique():
        n = churn_long[churn_long['Question'] == q].shape[0]
        print(f"    {q} ({n} rows)")

    # Write to Excel
    print(f"\nWriting: {OUTPUT_FILE}")
    with pd.ExcelWriter(OUTPUT_FILE, engine='openpyxl') as writer:
        active_long.to_excel(writer, sheet_name='Active_MultiSelect', index=False)
        churn_long.to_excel(writer,  sheet_name='Churn_MultiSelect',  index=False)

    # Apply styling
    wb = load_workbook(OUTPUT_FILE)
    style_sheet(wb['Active_MultiSelect'], '1F6B3B')  # green header
    style_sheet(wb['Churn_MultiSelect'],  '8B1A1A')  # red header
    wb.save(OUTPUT_FILE)

    print(f"\n✅ Done! Saved to: {OUTPUT_FILE}")
    print(f"   Active_MultiSelect : {active_long.shape[0]} rows × {active_long.shape[1]} cols")
    print(f"   Churn_MultiSelect  : {churn_long.shape[0]}  rows × {churn_long.shape[1]} cols")

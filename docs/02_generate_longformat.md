# generate_longformat_v8_final.py — 完整解释

## 这个脚本做什么？

把 Tableau 原始数据里的**多选题**从"一行多个答案"转换成"每个答案独占一行"（Long Format），方便 Tableau 做 Horizontal Bar Chart。

**一句话总结：** 把多选题"展开"，让 Tableau 能数每个选项被选了几次。

---

## 数据流向

```
Customer_Profile_Tableau.xlsx
  ├── Active_Players（126行 × 50列）
  └── Churn_Players （44行  × 20列）
        ↓
  generate_longformat_v8_final.py
        ↓
Customer_Profile_Tableau_LongFormat.xlsx
  ├── Active_MultiSelect（1435行 × 7列）
  └── Churn_MultiSelect （459行  × 7列）
```

---

## 核心问题：为什么需要 Long Format？

### Wide Format（原始格式）— Tableau 无法直接计数
```
PlayerID | Content_Enjoyed
---------|------------------------------------------
001      | Exploring new regions, Story quests
002      | Story quests, Co-op with friends, Events
003      | Exploring new regions, Events
```

### Long Format（转换后）— Tableau 可以直接 COUNT
```
PlayerID | Question        | Option
---------|-----------------|------------------------
001      | Content_Enjoyed | Exploring new regions
001      | Content_Enjoyed | Story quests
002      | Content_Enjoyed | Story quests
002      | Content_Enjoyed | Co-op with friends
002      | Content_Enjoyed | Events
003      | Content_Enjoyed | Exploring new regions
003      | Content_Enjoyed | Events
```

在 Tableau 里，把 Question 拖到 Filter，选 Content_Enjoyed，再把 Option COUNT，就能直接画出每个选项的频率柱状图。

---

## 核心函数：to_long_format()

```python
def to_long_format(df, multi_cols, id_cols):
    long_frames = []
    for col in multi_cols:
        temp = df[id_cols + [col]].copy()
        # 1. 分割字符串 → 列表
        temp[col] = temp[col].astype(str).apply(split_function)
        # 2. Explode：列表中每个元素变成独立一行
        exploded = temp.explode(col)
        # 3. 重命名
        exploded = exploded.rename(columns={col: 'Option'})
        exploded['Question'] = col
        long_frames.append(exploded)
    return pd.concat(long_frames, ignore_index=True)
```

**关键操作是 `.explode()`：**
```python
# explode 前：
# col = ["Exploring new regions", "Story quests"]  ← 一个列表在一行

# explode 后：
# row 1: "Exploring new regions"
# row 2: "Story quests"
```

---

## 最复杂的部分：分隔符问题

这个脚本从 v1 改到 v8 就是因为分隔符很难处理。

### 问题根源
问卷选项有两种格式：
- 有句号的选项（大多数问题）：`"No time to play. Exploration feels tiring. Gacha disappointing."`
  → 应该用 `"., "` 分割
- 没句号的列表（游戏名等）：`"Wuthering Waves, Honkai Star Rail, Zenless Zone Zero"`
  → 应该用 `","` 分割

如果混用，含逗号的选项会被切断，比如：
`"Honkai-like games (e.g., Punishing: Gray Raven"` → 被逗号切成碎片

### 解决方案：COMMA_ONLY_COLS
```python
COMMA_ONLY_COLS = {
    'HoYoverse_Games_Playing',   # 游戏名，普通逗号
    'NonHoYoverse_Games',        # 游戏名，普通逗号
    'Why_Not_Playing',           # 用普通逗号分隔的选项
    ...
}
```
在 `to_long_format()` 里会判断：
- 如果在 COMMA_ONLY_COLS → 用普通逗号分割
- 否则 → 用 `"., "` 分割

### OPTION_CLEAN_MAP：修复碎片
即使用了正确的分隔符，有些碎片还是会漏出来，所以有一个手动修复字典：
```python
OPTION_CLEAN_MAP = {
    'Exploration feels tiring':
        'Exploration feels tiring, rewards not worth the effort',  # 补全碎片
    'rewards not worth the effort':
        'Exploration feels tiring, rewards not worth the effort',  # 合并到主选项
    'GFL (2':
        "Girls' Frontline 2",                                      # 修复切断的游戏名
    'btw your grouping here is bad':
        None,                                                       # 垃圾数据 → 丢弃
}
```
`None` 表示这条数据是垃圾，直接丢弃不计入统计。

---

## protect placeholder 技巧

对于含逗号的特定游戏名，用临时占位符保护：
```python
s = s.replace('Honkai-like games (e.g., Punishing: Gray Raven', 'HONKAILIKE_PLACEHOLDER')
# ... 分割完成后 ...
p = p.replace('HONKAILIKE_PLACEHOLDER', 'Honkai-like Games')
```
这样分割时不会破坏这个选项内部的逗号。

---

## 正则表达式清理（normalize_and_split）

对于有句号的选项，用 regex 处理各种格式变体：
```python
s = re.sub(r'\.\s*/\s*,\s*', '., ', s)   # ". /, " → "., "
s = re.sub(r'\.\s+,\s*',     '., ', s)   # ". , "  → "., "
s = re.sub(r'\.\s+\d+\)?\s*,\s*', '., ', s)  # ". 10), " → "., "
```
因为 Google Form 的原始数据有时候会在选项结尾带上编号或特殊符号，这些都要清理掉。

---

## Output 列结构

```
Player_Status | Age | Gender | Play_Duration | Play_Status/Platform | Question | Option
```

- 前 5 列是 ID 列（context 信息，在 Tableau 里可以用来 color 或 filter）
- Question：这条数据来自哪个问题（如 `Content_Enjoyed`、`Why_Not_Playing`）
- Option：具体选了什么选项

---

## Tableau 使用方式

在 Tableau 里建多选题图表的步骤：
1. 连接 LongFormat 文件
2. 把 `Question` 拖到 Filters → 选择要看的题目
3. 把 `Option` 拖到 Rows
4. 右键 `Option` → Measure → Count
5. 排序降序

如果想看 Active vs Churn 对比，把 `Player_Status` 拖到 Color。

---

## Excel 样式
```python
style_sheet(wb['Active_MultiSelect'], '1F6B3B')  # 绿色 header（Active）
style_sheet(wb['Churn_MultiSelect'],  '8B1A1A')  # 红色 header（Churn）
```
用颜色区分两个 sheet，绿色=Active，红色=Churn，方便视觉识别。

---

## 面试问答

**Q: 什么是 Long Format vs Wide Format？**
> Wide Format 是每个变量占一列，一行代表一个观察单位（常见的数据表格形式）。Long Format 是把多个列"折叠"成两列：一列存变量名，一列存值。Long Format 在数据可视化工具（Tableau、ggplot）里更常用，因为更容易做分组和计数。

**Q: Pandas 的 explode() 是什么？**
> 把一个 cell 里的列表拆开，每个元素变成独立的一行，其他列的值复制。是处理多选题数据的标准方法。

**Q: 你在这个脚本里处理了什么数据质量问题？**
> 三类主要问题：一是分隔符不统一（有的用逗号、有的用句号加逗号）；二是含逗号的选项被误切成碎片（用 placeholder 保护 + 修复字典解决）；三是问卷填写者的自由输入数据（垃圾内容、错别字、游戏名缩写）需要手动归类。

**Q: 为什么 v1 到 v8 改了那么多版本？**
> 每次发现新的格式变体都需要更新。比如发现 `". /, "` 这种罕见分隔符、或者新的碎片游戏名、或者某些问题应该用逗号而不是句号分割。这是处理真实问卷数据的常态——数据总比预期的"脏"。

---

## 文件关系
```
Customer_Profile_Tableau.xlsx
        ↓
  generate_longformat_v8_final.py
        ↓
Customer_Profile_Tableau_LongFormat.xlsx
        ↓
  Tableau（多选题可视化）
```

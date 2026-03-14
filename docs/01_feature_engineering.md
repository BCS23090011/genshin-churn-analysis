# feature_engineering.py — 完整解释

## 这个脚本做什么？

把原始问卷数据（Survey_Data_Respond.xlsx）转换成机器学习可以使用的数字格式，输出 Survey_Feature_Engineered.xlsx。

**一句话总结：** 把人类填写的文字答案（"18–24岁"、"每周7天登录"、"非常同意"）全部转换成数字，让 ML 模型能读懂。

---

## 数据流向

```
Survey_Data_Respond.xlsx
        ↓
  feature_engineering.py
        ↓
Survey_Feature_Engineered.xlsx
  ├── Active_Players sheet (126行 × 171列)
  └── Churn_Players sheet  (44行  × 83列)
```

---

## 核心概念：5种编码策略

### 1. Ordinal Encoding（有序编码）
用于有明确等级的问题，数字越大代表越高。

```python
AGE_MAP = {
    '< 18'   : 1,
    '18 - 24': 2,
    '25 - 34': 3,
    '35 - 44': 4,
    '45 +'   : 5,
}
df['Age_Ordinal'] = df['Age'].map(AGE_MAP)
```

**为什么用 Ordinal 而不是 One-Hot？**
因为年龄有内在的顺序关系（25岁比18岁大），模型需要知道这个顺序。如果用 One-Hot，模型会把每个年龄段当成完全独立的类别，丢失了"大小"的信息。

**本脚本中的 Ordinal 列：**
- Age_Ordinal（1–5）
- Play_Years_Ordinal（1–4）
- Login_7d_Ordinal（0–4，登录天数）
- Login_30d_Ordinal（0–4）
- Playtime_Ordinal（1–6，每日游玩时长）
- Event_Participation_Ordinal（0–4）
- Continue_NextMonth_Ordinal（0–4，核心目标变量）
- Spending_Natlan_Ordinal（0–6，消费金额）

---

### 2. Binary Encoding（二值编码）
用于 Yes/No 类型的问题。

```python
df['Abyss_Challenged_Binary'] = df[abyss[0]].map({'Yes': 1, 'No': 0})
df['Plan_Pull_Binary']        = df[pull[0]].map({'Yes': 1, 'No': 0})
```

简单直接：Yes=1，No=0。

---

### 3. One-Hot Encoding（独热编码）
用于没有顺序关系的类别。

```python
gender_dummies = pd.get_dummies(df['Gender'], prefix='Gender').astype(int)
# 生成：Gender_Female, Gender_Male, Gender_Prefer not to say
```

**为什么 Gender 用 One-Hot 而不是 Ordinal？**
因为性别没有"大小"顺序，女=1、男=2 这种编码会让模型误以为男性"大于"女性，产生错误的数学关系。One-Hot 把每个类别变成独立的 0/1 列，避免这个问题。

**本脚本中的 One-Hot 列：**
- Gender（Female/Male/Other）
- PlayStatus（Active Weekly/Casual/Potential Returner 等）
- UGC_Participation

---

### 4. Likert Scale Extraction（李克特量表提取）
用于 "4 = Agree" 这种带数字的评分题。

```python
def extract_likert(val):
    """提取字符串开头的数字：'4 = Agree' → 4"""
    m = re.match(r'^(\d)', str(val))
    return int(m.group(1)) if m else None

df['NodKrai_Storyline'] = df[nk_cols[2]].apply(extract_likert)
```

NodKrai 的 6 个维度评分（MapDesign/Atmosphere/Storyline/NewChars/Combat/Overall）都用这个方法提取，结果是 1–5 的整数。

---

### 5. Multi-Label Binarization（多标签二值化）
用于多选题，每个选项变成独立的二值列。

```python
from sklearn.preprocessing import MultiLabelBinarizer

def encode_multi(df, col, prefix):
    mlb = MultiLabelBinarizer()
    lists = df[col].apply(split_multi)  # 先把逗号分隔的字符串拆成列表
    enc = pd.DataFrame(
        mlb.fit_transform(lists),
        columns=[f"{prefix}__{c}" for c in mlb.classes_]
    )
    return enc
```

**例子：** 问题"你为什么继续玩？"（多选）
```
原始数据：  "Character Design, Story Content, Friend Influence"
编码后：
  StayMotivated__Character Design  = 1
  StayMotivated__Story Content     = 1
  StayMotivated__Friend Influence  = 1
  StayMotivated__Events            = 0  ← 没选这个
```

**本脚本中的多选列（Active）：**
- WatchMotivation__（看预告的原因）
- ContentEnjoy__（享受的内容类型）
- StayMotivated__（持续游玩的动机）
- PullFactor__（影响抽卡的因素）
- Improvements__（期望的游戏改进）

**本脚本中的多选列（Churn）：**
- WhyNotPlayed__（离开的原因）
- NoReturn__（不回归的原因）
- EncourageReturn__（愿意回归的条件）
- StopHoYoverse__（停止玩其他 HoYoverse 游戏的原因）

---

## 特殊的辅助函数

### norm_progress() — 探索进度标准化
```python
def norm_progress(val):
    if 'Low'    in v: return 1   # 0–40%
    if 'Medium' in v: return 2   # 41–70%
    if 'High'   in v: return 3   # 71–90%
    if 'Full'   in v: return 4   # 91–100%
```
问卷里探索进度和任务完成度有不同的文字格式，这个函数统一把它们转成 1–4 的数字。

### norm_spending() — 消费金额标准化
```python
def norm_spending(val):
    if 'No spending' in v:            return 0
    if re.search(r'Less.*20', v):     return 1  # <MYR20
    if re.search(r'20.*49', v):       return 2  # MYR20–49
    ...
```
消费金额有 MYR（马来西亚令吉）和 USD（美元）两种格式，用 regex 统一处理。

---

## Target Variable（目标变量）
```python
df['Target_Churn'] = (df['Player_Status'] == 'Churn').astype(int)
# Active player → 0
# Churn player  → 1
```
这是 ML 模型要预测的东西：这个玩家是否已经流失？

---

## Active 和 Churn 有不同的列
```python
if sheet_name == 'Active_Players':
    # Active 专有：多选题编码（StayMotivated、ContentEnjoy 等）

if sheet_name == 'Churn_Players':
    # Churn 专有：WhyNotPlayed、EncourageReturn 等
    # 额外 Ordinal：NodKrai_WatchPreview、Friends_StillPlay
```
两个 sheet 共用同一个 `process_sheet()` 函数，但里面的 if 判断会根据 sheet 名称做不同的处理。

---

## Excel 输出美化
```python
ENCODED_FILL = PatternFill('solid', start_color='1F4E79')   # 深蓝 = 编码列
OPENEND_FILL = PatternFill('solid', start_color='7B3F00')   # 棕色 = 开放题（不编码）
TARGET_FILL  = PatternFill('solid', start_color='C00000')   # 红色 = Target_Churn
```
输出的 Excel 文件用颜色区分列的类型，方便检查和 debug。同时还给每个重要列加了 comment（注释），说明编码含义。

---

## 面试问答

**Q: 什么是 Feature Engineering？**
> 把原始数据转换成 ML 模型能够处理的格式。包括处理文字类别（编码）、处理缺失值、创建新特征等。好的 Feature Engineering 比选择模型更重要。

**Q: One-Hot Encoding 和 Ordinal Encoding 怎么选？**
> 看类别有没有顺序关系。有顺序（年龄、评分、频率）→ Ordinal。没顺序（性别、游戏平台、颜色）→ One-Hot。错用会给模型传递错误的数学信息。

**Q: 为什么多选题要用 MultiLabelBinarizer？**
> 因为一个人可以选多个选项，这不是普通的分类问题。MLB 把每个选项变成独立的二值列，让模型可以同时处理多个标签。

**Q: 什么是 Target Leakage？**
> 把不该用的信息放进 features 里，比如直接把 Player_Status 作为 feature 来预测 Target_Churn——因为它们是同一件事。脚本里 Target_Churn 是从 Player_Status 派生的，之后 Player_Status 本身不会被放进模型训练。

**Q: 你的数据有缺失值吗，怎么处理？**
> 这个脚本本身不处理缺失值（fillna），缺失值的处理在后续的 clustering_analysis.py 里用 median 填充，在 analysis_with_shap.py 里用 dropna()。两种方式各有适用场景：dropna 更严格但样本量会缩小，fillna(median) 保留样本但引入估算值。

---

## 文件关系
```
Survey_Data_Respond.xlsx
        ↓
  feature_engineering.py
        ↓
Survey_Feature_Engineered.xlsx  ← 被 analysis_with_shap.py 和 clustering_analysis.py 使用
```

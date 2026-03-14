# analysis_with_shap.py — 完整解释

## 这个脚本做什么？

用机器学习模型分析玩家流失和留存的原因，并用 SHAP 解释"模型为什么这样预测"，最后生成 13 张图表。

**一句话总结：** 建两个模型（预测谁会流失 + 预测谁会留下来），然后用 SHAP 解释每个因素的影响力。

---

## 数据流向

```
Survey_Feature_Engineered.xlsx
  ├── Active_Players sheet
  └── Churn_Players sheet
        ↓
  analysis_with_shap.py
  ├── Track A: Churn Model（LR + RF）
  └── Track B: Retention Model（RF + RF）
        ↓
  13 张 PNG 图表（Chart_03 到 Chart_17）
```

---

## Track A：Churn Model（流失预测模型）

### 为什么只用 5 个 features？
```python
COMMON_FEATS = ['Age_Ordinal', 'Play_Years_Ordinal', 'Friend_Influence_Ordinal',
                'Gender_Female', 'Gender_Male']
```
Churn 玩家离开后就没有行为数据了（登录频率、活动参与等），只有这 5 个人口统计特征是两组都有的。这是研究设计上的 data limitation，直接导致了 Churn Model 准确率偏低。

### 模型 A1：Logistic Regression
```python
scaler = StandardScaler()
Xs_churn = scaler.fit_transform(X_churn)  # 先标准化

lr = LogisticRegression(random_state=42, max_iter=500)
lr.fit(Xs_churn, y_churn)
```

**为什么 LR 需要 StandardScaler 但 RF 不需要？**
- LR 用梯度下降优化，feature 的 scale 会影响收敛速度和结果，所以必须标准化。
- RF 基于决策树，只看"大于或小于某个阈值"，数值范围不影响结果。

**SHAP for LR：LinearExplainer**
```python
lr_explainer = shap.LinearExplainer(lr, Xs_churn, feature_perturbation='interventional')
lr_shap_vals = lr_explainer.shap_values(Xs_churn)
```
LinearExplainer 专为线性模型设计，直接利用线性关系计算 SHAP，速度快且精确。

### 模型 A2：Random Forest
```python
rf_churn = RandomForestClassifier(n_estimators=300, random_state=42)
rf_churn.fit(X_churn, y_churn)
```

**SHAP for RF：TreeExplainer**
```python
rf_churn_explainer = shap.TreeExplainer(rf_churn)
rf_churn_shap = rf_churn_explainer.shap_values(X_churn)
```
TreeExplainer 专为树模型设计，利用树结构做精确计算，比通用方法快很多。

### 评估：5-Fold Cross-Validation AUC
```python
lr_cv_auc = cross_val_score(lr, Xs_churn, y_churn, cv=5, scoring='roc_auc').mean()
# 结果：LR AUC = 0.708，RF AUC = 0.648
```

**为什么 LR 比 RF 高？**
这是 RF 在 feature 数量很少（只有 5 个）时的已知特性：RF 的 randomness（随机抽 feature）在 feature 太少时反而是劣势，因为每棵树用的 feature 子集太相似，多样性不足。LR 在低维空间反而更稳定。

---

## Track B：Retention Model（留存预测模型）

### 特征更丰富
```python
active_num = df_active.drop(columns=TEXT_COLS_A, errors='ignore').select_dtypes(include=[np.number])
active_num = active_num.drop(columns=['Target_Churn'], errors='ignore')
```
Active 玩家有完整的行为数据（30+ 个 features），这是 Retention Model 表现更好的根本原因。

### 关键设计：两个 RF，职责分开

```python
# Model A：Evaluation model — 用 80% 数据训练，20% 测试
X_train, X_test, y_train, y_test = train_test_split(
    X_retain, y_retain, test_size=0.20, random_state=42
)
rf_retain_eval = RandomForestClassifier(n_estimators=300, max_depth=6, random_state=42)
rf_retain_eval.fit(X_retain_train, y_retain_train)  # 只用训练集

# Model B：Explanation model — 用全部数据，给 SHAP 用
rf_retain = RandomForestClassifier(n_estimators=300, max_depth=6, random_state=42)
rf_retain.fit(X_retain, y_retain)  # 全部 126 人
```

**为什么要这样设计？**
- Eval Model 负责给出"诚实"的 out-of-sample 性能数字，不能看测试集的数据。
- Explanation Model 用全部数据是为了让 SHAP 的 feature importance 更稳定——样本只有 126 人，如果只用 80% 训练，SHAP 结果会因为样本量不足而不稳定。这是 Explainable AI 领域的标准做法。
- 两个目标分开处理，互不污染。

### max_depth=6：防止过拟合
```python
rf_retain = RandomForestClassifier(n_estimators=300, max_depth=6, random_state=42)
```
Churn Model 没有限制 max_depth，因为特征少（5个），过拟合风险低。Retention Model 特征多（30+），限制 depth 防止模型记住训练集的噪音。

---

## SHAP 的核心概念

### SHAP Value 是什么？
SHAP（SHapley Additive exPlanations）借鉴博弈论中的 Shapley Value。对于一个预测，SHAP 值回答："如果把这个玩家的每个 feature 逐一加入模型，这个 feature 对最终预测贡献了多少？"

- **正值** → 这个 feature 把预测值推高（比如 Event_Participation 高的人更可能继续玩）
- **负值** → 这个 feature 把预测值拉低（比如 Genshin_Secondary_Binary=1 降低留存概率）
- **绝对值大** → 这个 feature 影响力大

### SHAP vs Feature Importance 的区别
| | RF Feature Importance | SHAP |
|---|---|---|
| 粒度 | 全局（整个数据集的平均） | Per-sample（每个玩家各自的贡献） |
| 方向 | 只有"重要程度"，没有正负 | 有正负，能看到影响方向 |
| 解释性 | "这个 feature 整体很重要" | "对这个玩家，这个 feature 使他的留存概率增加了 X" |

### shap_to_2d() 辅助函数
```python
def shap_to_2d(shap_vals, class_idx=1):
    """处理不同版本 SHAP 的输出格式差异"""
    if isinstance(shap_vals, list):
        arr = shap_vals[class_idx]     # 旧版：list of 2D arrays
    else:
        arr = np.array(shap_vals)
        if arr.ndim == 3:              # 新版：3D array (n, features, classes)
            arr = arr[:, :, class_idx]
    return arr  # 统一返回 2D: (n_samples, n_features)
```
不同版本的 SHAP 库返回格式不一样，这个函数做兼容处理。

---

## 生成的 13 张图表

| 图表 | 内容 | 技术 |
|---|---|---|
| Chart_03 | 3个模型的 AUC/Accuracy 仪表盘 | Gauge 图 |
| Chart_04 | 留存因素 Pearson 相关系数 | Horizontal Bar |
| Chart_05 | SHAP Top 10 留存特征 | Mean Abs SHAP Bar |
| Chart_06 | 流失原因排行（玩家自述） | Horizontal Bar |
| Chart_07 | 不回归原因排行 | Horizontal Bar |
| Chart_08 | 回归激励条件排行 | Horizontal Bar |
| Chart_09 | 关键洞察文字面板 | Text Panel |
| Chart_12 | SHAP Top 15 留存特征（扩展版） | Bar |
| Chart_13 | SHAP 有方向性的 Top 12（正负区分） | Color Bar |
| Chart_14 | SHAP Beeswarm（Churn Model） | 点图 |
| Chart_15 | SHAP Beeswarm（Retention Model） | 点图 |
| Chart_16 | 停止其他 HoYoverse 游戏的原因 | Bar |
| Chart_17 | Bridge Analysis（Churn → Active 梯度） | 对比图 |

### Chart_17 Bridge Analysis 是最有创意的
```python
BRIDGE_ROWS = [
    ("No time / Dailies repetitive", 59, 'Login_7d_Ordinal', 'Login Frequency'),
    ("Rewards not worth effort", 48, 'Spending_Natlan_Ordinal', 'Natlan Spending'),
    ...
]
low_df  = df_active[df_active['Continue_NextMonth_Ordinal'] <= 2]
high_df = df_active[df_active['Continue_NextMonth_Ordinal'] >= 4]
```
把 Churn 玩家的离开原因对应到 Active 玩家的行为差异：已离开的人说"没时间玩"，而在 Active 玩家里，低留存意向的人登录频率也显著更低。证明这两组数据讲的是同一个故事。

---

## 面试问答

**Q: Logistic Regression 的 AUC 是 0.708，这个成绩怎么评价？**
> 0.708 处于中等水平。0.5 表示随机猜，1.0 表示完美预测。0.7 以上通常认为有一定预测价值，但不算强。主要限制是只有 5 个 demographic features，没有 behavioral features，所以这个成绩已经是这种数据条件下比较合理的结果。

**Q: 为什么 max_depth=6，这个值怎么定的？**
> max_depth 是一个 hyperparameter，控制每棵树的深度。越深越可能 overfit，越浅越可能 underfit。6 是一个经验性的默认值，在数据量不大（n=126）的情况下有助于防止过拟合。理想情况下应该做 cross-validation 来选最优值，但考虑样本量有限，直接用 6 是合理的 tradeoff。

**Q: 什么是 Beeswarm Plot？怎么读？**
> Beeswarm Plot 是 SHAP 的一种可视化。每个点代表一个玩家：x 轴位置是这个 feature 对这个玩家的 SHAP value（正=推向留存，负=推向流失）；点的颜色是这个 feature 的实际值（红=高值，蓝=低值）。如果高值（红）的点在右边，说明这个 feature 越高越有利于留存。

**Q: 什么是 Cross-Validation，为什么不直接做一次 train/test split？**
> CV 把数据切成 k 份，轮流用 k-1 份训练、1 份测试，取 k 次的平均成绩。比单次 split 更可靠，因为每个样本都被测试过，减少了随机性对结果的影响。在样本量小的时候（n=170）尤其重要。

**Q: 你的 Retention Model 有没有 data leakage？**
> Eval Model 没有泄漏，因为严格做了 80/20 split，测试集数据从未用于训练。Explanation Model 用了全部数据，但它的目的是 SHAP 解释而不是性能评估，评估工作已经由 Eval Model 负责，所以不构成 leakage 问题。

---

## 文件关系
```
Survey_Feature_Engineered.xlsx
        ↓
  analysis_with_shap.py
        ↓
  13 张图表（Chart_03 到 Chart_17）→ 放进网站 result.html
```

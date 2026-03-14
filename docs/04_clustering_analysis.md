# clustering_analysis.py — 完整解释

## 这个脚本做什么？

用无监督学习把玩家分成几类人，然后用 SOM 验证分类结果，最后用 SHAP 解释每一类玩家的特征，生成 7 张图表。

**一句话总结：** 不告诉模型"正确答案"，让它自己发现玩家里有哪几类群体，再解释每群人有什么特点。

---

## 监督学习 vs 无监督学习的根本区别

| | analysis_with_shap.py | clustering_analysis.py |
|---|---|---|
| 学习类型 | **监督学习** | **无监督学习** |
| 有没有标签 | 有（Target_Churn / Continue_NextMonth） | 没有，模型自己发现分组 |
| 问的问题 | "谁会流失？为什么？" | "玩家可以分成哪几类人？" |
| 模型 | Logistic Regression + Random Forest | K-Means + SOM |
| 评估指标 | AUC、Accuracy | Silhouette Score、QE、TE |

---

## 数据流向

```
Survey_Feature_Engineered.xlsx
  ├── Active_Players（19个行为特征）
  └── Churn_Players （Why_Not_Playing 等原因特征）
        ↓
  clustering_analysis.py
  Step 1: 标准化
  Step 2: 找最优 K（Elbow + Silhouette）
  Step 3: K-Means 聚类
  Step 4: SOM 拓扑验证
  Step 5: 一致性校验（K-Means vs SOM）
  Step 6: Per-Cluster SHAP 解释
  Step 7: Balance Chart（留与走的对比）
        ↓
  7 张图表（Chart01 到 Chart07）
```

---

## Step 1：数据标准化

```python
def prep(df, feats):
    available = [f for f in feats if f in df.columns]
    sub = df[available].copy().fillna(df.median(numeric_only=True))
    scaler = StandardScaler()
    return scaler.fit_transform(sub), sub
```

**为什么聚类前必须标准化？**
K-Means 用欧式距离来衡量"两个点有多近"。如果 Login_7d_Ordinal 的范围是 0–4，而 Spending_Natlan_Ordinal 的范围是 0–6，消费金额的数值就会主导距离计算，让模型过度关注消费行为，忽略登录习惯。StandardScaler 把所有 feature 变成均值 0、标准差 1，让每个 feature 在距离计算里地位平等。

**为什么用 median 填补缺失值？**
Median 比 Mean 对 outlier 更鲁棒。如果有几个极端高消费的玩家，用 Mean 填补会把缺失值高估；用 Median 则更代表"典型"玩家。

---

## Step 2：找最优 K

```python
def get_best_k(X):
    sils = []
    for k in K_RANGE:  # K_RANGE = range(2, 7)，即 K=2 到 6
        km = KMeans(n_clusters=k, n_init=20, random_state=42).fit(X)
        sils.append(silhouette_score(X, km.labels_))
    best_k = list(K_RANGE)[np.argmax(sils)]  # 选 Silhouette 最高的 K
    # 规模检查：最小 cluster 要有至少 5 人
    lbls = KMeans(n_clusters=best_k, n_init=20, random_state=42).fit_predict(X)
    return best_k if np.bincount(lbls).min() >= MIN_CLUSTER_SIZE else 1
```

### Silhouette Score（轮廓系数）
- 范围：-1 到 +1
- 接近 +1：这个点和自己 cluster 很近，和其他 cluster 很远（聚类清晰）
- 接近 0：这个点在两个 cluster 的边界上（模糊）
- 负值：这个点可能被分错了 cluster

**公式简化：** `s = (b - a) / max(a, b)`
- a = 这个点到同 cluster 其他点的平均距离
- b = 这个点到最近邻 cluster 所有点的平均距离

### Elbow Method（肘部法）
看 Inertia（每个点到自己 cluster 中心的距离总和）随 K 增大的变化：
- K 越大，Inertia 越小（因为 cluster 越多越能拟合数据）
- 但 Inertia 下降幅度会越来越小
- "肘部"是下降幅度突然变缓的点，那个 K 是最佳平衡

**脚本里两个方法都用了，但以 Silhouette 为准。**

---

## Step 3：K-Means 聚类

```python
km_a = KMeans(n_clusters=k_a, n_init=50, random_state=42).fit(X_a_s)
labels_a = km_a.labels_
```

**n_init=50 是什么意思？**
K-Means 的结果依赖初始 centroid（中心点）的位置，不同的初始化可能得到不同的结果（局部最优问题）。n_init=50 表示用 50 种不同的初始化跑 50 次，取 Inertia 最小的结果。越高越稳定，但越慢。

### K-Means 的工作原理（白板讲解）
1. 随机放 K 个中心点
2. 把每个数据点分配给最近的中心点
3. 更新每个 cluster 的中心点为该 cluster 所有点的平均值
4. 重复步骤 2–3 直到中心点不再移动（收敛）

**K-Means 的局限：**
- 假设 cluster 是球形的
- 对 outlier 敏感
- 需要提前指定 K

---

## Step 4：SOM 拓扑验证

```python
som = MiniSom(8, 8, X_a_s.shape[1], sigma=1.0, learning_rate=0.5, random_seed=42)
som.train_random(X_a_s, 5000)
```

### SOM 是什么？
SOM（Self-Organising Map，自组织映射）是一种无监督神经网络。它建立一个 8×8 = 64 个节点的网格，然后训练让每个节点代表数据的一个区域。

**关键特性：拓扑保留**
SOM 在降维的同时保留数据的拓扑结构：原来在高维空间里相近的点，在 2D 网格上也会相邻。这是普通 PCA 降维做不到的。

### SOM 的工作原理（白板讲解）
1. 随机初始化 64 个节点的权重
2. 对每个数据点，找最相似的节点（Best Matching Unit, BMU）
3. BMU 及其邻近节点的权重向这个数据点方向调整
4. 邻近范围（sigma）和调整幅度（learning_rate）随时间缩小
5. 重复 5000 次，最终网格形成数据的"地图"

### 为什么用 SOM 验证 K-Means？
它们是两种**完全独立**的方法：
- K-Means 是纯数学优化
- SOM 是神经网络

如果两个方法发现相似的分组，说明这个分组结构是数据本身的真实结构，不是某个算法的偶然产物。

### QE 和 TE

```python
qe = som.quantization_error(X_a_s)  # 量化误差：每个点到最近节点的平均距离
te = som.topographic_error(X_a_s)   # 拓扑误差：某个点的最近和第二近节点不相邻的比例
```

- QE < 1.0 理想，本研究 QE = 1.6229（偏高）
- TE < 0.2 理想，本研究 TE = 0.4206（偏高）

**原因：** 8×8 = 64 个节点对 n=126 样本来说密度不够，每个节点接收到的训练信号太少。这是 Limitation，在报告里已说明。

---

## Step 5：一致性校验

```python
# 把 SOM 的赢家节点坐标再做一次 K-Means 聚类
wins = [som.winner(x) for x in X_a_s]  # 每个人的 BMU 坐标
som_labels_a = KMeans(n_clusters=k_a, n_init=20, random_state=42).fit_predict(np.array(wins))

# 画混淆矩阵，看两种方法的标签是否一致
cm = confusion_matrix(labels_a, som_labels_a)
```

混淆矩阵的对角线越亮（数字越大），说明两种方法分出来的 cluster 越一致，分组越可信。

---

## Step 6：Per-Cluster SHAP（最有创意的部分）

```python
for i in range(k_a):
    # 把"是否属于 cluster i"变成二分类问题
    y = (labels_a == i).astype(int)  # cluster i 的人 = 1，其他 = 0
    
    # 训练一个 RF 来区分"cluster i 的人 vs 其他人"
    rf = RandomForestClassifier(n_estimators=100, random_state=42).fit(X_a_s, y)
    
    # 用 SHAP 解释这个 RF
    sv = shap.TreeExplainer(rf).shap_values(X_a_s)
```

**这个设计的巧妙之处：**
- K-Means 是无监督的，SHAP 本来只能解释有标签的监督学习模型
- 通过把"属于哪个 cluster"变成一个二分类标签，把无监督问题转化为监督问题
- 然后用 SHAP 解释这个临时 RF，得到"是什么 features 定义了这个 cluster"
- 这是一种 post-hoc（事后解释）技巧，在业界很常用

**方向标注：**
```python
direction = '▲ Higher' if r['sign'][j] >= 0 else '▼ Lower'
```
正的 SHAP → 这个 feature 值高的人更容易属于这个 cluster（Higher than average）
负的 SHAP → 这个 feature 值低的人更容易属于这个 cluster（Lower than average）

---

## Step 7：Balance Chart（为什么留 vs 为什么走）

```python
# 留存驱动力：与 Continue_NextMonth 的相关系数
corr_full = df_active.corr(numeric_only=True)['Continue_NextMonth_Ordinal']
top_retain = corr_full[mask].head(6)  # 正相关最强的 6 个

# 流失原因：Churn 玩家选了多少 %
top_churn = df_churn[reasons].mean().sort_values(ascending=False).head(6)

# 画成"背靠背"水平条形图
# 左边（红色）= 流失原因
# 右边（绿色）= 留存驱动力
```

这张图把两个独立的数据源（Active 玩家的相关性 + Churn 玩家的问卷）放在同一张图里对比，直观显示"为什么留下来"和"为什么离开"的镜像关系。

---

## PCA 降维（用于可视化）

```python
pca_a = PCA(n_components=2).fit_transform(X_a_s)
for i in range(k_a):
    ax2.scatter(pca_a[labels_a==i,0], pca_a[labels_a==i,1], 
                c=CLUSTER_PALETTE[i], label=f'C{i+1}')
```

PCA（Principal Component Analysis）把多维数据投影到 2D 平面，方便可视化。每个点代表一个玩家，颜色代表所属 cluster。如果不同颜色的点在图上清晰分开，说明聚类效果好。

---

## 面试问答

**Q: K-Means 的局限性是什么？**
> 三个主要局限：一是需要提前指定 K，不知道"正确"的 K 有多少；二是假设 cluster 是球形的，对非球形分布效果差；三是对 outlier 敏感，一个极端值会把整个 cluster 的中心拉偏。我的研究用 Silhouette Score 来选 K，用 SOM 做独立验证来部分缓解这些问题。

**Q: SOM 和 K-Means 最根本的区别是什么？**
> K-Means 是纯数学优化，它只关心最小化 cluster 内距离，没有空间结构的概念。SOM 是神经网络，它建立一个有空间关系的网格，相邻的节点在数据空间里也相邻——它保留了数据的拓扑结构。这让 SOM 更适合探索数据的连续结构，而 K-Means 更适合找清晰分离的 cluster。

**Q: 为什么你的 K 最后是 K=2？**
> 因为 Silhouette Score 在 K=2 时最高，同时规模检查确保每个 cluster 至少有 5 人（MIN_CLUSTER_SIZE=5）。更高的 K 虽然理论上分得更细，但受样本量限制（n=126），更细的分组可能只是噪声而不是真实的玩家群体差异。这是 Limitation，已在报告里说明。

**Q: 什么是 PCA，为什么这里用它？**
> PCA 是主成分分析，把高维数据投影到低维空间，保留最大方差的方向。这里只用于可视化：原始数据有 19 个维度，人类无法直接看，PCA 压缩到 2D 让我们可以画散点图观察 cluster 的分布。PCA 本身没有参与聚类，只是辅助可视化工具。

**Q: 你的 SOM QE=1.6229，TE=0.4206，这意味着什么，是失败吗？**
> 不是失败，是已知的数据量限制。SOM 的理想阈值是 QE<1.0 和 TE<0.2，但这些阈值是在大样本下制定的。我的 n=126 对于 8×8=64 个节点的网格来说密度不够，每个节点平均只接收约 2 个训练样本，不足以让网格充分学习。这个结果意味着 SOM 应作为探索性拓扑可视化来解读，而不是作为确定性的 cluster 结构证明。已在 Limitation 章节中说明。

---

## 文件关系
```
Survey_Feature_Engineered.xlsx
        ↓
  clustering_analysis.py
        ↓
  7 张图表（Chart01 到 Chart07）→ 放进网站 result.html
```

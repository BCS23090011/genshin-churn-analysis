# 🎮 Player Behaviour Analysis and Churn Prediction — Genshin Impact

**Final Year Project | BCS23090011 | Kelvin Kee Kwong Yew**  
**Supervisor: Dr. Tanalachimi A/P Ganapathy**

> A data-driven study combining survey analysis, machine learning, and multi-platform community scraping to understand why Genshin Impact players churn — and what keeps them playing.

🌐 **Live Website:** [kelvinportfolio.onrender.com](https://kelvinportfolio.onrender.com)

---

## 📌 Project Overview

This project investigates **player churn and retention behaviour** in Genshin Impact through three parallel analytical tracks:

1. **Survey Analysis** — 170 respondents (126 active, 44 churned players)
2. **Machine Learning** — Logistic Regression, Random Forest, K-Means, SOM, and SHAP explainability
3. **Community Analysis** — Cross-platform sentiment and engagement trends across Google Play, Bilibili, YouTube, and Hoyolab (v4.8 → v6.4)

---

## 🗂️ Repository Structure

```
├── Data_collection/
│   ├── BiliBili/
│   │   └── Bilibili_Video_Scraping.py         # Requests + WBI signature — video metadata
│   ├── GooglePlay/
│   │   └── google_play_review.py              # Multi-language, multi-region review scraping
│   ├── Selenium_HoYolab_BiliBili/
│   │   ├── selenium_B.py                      # Selenium — Bilibili official posts + comments
│   │   └── selenium_H.py                      # Selenium — Hoyolab official posts + comments
│   └── YT/
│       ├── YT_Official.py                     # YouTube Data API v3 — official channel videos
│       └── Community.py                       # yt-dlp — community video engagement
│
├── Data_Preprocessing_Excel/
│   ├── feature_engineering.py                 # Survey encoding (Ordinal, One-Hot, Multi-Label)
│   └── generate_longformat.py                 # Wide → Long format for Tableau multi-select charts
│
├── Analysis/
│   ├── analysis_with_shap.py                  # LR + RF + SHAP — churn & retention models
│   └── clustering_analysis.py                 # K-Means + SOM + per-cluster SHAP
│
├── Community_analysis/
│   └── community_analysis.py                  # 4-platform sentiment + LLM theme analysis
│
└── docs/
    ├── 01_feature_engineering.md
    ├── 02_generate_longformat.md
    ├── 03_analysis_with_shap.md
    ├── 04_clustering_analysis.md
    ├── 05_community_analysis.md
    ├── 06_YT_Official.md
    ├── 07_Community_ytdlp.md
    ├── 08_Bilibili_Video_Scraping.md
    ├── 09_google_play_review.md
    └── 10_selenium_B_and_H.md
```

---

## 🔬 Methodology

### Track 1 — Survey & Feature Engineering
- 170-respondent Google Form survey (Active n=126, Churn n=44)
- Feature engineering: Ordinal, Binary, One-Hot, Likert extraction, Multi-Label Binarization
- Long-format transformation for Tableau multi-select visualisation

### Track 2 — Machine Learning

| Model | Purpose | Key Metric |
|---|---|---|
| Logistic Regression | Churn prediction (binary) | CV AUC = 0.708 |
| Random Forest (Churn) | Churn prediction (binary) | CV AUC = 0.648 |
| Random Forest (Retention) | Retention prediction (multi-class) | CV Accuracy = 0.746 |
| K-Means + SOM | Player segmentation (unsupervised) | Silhouette Score |
| SHAP | Model explainability | Feature-level attribution |

### Track 3 — Community Analysis
- **4 platforms:** Google Play · Bilibili · YouTube · Hoyolab
- **Version coverage:** v4.8 (Jul 2024) → v6.4 (Feb 2026)
- **Techniques:** Negative keyword detection · Normalised sentiment comparison · LLM-based theme extraction (DeepSeek API)

---

## 📊 Key Findings

- **Top retention driver:** Interest in upcoming characters (SHAP rank #1, Pearson r = 0.53)
- **Top churn driver:** No time to play — cited by 59% of churned players
- **Re-engagement lever:** 40.9% of churned players (18/44) cited generous rewards or free pulls as their top return condition
- **Permanently lost**: 36.4% of churned players (n=16) — unlikely to return regardless of changes
- **Watching & Waiting**: 56.8% of churned players (n=25) — still following the game, potentially recoverable
- **Passively Churned**: 6.8% (n=3)
- **Biggest competitor:** Wuthering Waves is the #1 destination for churned players

---

## ⚙️ Configuration

Before running any script, replace the placeholder values:

```python
# Data_collection/YT/YT_Official.py
API_KEY = 'YOUR_YOUTUBE_API_KEY_HERE'

# Community_analysis/community_analysis.py
DEEPSEEK_API_KEY = os.environ.get('DEEPSEEK_API_KEY', 'YOUR_DEEPSEEK_KEY_HERE')

# Data_collection/BiliBili/Bilibili_Video_Scraping.py
'Cookie': 'YOUR_BILIBILI_COOKIE_HERE'
```

### Key Dependencies
```
pandas, numpy, scikit-learn, shap, matplotlib, seaborn
google-api-python-client     # YouTube Data API
google-play-scraper          # Google Play reviews
yt-dlp                       # YouTube community scraping
minisom                      # Self-Organising Map
selenium                     # Bilibili & Hoyolab scraping
openpyxl                     # Excel output
```

---

## 📝 Documentation

Each script has a corresponding explanation file in `/docs/` covering:
- What the script does and why
- Step-by-step methodology breakdown
- Key technical decisions
- Interview Q&A for each concept used

---

## ⚠️ Limitations

1. **Churn model constrained to 5 demographic features** — in-game behavioural data was unavailable for churned players, limiting predictive depth (LR AUC = 0.708, RF AUC = 0.648)
2. **Survey-based self-report bias** — responses reflect perceived behaviour, not objective server-log ground truth
3. **K=2 clustering granularity** — small sample size (n=126) prevented finer segmentation (K=3–5)
4. **SOM quality metrics** — QE = 1.6229 and TE = 0.4206 exceed ideal thresholds due to limited sample density relative to the 8×8 grid

---

## 🔮 Future Work

- Replace survey data with **server-side behavioural logs** for objective churn prediction
- Larger sample (n ≥ 500) to enable K=3–5 clustering
- Real-time churn intervention pipeline using live behavioural features
- Include retrospective behavioural questions for churned players in future surveys

---

*Survey respondents: 170 players | Data collection period: July 2024 – February 2026*

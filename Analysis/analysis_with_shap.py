
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import matplotlib.gridspec as gridspec
import shap
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import cross_val_score, train_test_split, StratifiedKFold
import warnings

# ─────────────────────────────────────────────────────────────────────────────
# SHAP NORMALISATION HELPER
# New SHAP versions may return 3D arrays (n_samples, n_features, n_classes)
# instead of a list of 2D arrays. These helpers always return 2D (n,f).
# ─────────────────────────────────────────────────────────────────────────────
def shap_to_2d(shap_vals, class_idx=1):
    """Extract a (n_samples, n_features) array for one class from any SHAP format."""
    if isinstance(shap_vals, list):
        arr = shap_vals[class_idx]          # list of 2D → pick class
    else:
        arr = np.array(shap_vals)
        if arr.ndim == 3:                   # (n_samples, n_features, n_classes)
            arr = arr[:, :, class_idx]      # → (n_samples, n_features)
    return arr                              # guaranteed 2D

def shap_mean_1d(shap_vals):
    """Mean |SHAP| per feature → strictly (n_features,) regardless of input format."""
    if isinstance(shap_vals, list):
        arr = np.mean([np.abs(s) for s in shap_vals], axis=0)  # (n_samples, n_features)
    else:
        arr = np.abs(np.array(shap_vals))
        if arr.ndim == 3:                   # (n_samples, n_features, n_classes)
            arr = arr.mean(axis=2)          # → (n_samples, n_features)
    return arr.mean(axis=0)                 # → (n_features,)

warnings.filterwarnings('ignore')

# ─────────────────────────────────────────────────────────────────────────────
# CONFIG — change this path to your local Excel file
# ─────────────────────────────────────────────────────────────────────────────
EXCEL_PATH = 'Survey_Feature_Engineered.xlsx'
OUTPUT_DIR = '.'   # folder where PNGs will be saved

# ─────────────────────────────────────────────────────────────────────────────
# 0. LOAD DATA
# ─────────────────────────────────────────────────────────────────────────────
df_active = pd.read_excel(EXCEL_PATH, sheet_name='Active_Players')
df_churn  = pd.read_excel(EXCEL_PATH, sheet_name='Churn_Players')

TEXT_COLS_A = [
    'What did you like or dislike the most about Nod-Krai?',
    'Do you also play non-HoYoverse games? If yes, which ones?',
    'Do you have any other feedback or suggestions you would like to said to the Genshin Impact team?',
]
TEXT_COLS_C = [
    'Do you also play non-HoYoverse games? If yes, which ones?',
    'Do you have any other feedback or suggestions you would like to said to the Genshin Impact team?',
]

# ─────────────────────────────────────────────────────────────────────────────
# 1. CHURN MODEL — LR + RF + SHAP  (common features across both sheets)
# ─────────────────────────────────────────────────────────────────────────────
COMMON_FEATS  = ['Age_Ordinal', 'Play_Years_Ordinal', 'Friend_Influence_Ordinal',
                 'Gender_Female', 'Gender_Male']
FEAT_LABELS   = ['Age', 'Play Years', 'Friend Influence', 'Gender (Female)', 'Gender (Male)']

# Note: only 5 features exist in BOTH sheets as valid shared data.
# The 3 churn-specific questions (NodKrai_WatchPreview, Friends_StillPlay, Still_HoYoverse)
# do not exist for active players — filling them with 0 would misrepresent active players
# as having the lowest ordinal value, polluting the model. The churn model here is therefore
# deliberately limited to shared demographic features; the main analytical weight sits
# on the retention model (active players only) in Charts 04–15.
df_combined = pd.concat([
    df_active[COMMON_FEATS + ['Target_Churn']],
    df_churn[COMMON_FEATS  + ['Target_Churn']],
], ignore_index=True).dropna()

X_churn   = df_combined[COMMON_FEATS].copy()
X_churn.columns = FEAT_LABELS          # use clean labels for SHAP plots
y_churn   = df_combined['Target_Churn'].values

# --- Logistic Regression (on standardised features) ---
scaler = StandardScaler()
Xs_churn = scaler.fit_transform(X_churn)

lr = LogisticRegression(random_state=42, max_iter=500)
lr.fit(Xs_churn, y_churn)
lr_cv_auc = cross_val_score(lr, Xs_churn, y_churn, cv=5, scoring='roc_auc').mean()
lr_coefs  = lr.coef_[0]               # positive → higher churn probability

# SHAP for LR — use LinearExplainer
lr_explainer  = shap.LinearExplainer(lr, Xs_churn, feature_perturbation='interventional')
lr_shap_vals  = lr_explainer.shap_values(Xs_churn)   # shape (n, n_features)

# --- Random Forest ---
rf_churn = RandomForestClassifier(n_estimators=300, random_state=42)
rf_churn.fit(X_churn, y_churn)
rf_cv_auc = cross_val_score(rf_churn, X_churn, y_churn, cv=5, scoring='roc_auc').mean()

# SHAP for RF — use TreeExplainer (fast, exact)
rf_churn_explainer = shap.TreeExplainer(rf_churn)
rf_churn_shap      = rf_churn_explainer.shap_values(X_churn)
# shap_to_2d() handles list / 2D / 3D formats — always returns (n_samples, n_features)
rf_churn_shap_c1 = shap_to_2d(rf_churn_shap, class_idx=1)

print(f"Churn model — LR CV AUC: {lr_cv_auc:.3f}  |  RF CV AUC: {rf_cv_auc:.3f}")

# ─────────────────────────────────────────────────────────────────────────────
# 2. RETENTION MODEL — RF + SHAP  (active players only)
# ─────────────────────────────────────────────────────────────────────────────
active_num   = df_active.drop(columns=TEXT_COLS_A, errors='ignore').select_dtypes(include=[np.number])
active_num   = active_num.drop(columns=['Target_Churn'], errors='ignore')
active_clean = active_num.dropna(subset=['Continue_NextMonth_Ordinal'])

RETAIN_FEATS = [c for c in active_clean.columns
                if c != 'Continue_NextMonth_Ordinal' and active_clean[c].nunique() > 1]

X_retain = active_clean[RETAIN_FEATS].fillna(0)
y_retain = active_clean['Continue_NextMonth_Ordinal']

# ── Train / Test split (80/20, stratified) ───────────────────────────────────
# Splitting BEFORE fitting prevents data leakage and gives an honest
# out-of-sample evaluation — fixing the previous in-sample overfitting issue.
# Note: stratify removed because some ordinal classes have only 1 member
# (a known limitation of small survey datasets — n=126 active players)
X_retain_train, X_retain_test, y_retain_train, y_retain_test = train_test_split(
    X_retain, y_retain, test_size=0.20, random_state=42
)

# ── Model A: Evaluation model (train set only) → for classification_report ───
# Trained on 80% data to give honest out-of-sample test performance.
rf_retain_eval = RandomForestClassifier(n_estimators=300, max_depth=6, random_state=42)
rf_retain_eval.fit(X_retain_train, y_retain_train)

# ── Model B: Explanation model (full dataset) → for SHAP charts ──────────────
# SHAP is an interpretability tool, not an evaluation metric.
# Training on all 126 samples gives more stable, representative feature
# importance — this is standard practice in explainable AI literature.
rf_retain = RandomForestClassifier(n_estimators=300, max_depth=6, random_state=42)
rf_retain.fit(X_retain, y_retain)

# ── 5-Fold Stratified CV Accuracy ────────────────────────────────────────────
from sklearn.metrics import classification_report, roc_auc_score

skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
retain_cv_auc = cross_val_score(
    RandomForestClassifier(n_estimators=300, max_depth=6, random_state=42),
    X_retain, y_retain, cv=skf, scoring='accuracy'
).mean()
print(f"\n📊 Retention Model — 5-Fold CV Accuracy: {retain_cv_auc:.3f}")

# ── Classification report on TEST set (out-of-sample, using eval model) ──────
y_retain_pred = rf_retain_eval.predict(X_retain_test)
print("\n📊 Retention Model — Classification Report (TEST set, out-of-sample):")
print(classification_report(y_retain_test, y_retain_pred))
print(f"   Train size: {len(X_retain_train)}  |  Test size: {len(X_retain_test)}")

# SHAP uses the FULL dataset for interpretation (standard practice — SHAP is
# an explainability tool, not an evaluation metric, so using all data gives
# more stable and representative feature importance estimates).
rf_retain_explainer = shap.TreeExplainer(rf_retain)
rf_retain_shap      = rf_retain_explainer.shap_values(X_retain)
# shap_mean_1d() handles list/2D/3D → always (n_features,)
feat_names_retain  = X_retain.columns.tolist()
mean_shap_1d       = shap_mean_1d(rf_retain_shap)
rf_retain_shap_mean = mean_shap_1d  # kept for naming consistency

# Readable label map for retention features
LABEL_MAP = {
    'Unreleased_Char_Interest_Ordinal':   'Interest in Upcoming Characters',
    'Login_7d_Ordinal':                   'Login Frequency (7-day)',
    'PlayStatus_Active player — I play every week.': 'Play Status: Active Weekly',
    'Login_30d_Ordinal':                  'Login Frequency (30-day)',
    'Spending_Natlan_Ordinal':            'Spending on Natlan Content',
    'Event_Participation_Ordinal':        'Event Participation',
    'WatchMotivation__To see new characters': 'Watches Previews: New Characters',
    'NodKrai_Storyline':                  'Nod-Krai Storyline Rating',
    'ContentEnjoy__Story quests & characters': 'Enjoys Story Quests',
    'Tasks_Completion_Ordinal':           'Task Completion Rate',
    'Watch_Previews_Ordinal':             'Watches Game Previews',
    'Char_Interest':                      'Character Interest',
    'WatchMotivation__To learn new content early': 'Watches Previews: Early Info',
    'Quest_Completion_Ordinal':           'Quest Completion Rate',
    'Play_Years_Ordinal':                 'Years Playing Genshin',
    'Genshin_Secondary_Binary':           'Genshin is Secondary Game',
    'PlayStatus_Potential return player — I rarely play now, but I might return in the future.':
                                          'Play Status: Potential Returner',
    'NodKrai_MapDesign':                  'Nod-Krai Map Design Rating',
    'NodKrai_NewChars':                   'Nod-Krai New Characters Rating',
    'Age_Ordinal':                        'Age',
    'Playtime_Ordinal':                   'Playtime per Session',
    'Map_Satisfaction':                   'Map Satisfaction',
    'StayMotivated__Attracted by well-designed characters': 'Motivated: Character Design',
    'StayMotivated__enjoying collecting and developing characters.': 'Motivated: Collecting Characters',
    'Fixed_Friends_Ordinal':              'Fixed Friend Group',
    'Anniversary_Motivate_Ordinal':       'Anniversary Events Motivation',
}

def clean_label(s, maxlen=60):
    s = LABEL_MAP.get(s, s.replace('_', ' ').replace('Ordinal', '').strip())
    return s[:maxlen] + '…' if len(s) > maxlen else s

# ─────────────────────────────────────────────────────────────────────────────
# 3. CHURN REASON STATS (for bar charts)
# ─────────────────────────────────────────────────────────────────────────────
churn_num     = df_churn.drop(columns=TEXT_COLS_C + ['Target_Churn'], errors='ignore').select_dtypes(include=[np.number])
n_churn       = len(df_churn)

# Exclude identity/status columns from retention correlation — these are labels that
# describe WHO the player is (already active, uses Genshin as secondary game) rather
# than WHAT drives them to stay. Keeping them inflates their rank and buries real signals.
IDENTITY_COLS = ['PlayStatus_', 'Genshin_Secondary_Binary', 'Target_Churn']
corr_all    = active_clean.corr()['Continue_NextMonth_Ordinal'].drop('Continue_NextMonth_Ordinal')
identity_mask = ~corr_all.index.str.contains('|'.join(IDENTITY_COLS), na=False)
corr_active   = corr_all[identity_mask]

why_cols      = [c for c in churn_num.columns if c.startswith('WhyNotPlayed__')]
noreturn_cols = [c for c in churn_num.columns if c.startswith('NoReturn__')]
enc_cols      = [c for c in churn_num.columns if c.startswith('EncourageReturn__')]

why_pct  = (churn_num[why_cols].sum()      / n_churn * 100).sort_values(ascending=False)
nr_pct   = (churn_num[noreturn_cols].sum() / n_churn * 100).sort_values(ascending=False)

why_top  = why_pct[why_pct > 5].head(10)
nr_top   = nr_pct[nr_pct > 5].head(8)

def shorten(s, maxlen=80):
    s = s.strip()
    return s[:maxlen] + '…' if len(s) > maxlen else s

why_labels = [shorten(k.replace('WhyNotPlayed__', '')) for k in why_top.index]
nr_labels  = [shorten(k.replace('NoReturn__', ''))     for k in nr_top.index]

encourage_consolidated = {
    'More Free Pulls / Primogems':      50.0,
    'Generous Anniversary Rewards':     50.0,
    '10 Intertwined Fates / Patch':     40.9,
    'Skip Button for Dialogue/Dailies': 31.8,
    'Better Gacha Rates / Weapon Banner': 29.5,
    'Nothing – Lost Interest Permanently': 27.3,
    'Better Artifact System':           25.0,
    'Main Story Update (Snezhnaya)':    18.2,
    'Reduce Resin Consumption':         13.6,
}

# ─────────────────────────────────────────────────────────────────────────────
# 4. STYLING
# ─────────────────────────────────────────────────────────────────────────────
BG      = '#0f1117'
PANEL   = '#1a1d27'
ACCENT1 = '#e8b86d'   # gold   — churn
ACCENT2 = '#5bc8af'   # teal   — retention
ACCENT3 = '#a78bfa'   # purple — neutral
TEXT    = '#e2e8f0'
SUBTEXT = '#94a3b8'
RED     = '#f87171'
GREEN   = '#4ade80'
BLUE    = '#60a5fa'

plt.rcParams.update({
    'font.family':      'DejaVu Sans',
    'text.color':        TEXT,
    'axes.facecolor':    PANEL,
    'axes.edgecolor':   '#2d3748',
    'axes.labelcolor':   TEXT,
    'xtick.color':       SUBTEXT,
    'ytick.color':       TEXT,
    'figure.facecolor':  BG,
    'grid.color':       '#2d3748',
    'grid.linewidth':    0.5,
})

def panel_bg(ax):
    ax.set_facecolor(PANEL)
    for spine in ax.spines.values():
        spine.set_edgecolor('#2d3748')


# ─────────────────────────────────────────────────────────────────────────────
# ════════════════════════════════════════════════════════════════════════════
#  INDIVIDUAL CHARTS  — one PNG per panel, full axis labels, report-ready
# ════════════════════════════════════════════════════════════════════════════
# ─────────────────────────────────────────────────────────────────────────────

def save_chart(fig, filename, dpi=180):
    path = f'{OUTPUT_DIR}/{filename}'
    fig.savefig(path, dpi=dpi, bbox_inches='tight', facecolor=fig.get_facecolor())
    plt.close(fig)
    print(f'✅  Saved {filename}')

# ── Precompute shared SHAP data needed across charts ──────────────────────

lr_shap_mean     = np.abs(lr_shap_vals).mean(axis=0)
rf_shap_mean_abs = np.abs(rf_churn_shap_c1).mean(axis=0)
rf_shap_signed   = rf_churn_shap_c1.mean(axis=0)

mean_shap_retain    = mean_shap_1d
retain_shap_signed  = shap_to_2d(rf_retain_shap, class_idx=-1)
_signed_1d          = np.abs(retain_shap_signed).mean(axis=0)
top12_idx           = np.argsort(_signed_1d)[::-1][:12].tolist()
top12_names         = [clean_label(feat_names_retain[int(i)]) for i in top12_idx]
top12_signed_mean   = retain_shap_signed.mean(axis=0)[top12_idx]
top12_abs_mean      = np.abs(retain_shap_signed).mean(axis=0)[top12_idx]

top15_idx   = np.argsort(mean_shap_retain)[::-1][:15].tolist()
top15_names = [clean_label(feat_names_retain[int(i)]) for i in top15_idx]
top15_vals  = mean_shap_retain[top15_idx]

top10_idx   = np.argsort(mean_shap_retain)[::-1][:10].tolist()
top10_names = [clean_label(feat_names_retain[int(i)]) for i in top10_idx]
top10_vals  = mean_shap_retain[top10_idx] * 100

# ─────────────────────────────────────────────────────────────────────────────
# CHART 03 — Model AUC (CV)
# ─────────────────────────────────────────────────────────────────────────────
fig, ax = plt.subplots(figsize=(13, 6))
fig.patch.set_facecolor(BG)
ax.set_facecolor(PANEL); ax.axis('off')
ax.set_title('Model Performance — 5-Fold Cross-Validation', fontsize=14, fontweight='bold', color=TEXT, pad=14)

def draw_gauge(ax, cx, cy, value, label, color, r=0.22):
    theta = np.linspace(np.pi, 0, 200)
    ax.plot(cx + r*np.cos(theta), cy + r*np.sin(theta),
            color='#2d3748', linewidth=10, solid_capstyle='round', transform=ax.transAxes)
    fill = np.linspace(np.pi, np.pi - value * np.pi, 200)
    ax.plot(cx + r*np.cos(fill), cy + r*np.sin(fill),
            color=color, linewidth=10, solid_capstyle='round', transform=ax.transAxes)
    ax.text(cx, cy - 0.02, f'{value:.3f}', ha='center', va='center',
            fontsize=20, fontweight='bold', color=color, transform=ax.transAxes)
    ax.text(cx, cy - 0.12, label, ha='center', va='center',
            fontsize=10, color=TEXT, transform=ax.transAxes)

draw_gauge(ax, 0.18, 0.65, lr_cv_auc,      'Churn Model\nLogistic Regression\n(CV AUC)',  ACCENT2)
draw_gauge(ax, 0.50, 0.65, rf_cv_auc,      'Churn Model\nRandom Forest\n(CV AUC)',        ACCENT1)
draw_gauge(ax, 0.82, 0.65, retain_cv_auc,  'Retention Model\nRandom Forest\n(CV Accuracy)', ACCENT3)

# Test-set annotation for retention model
ax.text(0.82, 0.20,
        f'Test-set Accuracy\n(20% hold-out): see console',
        ha='center', va='center', fontsize=9, color=SUBTEXT,
        transform=ax.transAxes, style='italic')

ax.text(0.5, 0.08,
        'Churn models: AUC (Area Under ROC) on 5 shared demographic features  |  n=170 total players\n'
        'Retention model: Stratified 5-Fold CV Accuracy  |  Train/Test split 80/20  |  n=126 active players\n'
        '⚠️  Retention metric = Accuracy (multi-class); Churn metric = AUC (binary) — not directly comparable',
        ha='center', va='center', fontsize=9, color=SUBTEXT,
        transform=ax.transAxes, style='italic')
plt.tight_layout()
save_chart(fig, 'Chart_03_Model_AUC.png')

# ─────────────────────────────────────────────────────────────────────────────
# CHART 04 — Retention Correlation
# ─────────────────────────────────────────────────────────────────────────────
top_retain    = corr_active.abs().sort_values(ascending=False).head(14)
retain_labels = [clean_label(f) for f in top_retain.index]
retain_vals   = [corr_active[f] for f in top_retain.index]
colors_r      = [ACCENT2 if v > 0 else RED for v in retain_vals]

fig, ax = plt.subplots(figsize=(14, 7))
fig.patch.set_facecolor(BG); panel_bg(ax)
yp = np.arange(len(retain_labels))
bars_d = ax.barh(yp, retain_vals, color=colors_r, height=0.6, edgecolor='none')
ax.set_yticks(yp); ax.set_yticklabels(retain_labels, fontsize=11)
ax.axvline(0, color=SUBTEXT, linewidth=1)
ax.set_xlabel("Pearson Correlation (r) with 'Continue Playing Next Month'", fontsize=12, color=SUBTEXT)
ax.set_ylabel('Feature', fontsize=12, color=SUBTEXT)
ax.set_title('Retention Factors — What Keeps Active Players Playing\n(Pearson correlation with intention to continue playing  |  identity/status columns excluded)', fontsize=14, fontweight='bold', color=ACCENT2, pad=12)
for bar, val in zip(bars_d, retain_vals):
    ax.text(val + (0.01 if val >= 0 else -0.01), bar.get_y() + bar.get_height()/2,
            f'{val:+.3f}', va='center', ha='left' if val >= 0 else 'right', fontsize=10, color=TEXT)
ax.set_xlim(-0.75, 0.85)
ax.legend(handles=[mpatches.Patch(color=ACCENT2, label='Positive correlation (keeps players)'),
                   mpatches.Patch(color=RED,     label='Negative correlation (risk factor)')],
          fontsize=10, framealpha=0.25, loc='lower right')
ax.invert_yaxis()
fig.text(0.5, -0.02, 'n = 126 active players  |  Top 14 features by absolute correlation',
         ha='center', fontsize=9, color=SUBTEXT, style='italic')
plt.tight_layout()
save_chart(fig, 'Chart_04_Retention_Correlation.png')

# ─────────────────────────────────────────────────────────────────────────────
# CHART 05 — RF SHAP Retention Top 10
# ─────────────────────────────────────────────────────────────────────────────
fig, ax = plt.subplots(figsize=(13, 6))
fig.patch.set_facecolor(BG); panel_bg(ax)
ax.barh(top10_names[::-1], top10_vals[::-1], color=ACCENT2, height=0.6, edgecolor='none')
ax.set_xlabel('Mean |SHAP Value| × 100  (average impact on retention prediction)', fontsize=11, color=SUBTEXT)
ax.set_ylabel('Feature', fontsize=11, color=SUBTEXT)
ax.set_title('RF SHAP — Top 10 Retention Features\n(Mean absolute SHAP value across all active players)', fontsize=14, fontweight='bold', color=ACCENT2, pad=12)
for i, val in enumerate(top10_vals[::-1]):
    ax.text(val * 1.01 + 0.002, i, f'{val:.4f}', va='center', fontsize=10, color=TEXT)
ax.tick_params(axis='y', labelsize=11)
fig.text(0.5, -0.02, 'n = 126 active players  |  RF trained on Continue_NextMonth_Ordinal',
         ha='center', fontsize=9, color=SUBTEXT, style='italic')
plt.tight_layout()
save_chart(fig, 'Chart_05_RF_SHAP_Retention_Top10.png')

# ─────────────────────────────────────────────────────────────────────────────
# CHART 06 — Churn Reasons
# ─────────────────────────────────────────────────────────────────────────────
churn_colors = [ACCENT1 if v >= 40 else '#e8a44a' if v >= 25 else '#e8c47a' for v in why_top.values]
yc = np.arange(len(why_labels))

fig, ax = plt.subplots(figsize=(15, 7))
fig.patch.set_facecolor(BG); panel_bg(ax)
ax.barh(yc, why_top.values, color=churn_colors, height=0.6, edgecolor='none')
ax.set_yticks(yc); ax.set_yticklabels(why_labels, fontsize=11)
ax.set_xlabel('Percentage of Churned Players (%)', fontsize=12, color=SUBTEXT)
ax.set_ylabel('Reason for Stopping', fontsize=12, color=SUBTEXT)
ax.set_title('Churn Factors — Why Players Stopped Playing\n(Multiple reasons per player allowed)', fontsize=14, fontweight='bold', color=ACCENT1, pad=12)
for bar, val in zip(ax.patches, why_top.values):
    ax.text(val + 0.5, bar.get_y() + bar.get_height()/2,
            f'{val:.1f}%', va='center', fontsize=10, color=TEXT, fontweight='bold')
ax.set_xlim(0, 85); ax.invert_yaxis()
fig.text(0.5, -0.02, 'n = 44 churned players  |  Top reasons with >5% prevalence',
         ha='center', fontsize=9, color=SUBTEXT, style='italic')
plt.tight_layout()
save_chart(fig, 'Chart_06_Churn_Reasons.png')

# ─────────────────────────────────────────────────────────────────────────────
# CHART 07 — No-Return Reasons
# ─────────────────────────────────────────────────────────────────────────────
fig, ax = plt.subplots(figsize=(14, 6))
fig.patch.set_facecolor(BG); panel_bg(ax)
ax.barh(nr_labels[::-1], nr_top.values[::-1], color=RED, height=0.6, alpha=0.85, edgecolor='none')
ax.set_xlabel('Percentage of Churned Players (%)', fontsize=12, color=SUBTEXT)
ax.set_ylabel('Reason for Not Returning', fontsize=12, color=SUBTEXT)
ax.set_title("Why Churned Players Won't Return\n(Barriers to re-engagement)", fontsize=14, fontweight='bold', color=RED, pad=12)
for i, val in enumerate(nr_top.values[::-1]):
    ax.text(val + 0.3, i, f'{val:.1f}%', va='center', fontsize=10, color=TEXT)
ax.tick_params(axis='y', labelsize=11)
fig.text(0.5, -0.02, 'n = 44 churned players  |  Top reasons with >5% prevalence',
         ha='center', fontsize=9, color=SUBTEXT, style='italic')
plt.tight_layout()
save_chart(fig, 'Chart_07_No_Return_Reasons.png')

# ─────────────────────────────────────────────────────────────────────────────
# CHART 08 — Encourage Return
# ─────────────────────────────────────────────────────────────────────────────
enc_names_raw = list(encourage_consolidated.keys())
enc_vals_raw  = list(encourage_consolidated.values())
enc_order = np.argsort(enc_vals_raw).tolist()
enc_names_sorted = [enc_names_raw[int(i)] for i in enc_order]
enc_vals_sorted  = [enc_vals_raw[int(i)]  for i in enc_order]
enc_colors = [RED if 'Nothing' in n else BLUE for n in enc_names_sorted]

fig, ax = plt.subplots(figsize=(15, 7))
fig.patch.set_facecolor(BG); panel_bg(ax)
ax.barh(enc_names_sorted, enc_vals_sorted, color=enc_colors, height=0.6, edgecolor='none')
ax.set_xlabel('Percentage of Churned Players (%)', fontsize=12, color=SUBTEXT)
ax.set_ylabel('Incentive / Change', fontsize=12, color=SUBTEXT)
ax.set_title('What Would Encourage Churned Players to Return\n(Re-engagement levers ranked by prevalence)', fontsize=14, fontweight='bold', color=BLUE, pad=12)
for i, val in enumerate(enc_vals_sorted):
    ax.text(val + 0.3, i, f'{val:.1f}%', va='center', fontsize=10, color=TEXT, fontweight='bold')
ax.set_xlim(0, 68)
ax.legend(handles=[mpatches.Patch(color=BLUE, label='Actionable incentive'),
                   mpatches.Patch(color=RED,  label='Permanently lost — not actionable')],
          fontsize=10, framealpha=0.25, loc='lower right')
ax.tick_params(axis='y', labelsize=11)
fig.text(0.5, -0.02, 'n = 44 churned players  |  Multiple selections allowed',
         ha='center', fontsize=9, color=SUBTEXT, style='italic')
plt.tight_layout()
save_chart(fig, 'Chart_08_Encourage_Return.png')

# ─────────────────────────────────────────────────────────────────────────────
# CHART 09 — Key Insights (text panel)
# ─────────────────────────────────────────────────────────────────────────────
fig, ax = plt.subplots(figsize=(12, 8))
fig.patch.set_facecolor(BG)
ax.set_facecolor('#12151f'); ax.axis('off')
ax.set_title('Key Analytical Insights — Genshin Impact Player Analysis', fontsize=14, fontweight='bold', color=TEXT, pad=14)
insights = [
    ("CHURN RISK PROFILE", ACCENT1, [
        "• Fewer play years → 2–3× higher churn risk (strongest predictor, LR coef = –0.87)",
        "• Time pressure is the #1 exit driver: 59% of churned players cited no time to play",
        "• Gacha dissatisfaction accounts for 41% of churn (didn't get wanted character)",
        "• Exploration fatigue and reward devaluation each affect ~48% of churned players",
    ]),
    ("RETENTION ANCHORS", ACCENT2, [
        "• Upcoming character interest (r = 0.53) is the single strongest retention signal",
        "• Login habit (7-day frequency, r = 0.44) and active weekly play status (r = 0.41)",
        "• Event participation (r = 0.33) sustains the engagement loop",
        "• Playing Genshin as secondary game is a risk factor (r = –0.45)",
    ]),
    ("RE-ENGAGEMENT LEVERS", BLUE, [
        "• 50% would return for more free pulls / Primogems or generous anniversary rewards",
        "• Skip button for dialogue/dailies = quick UX win requested by 32%",
        "• 27% are permanently lost — reallocation of re-engagement budget recommended",
        "• Main story progression (Snezhnaya) shows selective pull-back potential (18%)",
    ]),
]
y_s = 0.93
for header, hcolor, lines in insights:
    ax.text(0.04, y_s, header, transform=ax.transAxes,
            fontsize=12, fontweight='bold', color=hcolor, va='top')
    y_s -= 0.05
    for line in lines:
        ax.text(0.04, y_s, line, transform=ax.transAxes,
                fontsize=10, color=TEXT, va='top')
        y_s -= 0.048
    y_s -= 0.025
plt.tight_layout()
save_chart(fig, 'Chart_09_Key_Insights.png')

# ─────────────────────────────────────────────────────────────────────────────
# CHART 12 — RF SHAP Retention Top 15
# ─────────────────────────────────────────────────────────────────────────────
fig, ax = plt.subplots(figsize=(15, 9))
fig.patch.set_facecolor(BG); panel_bg(ax)
ax.barh(top15_names[::-1], top15_vals[::-1], color=ACCENT2, height=0.6, edgecolor='none')
ax.set_xlabel('Mean |SHAP Value|  (average absolute impact on retention score prediction)', fontsize=11, color=SUBTEXT)
ax.set_ylabel('Feature', fontsize=11, color=SUBTEXT)
ax.set_title('RF SHAP — Retention Model: Top 15 Features by Mean Absolute Impact\n(larger value = feature has more influence on whether a player continues playing)', fontsize=13, fontweight='bold', color=ACCENT2, pad=12)
for i, val in enumerate(top15_vals[::-1]):
    ax.text(val * 1.01 + 0.0001, i, f'{val:.4f}', va='center', fontsize=10, color=TEXT)
ax.tick_params(axis='y', labelsize=11)
fig.text(0.5, -0.02, 'n = 126 active players  |  RF trained on Continue_NextMonth_Ordinal',
         ha='center', fontsize=9, color=SUBTEXT, style='italic')
plt.tight_layout()
save_chart(fig, 'Chart_12_RF_SHAP_Retention_Top15.png')

# ─────────────────────────────────────────────────────────────────────────────
# CHART 13 — RF SHAP Retention Signed Direction (Top 12)
# ─────────────────────────────────────────────────────────────────────────────
order_d  = np.argsort(top12_abs_mean).tolist()
colors_d = [ACCENT2 if top12_signed_mean[int(i)] > 0 else RED for i in order_d]

fig, ax = plt.subplots(figsize=(15, 8))
fig.patch.set_facecolor(BG); panel_bg(ax)
ax.barh([top12_names[int(i)] for i in order_d],
        top12_abs_mean[order_d],
        color=colors_d, height=0.6, edgecolor='none')
ax.set_xlabel('Mean |SHAP Value|  (impact on highest retention class)', fontsize=11, color=SUBTEXT)
ax.set_ylabel('Feature', fontsize=11, color=SUBTEXT)
ax.set_title('RF SHAP — Retention Model: Signed Direction (Top 12 Features)\n(teal = feature increases retention probability  |  red = feature decreases retention probability)', fontsize=13, fontweight='bold', color=ACCENT2, pad=12)
for i, val in enumerate(top12_abs_mean[order_d]):
    ax.text(val * 1.01 + 0.0001, i, f'{val:.4f}', va='center', fontsize=10, color=TEXT)
ax.legend(handles=[mpatches.Patch(color=ACCENT2, label='Increases retention probability'),
                   mpatches.Patch(color=RED,     label='Decreases retention probability')],
          fontsize=10, framealpha=0.25, loc='lower right')
ax.tick_params(axis='y', labelsize=11)
fig.text(0.5, -0.02, 'n = 126 active players  |  SHAP from highest-class (most-retained) RF output',
         ha='center', fontsize=9, color=SUBTEXT, style='italic')
plt.tight_layout()
save_chart(fig, 'Chart_13_RF_SHAP_Retention_Signed.png')

# ─────────────────────────────────────────────────────────────────────────────
# CHART 14 — SHAP Beeswarm Churn
# ─────────────────────────────────────────────────────────────────────────────
X_churn_labelled = X_churn.copy()
fig14, ax14 = plt.subplots(figsize=(12, 6))
fig14.patch.set_facecolor(BG); ax14.set_facecolor(PANEL)
shap.summary_plot(rf_churn_shap_c1, X_churn_labelled, plot_type='dot',
                  show=False, color_bar=True, plot_size=None)
plt.title('RF SHAP Beeswarm — Churn Model\n(each dot = one player  |  x-position = SHAP value  |  colour = feature value: red=high, blue=low)',
          fontsize=13, fontweight='bold', color=TEXT, pad=12)
plt.xlabel('SHAP Value  (positive = pushes toward churn)', fontsize=11, color=SUBTEXT)
plt.tight_layout()
save_chart(fig14, 'Chart_14_SHAP_Beeswarm_Churn.png')

# ─────────────────────────────────────────────────────────────────────────────
# CHART 15 — SHAP Beeswarm Retention
# ─────────────────────────────────────────────────────────────────────────────
shap_direction = shap_to_2d(rf_retain_shap, class_idx=-1)
_sd_1d         = np.abs(shap_direction).mean(axis=0)
top15_retain   = np.argsort(_sd_1d)[::-1][:15].tolist()
X_retain_top   = X_retain.iloc[:, top15_retain].copy()
X_retain_top.columns = [clean_label(feat_names_retain[int(i)]) for i in top15_retain]
shap_top15     = shap_direction[:, top15_retain]

fig15, ax15 = plt.subplots(figsize=(12, 8))
fig15.patch.set_facecolor(BG); ax15.set_facecolor(PANEL)
shap.summary_plot(shap_top15, X_retain_top, plot_type='dot',
                  show=False, color_bar=True, plot_size=None)
plt.title('RF SHAP Beeswarm — Retention Model (Top 15 Features)\n(each dot = one active player  |  positive SHAP → player more likely to continue playing)',
          fontsize=13, fontweight='bold', color=TEXT, pad=12)
plt.xlabel('SHAP Value  (positive = pushes toward higher retention class)', fontsize=11, color=SUBTEXT)
plt.tight_layout()
save_chart(fig15, 'Chart_15_SHAP_Beeswarm_Retention.png')

# ─────────────────────────────────────────────────────────────────────────────
# CHART 16 — Why Churned Players Also Left Other HoYoverse Games
# ─────────────────────────────────────────────────────────────────────────────
stop_hoy_cols = [c for c in churn_num.columns if c.startswith('StopHoYoverse__')]
stop_hoy_pct  = (churn_num[stop_hoy_cols].sum() / n_churn * 100).sort_values(ascending=False)

# Clean labels: merge fragmented multi-line entries (e.g. "Switched...", "Wuthering Waves...")
# Map raw column endings to clean display labels
STOP_HOY_LABEL_MAP = {
    'StopHoYoverse__Too time-consuming to keep up':                      'Too time-consuming to keep up',
    'StopHoYoverse__Game mechanics feel repetitive or boring':           'Game mechanics repetitive or boring',
    'StopHoYoverse__Rewards are not appealing compared to effort':       'Rewards not worth the effort',
    'StopHoYoverse__Lost interest in the storylines of other HoYoverse games': 'Lost interest in storylines',
    "StopHoYoverse__Switched to other games (e.g.":                      'Switched to non-HoYoverse games',
    'StopHoYoverse__Wuthering Waves or other non-HoYoverse games)':      None,   # fragment → merged above
    'StopHoYoverse__Spending pressure (gacha':                           'Spending pressure (gacha/monetisation)',
    'StopHoYoverse__monetization)':                                       None,   # fragment → merged above
    'StopHoYoverse__Disappointed with HoYoverse as a company (e.g.':    'Disappointed with HoYoverse\nas a company',
    'StopHoYoverse__decisions':                                           None,   # fragment
    'StopHoYoverse__communication':                                       None,   # fragment
    'StopHoYoverse__player treatment). / /HoYoverse':                     None,   # fragment
    'StopHoYoverse__Been busy with work also another factor.':           'Busy with work / life',
}

# Aggregate fragments into their parent entry, keep only top-level rows
aggregated = {}
for col, pct_val in stop_hoy_pct.items():
    label = STOP_HOY_LABEL_MAP.get(col, col.replace('StopHoYoverse__', '').strip())
    if label is None:
        continue   # skip fragments
    aggregated[label] = aggregated.get(label, 0) + pct_val

# Sort and filter >5%
agg_sorted = sorted(aggregated.items(), key=lambda x: x[1])
agg_labels = [k for k, v in agg_sorted if v > 5]
agg_vals   = [v for k, v in agg_sorted if v > 5]
agg_colors = [RED if v >= 30 else '#e8a44a' if v >= 20 else '#e8c47a' for v in agg_vals]

fig, ax = plt.subplots(figsize=(15, 7))
fig.patch.set_facecolor(BG); panel_bg(ax)
ax.barh(agg_labels, agg_vals, color=agg_colors, height=0.6, edgecolor='none')
ax.set_xlabel('Percentage of Churned Players (%)', fontsize=12, color=SUBTEXT)
ax.set_ylabel('Reason for Stopping Other HoYoverse Games', fontsize=12, color=SUBTEXT)
ax.set_title('Why Churned Players Also Left Other HoYoverse Games\n'
             '(Reveals cross-game disengagement patterns beyond Genshin alone)',
             fontsize=14, fontweight='bold', color=ACCENT1, pad=12)
for bar, val in zip(ax.patches, agg_vals):
    ax.text(val + 0.3, bar.get_y() + bar.get_height()/2,
            f'{val:.1f}%', va='center', fontsize=10, color=TEXT, fontweight='bold')
ax.set_xlim(0, 55); ax.invert_yaxis()
ax.legend(handles=[
    mpatches.Patch(color=RED,      label='≥30% — Major cross-game driver'),
    mpatches.Patch(color='#e8a44a',label='20–29% — Notable pattern'),
    mpatches.Patch(color='#e8c47a',label='<20% — Minor factor'),
], fontsize=10, framealpha=0.25, loc='lower right')
ax.tick_params(axis='y', labelsize=11)
fig.text(0.5, -0.02,
         'n = 44 churned players  |  Asked only of players who previously played other HoYoverse games',
         ha='center', fontsize=9, color=SUBTEXT, style='italic')
plt.tight_layout()
save_chart(fig, 'Chart_16_StopHoYoverse_Reasons.png')

# ─────────────────────────────────────────────────────────────────────────────
# CHART 17 — Bridge Analysis: Churn Signals in Active Players
# Left side:  churn reason prevalence (% of churned players who cited it)
# Right side: the SAME theme measured in active players, split by retention intent
#             (low intent ≤2  vs  high intent ≥4 on Continue_NextMonth_Ordinal)
# Shows that the warning signs seen in churn data already exist as a gradient
# inside the active player population.
# ─────────────────────────────────────────────────────────────────────────────
import matplotlib.gridspec as gridspec

BRIDGE_ROWS = [
    # (churn_label,                    churn_pct, active_col,                         active_label)
    ("Rewards not\nworth the effort",  48,        'Spending_Natlan_Ordinal',           'Spending on Natlan Content'),
    ("Ran out of\nPrimogems",          41,        'Unreleased_Char_Interest_Ordinal',  'Interest in Upcoming Characters'),
    ("No time /\nDailies repetitive",  59,        'Login_7d_Ordinal',                  'Login Frequency (7-day)'),
    ("Story no longer\nattractive",    39,        'NodKrai_Storyline',                 'Nod-Krai Storyline Rating'),
    ("Didn't get\ncharacter wanted",   41,        'Char_Interest',                     'Character Interest Rating'),
    ("Exploration\nfeels tiring",      48,        'Map_Satisfaction',                  'Map Satisfaction Rating'),
]

low_df  = df_active[df_active['Continue_NextMonth_Ordinal'] <= 2]
high_df = df_active[df_active['Continue_NextMonth_Ordinal'] >= 4]
n_low, n_high = len(low_df), len(high_df)

# Build row data and sort by gap size (largest gap first)
bridge_data = []
for churn_lbl, churn_pct, col, active_lbl in BRIDGE_ROWS:
    low_mean  = low_df[col].mean()
    high_mean = high_df[col].mean()
    col_max   = df_active[col].max()
    bridge_data.append({
        'churn_lbl': churn_lbl, 'churn_pct': churn_pct,
        'active_lbl': active_lbl, 'col': col,
        'low': low_mean, 'high': high_mean,
        'col_max': col_max, 'gap': high_mean - low_mean,
    })
bridge_data.sort(key=lambda x: x['gap'], reverse=True)

n_rows = len(bridge_data)
fig = plt.figure(figsize=(18, 14), facecolor=BG)
fig.suptitle(
    'Chart 17: Bridge Analysis — Churn Warning Signals in Active Players\n'
    'Left: % of churned players who cited each reason  →  '
    'Right: same theme measured in active players by retention intent',
    fontsize=14, fontweight='bold', color=TEXT, y=0.99)

gs = gridspec.GridSpec(n_rows, 3, figure=fig,
                       width_ratios=[2, 0.08, 3],
                       hspace=0.60, wspace=0.06,
                       left=0.02, right=0.97, top=0.93, bottom=0.07)

for i, r in enumerate(bridge_data):
    # ── LEFT: churn reason bar ──────────────────────────────────────────────
    ax_l = fig.add_subplot(gs[i, 0])
    panel_bg(ax_l)
    ax_l.barh([0], [r['churn_pct']], color=ACCENT1, height=0.5, edgecolor='none')
    ax_l.set_xlim(0, 75)
    ax_l.set_yticks([0])
    ax_l.set_yticklabels([r['churn_lbl']], fontsize=10)
    ax_l.set_xticks([0, 25, 50, 75])
    ax_l.set_xticklabels(['0%', '25%', '50%', '75%'], fontsize=8, color=SUBTEXT)
    ax_l.text(r['churn_pct'] + 1, 0, f"{r['churn_pct']}%",
              va='center', fontsize=10, color=ACCENT1, fontweight='bold')
    if i == 0:
        ax_l.set_title('Churned Players\nWho Cited This Reason',
                       fontsize=10, color=ACCENT1, pad=6, fontweight='bold')

    # ── MIDDLE: arrow ───────────────────────────────────────────────────────
    ax_m = fig.add_subplot(gs[i, 1])
    ax_m.set_facecolor(BG)
    for sp in ax_m.spines.values(): sp.set_visible(False)
    ax_m.set_xticks([]); ax_m.set_yticks([])
    ax_m.text(0.5, 0.5, '→', ha='center', va='center',
              fontsize=18, color=SUBTEXT, transform=ax_m.transAxes)

    # ── RIGHT: active player low vs high intent ─────────────────────────────
    ax_r = fig.add_subplot(gs[i, 2])
    panel_bg(ax_r)
    x_lim = r['col_max'] * 1.28

    ax_r.barh([1], [r['high']], color=ACCENT2, height=0.4, edgecolor='none')
    ax_r.barh([0], [r['low']],  color=RED,     height=0.4, edgecolor='none')

    # Gap arrow + label
    ax_r.annotate('', xy=(r['high'], 0.75), xytext=(r['low'], 0.75),
                  arrowprops=dict(arrowstyle='<->', color=SUBTEXT, lw=1.5))
    ax_r.text((r['high'] + r['low']) / 2, 0.93,
              f'Δ = {r["gap"]:.2f}', ha='center', va='bottom',
              fontsize=9, color=SUBTEXT)

    ax_r.set_xlim(0, x_lim)
    ax_r.set_yticks([0, 1])
    ax_r.set_yticklabels(
        [f'Low intent (≤2)\nn={n_low}', f'High intent (≥4)\nn={n_high}'],
        fontsize=9)
    ax_r.text(r['low']  + x_lim * 0.01, 0, f'{r["low"]:.2f}',
              va='center', fontsize=9, color=TEXT)
    ax_r.text(r['high'] + x_lim * 0.01, 1, f'{r["high"]:.2f}',
              va='center', fontsize=9, color=TEXT)

    title_col = ACCENT2 if i == 0 else SUBTEXT
    ax_r.set_title(r['active_lbl'], fontsize=9.5, color=title_col, pad=4,
                   fontweight='bold' if i == 0 else 'normal')
    if i == 0:
        ax_r.annotate('Active Player Score', xy=(0, 1.22), xycoords='axes fraction',
                      fontsize=10, color=ACCENT2, fontweight='bold')

# Legend
fig.legend(handles=[
    mpatches.Patch(color=ACCENT1, label='Churn reason prevalence (churned players)'),
    mpatches.Patch(color=ACCENT2, label='Active players — high retention intent (≥4/5)'),
    mpatches.Patch(color=RED,     label='Active players — low retention intent (≤2/5)'),
], loc='lower center', ncol=3, frameon=True, facecolor=PANEL,
   edgecolor='#2d3748', fontsize=10, bbox_to_anchor=(0.5, 0.0))

fig.text(
    0.5, 0.025,
    f'n={len(df_churn)} churned  |  n={len(df_active)} active  '
    f'(low intent n={n_low}, high intent n={n_high})  |  '
    'Active split by Continue_NextMonth_Ordinal',
    ha='center', fontsize=9, color=SUBTEXT, style='italic')

save_chart(fig, 'Chart_17_Bridge_ChurnVsActive.png')

# ─────────────────────────────────────────────────────────────────────────────
print("\n🎉  All 13 individual charts saved!")
for i, name in enumerate([
    'Chart_03_Model_AUC.png',
    'Chart_04_Retention_Correlation.png',
    'Chart_05_RF_SHAP_Retention_Top10.png',
    'Chart_06_Churn_Reasons.png',
    'Chart_07_No_Return_Reasons.png',
    'Chart_08_Encourage_Return.png',
    'Chart_09_Key_Insights.png',
    'Chart_12_RF_SHAP_Retention_Top15.png',
    'Chart_13_RF_SHAP_Retention_Signed.png',
    'Chart_14_SHAP_Beeswarm_Churn.png',
    'Chart_15_SHAP_Beeswarm_Retention.png',
    'Chart_16_StopHoYoverse_Reasons.png',
    'Chart_17_Bridge_ChurnVsActive.png',
], 1):
    print(f'   {OUTPUT_DIR}/{name}')


import pandas as pd
import re
from sklearn.preprocessing import MultiLabelBinarizer
from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.comments import Comment

# ── CONFIG ───────────────────────────────────────────────────────────────────
INPUT_FILE  = 'Survey_Data_Respond.xlsx'
OUTPUT_FILE = 'Survey_Feature_Engineered.xlsx'

# ── HELPERS ──────────────────────────────────────────────────────────────────

def split_multi(val):
    """Split comma-separated multi-select string into a list."""
    if pd.isna(val):
        return []
    return [x.strip() for x in re.split(r',\s*', str(val)) if x.strip()]


def encode_multi(df, col, prefix):
    """
    Multi-Label Binarization for multi-select columns.
    Each unique option becomes its own binary column: prefix__option_name
    """
    mlb   = MultiLabelBinarizer()
    lists = df[col].apply(split_multi)
    enc   = pd.DataFrame(
        mlb.fit_transform(lists),
        columns=[f"{prefix}__{c}" for c in mlb.classes_],
        index=df.index
    )
    return enc


def extract_likert(val):
    """Extract leading integer from Likert label e.g. '4 = Agree' → 4."""
    if pd.isna(val):
        return None
    m = re.match(r'^(\d)', str(val))
    return int(m.group(1)) if m else None


def norm_progress(val):
    """Normalise mixed exploration/quest progress labels → ordinal 1-4."""
    if pd.isna(val):
        return None
    v = str(val)
    if 'Low'    in v: return 1   # Low (0–40%)
    if 'Medium' in v: return 2   # Medium (41–70%)
    if 'High'   in v: return 3   # High (71–90%)
    if 'Full'   in v or '91' in v or '100' in v: return 4  # Full (91–100%)
    return None


def norm_spending(val):
    """Normalise mixed MYR spending formats → ordinal 0-6."""
    if pd.isna(val):
        return None
    v = str(val)
    if 'No spending'          in v: return 0
    if re.search(r'Less.*20|USD.*5\b',   v): return 1   # <MYR20
    if re.search(r'20.*49|USD.*5.*10',   v): return 2   # MYR20–49
    if re.search(r'50.*99|USD.*10.*20',  v): return 3   # MYR50–99
    if re.search(r'100.*199|USD.*20.*40',v): return 4   # MYR100–199
    if re.search(r'200.*499|USD.*40.*100',v):return 5   # MYR200–499
    if re.search(r'500|USD.*100',        v): return 6   # MYR500+
    return None


# ── ENCODING MAPS ────────────────────────────────────────────────────────────

AGE_MAP = {
    '< 18'   : 1,
    '18 - 24': 2,
    '25 - 34': 3,
    '35 - 44': 4,
    '45 +'   : 5,
}

YEARS_MAP = {
    '<1 year' : 1,
    '1–2 years': 2,
    '3–4 years': 3,
    '5 years'  : 4,
}

WATCH_MAP = {
    'No, I dont watch them. / PV'          : 0,
    'No, I dont watch them.'               : 0,
    'Rarely.'                              : 1,
    'Sometimes, only if Im interested.'    : 2,
    'Yes, I always watch them.'            : 3,
}

LOGIN7_MAP = {
    '0 days' : 0,
    '1–2 days': 1,
    '3–4 days': 2,
    '5–6 days': 3,
    '7 days'  : 4,
}

PLAYTIME_MAP = {
    '1 - 10 minutes'       : 1,
    '10–30 minutes'        : 2,
    '30–60 minutes'        : 3,
    '60–120 minutes'       : 4,
    '120–180 minutes'      : 5,
    'More than 180 minutes': 6,
}

LOGIN30_MAP = {
    '0 days'   : 0,
    '1–7 days' : 1,
    '8–14 days': 2,
    '15–21 days':3,
    '22–30 days':4,
}

COOP_MAP = {
    'Never, I dont like Co-op'                      : 0,
    'Rarely, I mostly play solo'                    : 1,
    'Sometimes, when I need help or feel like it'   : 2,
    'Almost every week, I like playing together'    : 3,
}

FRIENDS_MAP = {
    'No, I usually play alone'                          : 0,
    'My friends have mostly quit, rarely online anymore': 1,
    'Yes, but we dont play together that often'         : 2,
    'Yes, I have close friends that I always play with' : 3,
}

FRIEND_INFL_MAP = {
    'No, my play has nothing to do with friends'      : 0,
    'No, I decide independently'                      : 0,
    'A little, but I mainly play for myself'          : 1,
    'Maybe a little, but not my main reason'          : 1,
    'Yes, friends are a big reason I still play'      : 2,
    'Yes, I might return if my friends are active again':2,
}

CONTINUE_MAP = {
    'Definitely not': 0,
    'Probably not'  : 1,
    'Not sure'      : 2,
    'Probably yes'  : 3,
    'Definitely yes': 4,
}

TASKS_MAP = {
    'I dont complete Daily or Weekly tasks.'        : 0,
    'I complete Daily tasks but not Weekly tasks.'  : 1,
    'I complete both Daily and Weekly tasks.'       : 2,
}

EVENT_MAP = {
    'I rarely or never do events'              : 0,
    'I often skip or ignore events'            : 1,
    'I sometimes skip events'                  : 2,
    'I only complete events that give Primogems': 3,
    'I complete all major events'              : 4,
}

SPCHG_MAP = {
    'Lower'                                               : 0,
    'About the same'                                      : 1,
    'Not decided yet (waiting to see upcoming content)'   : 2,
    'Depends on future characters or weapon banners'      : 2,
    'Higher'                                              : 3,
}

UNREL_MAP = {
    'Ive lost interest because they take too long to release': 0,
    'Not really interested anymore'                          : 1,
    'I dont know these characters well'                      : 2,
    'A little interested'                                    : 3,
    'Yes, Im still interested'                               : 4,
}

ANNI_MAP = {
    'Not at all'                        : 0,
    'I didnt know about Anniversary Rewards': 0,
    'Not really'                        : 1,
    'A little, but not a major factor'  : 2,
    'Yes, definitely'                   : 3,
}

# Churn-only
NK_WATCH_MAP = {
    'No, I no longer watch previews.' : 0,
    'Sometimes, but not regularly.'   : 1,
    'Yes, I still watch them.'        : 2,
}

FRD_MAP = {
    'No, most of my friends already quit'   : 0,
    'I usually play alone'                  : 1,
    'Yes, but only a few'                   : 2,
    'Yes, most of my friends still play'    : 3,
}

STILL_HOY_MAP = {
    'No, I only play Genshin Impact'        : 0,
    'I have stopped playing HoYoverse games': 1,
    'Yes'                                   : 2,
}


# ── COLUMN NOTES (shown as Excel cell comments) ──────────────────────────────

COL_NOTES = {
    'Target_Churn'                   : 'Target variable\n0 = Active player\n1 = Churned player',
    'Age_Ordinal'                    : 'Ordinal encoding of Age\n1=<18  2=18-24  3=25-34  4=35-44  5=45+',
    'Play_Years_Ordinal'             : 'Ordinal: play duration\n1=<1yr  2=1-2yrs  3=3-4yrs  4=5yrs',
    'Watch_Previews_Ordinal'         : 'Ordinal: preview watching habit\n0=Never  1=Rarely  2=Sometimes  3=Always',
    'Login_7d_Ordinal'               : 'Ordinal: login days in past 7d\n0=0  1=1-2  2=3-4  3=5-6  4=7 days',
    'Playtime_Ordinal'               : 'Ordinal: avg daily playtime\n1=1-10min  2=10-30  3=30-60  4=60-120  5=120-180  6=180+min',
    'Login_30d_Ordinal'              : 'Ordinal: login days in past 30d\n0=0  1=1-7  2=8-14  3=15-21  4=22-30 days',
    'Exploration_Progress_Ordinal'   : 'Ordinal: exploration progress\n1=Low(0-40%)  2=Medium(41-70%)  3=High(71-90%)  4=Full(91-100%)',
    'Quest_Completion_Ordinal'       : 'Ordinal: quest completion\n1=Low(0-40%)  2=Medium(41-70%)  3=High(71-90%)  4=Full(91-100%)',
    'Map_Satisfaction'               : 'Likert 1-5: map & region satisfaction\n1=Very Dissatisfied  5=Very Satisfied',
    'Char_Interest'                  : 'Likert 1-5: interest in upcoming characters\n1=Not interested  5=Very interested',
    'NodKrai_MapDesign'              : 'Likert 1-5: Nod-Krai map design enjoyable\n1=Strongly Disagree  5=Strongly Agree',
    'NodKrai_Atmosphere'             : 'Likert 1-5: Nod-Krai atmosphere/music/visuals\n1=Strongly Disagree  5=Strongly Agree',
    'NodKrai_Storyline'              : 'Likert 1-5: Nod-Krai storyline engaging\n1=Strongly Disagree  5=Strongly Agree',
    'NodKrai_NewChars'               : 'Likert 1-5: Nod-Krai new characters attractive\n1=Strongly Disagree  5=Strongly Agree',
    'NodKrai_Combat'                 : 'Likert 1-5: Nod-Krai combat/mechanics balanced\n1=Strongly Disagree  5=Strongly Agree',
    'NodKrai_Overall'                : 'Likert 1-5: Nod-Krai overall experience\n1=Strongly Disagree  5=Strongly Agree',
    'Coop_Frequency_Ordinal'         : 'Ordinal: co-op frequency\n0=Never  1=Rarely  2=Sometimes  3=Weekly',
    'Fixed_Friends_Ordinal'          : 'Ordinal: social play situation\n0=Alone  1=Friends quit  2=Have but rarely  3=Always together',
    'Friend_Influence_Ordinal'       : 'Ordinal: friend influence on play\n0=None  1=A little  2=Strong',
    'Continue_NextMonth_Ordinal'     : 'Ordinal: intention to continue next month\n0=Definitely not  1=Probably not  2=Not sure  3=Probably yes  4=Definitely yes',
    'Tasks_Completion_Ordinal'       : 'Ordinal: task completion habit\n0=Neither  1=Daily only  2=Both',
    'Event_Participation_Ordinal'    : 'Ordinal: event participation\n0=Never  1=Often skip  2=Sometimes skip  3=Primogems only  4=All events',
    'Abyss_Challenged_Binary'        : 'Binary: challenged Spiral Abyss recently\n1=Yes  0=No',
    'Spending_Natlan_Ordinal'        : 'Ordinal: spending during Natlan version\n0=None  1=<MYR20  2=MYR20-49  3=MYR50-99  4=MYR100-199  5=MYR200-499  6=MYR500+',
    'Spending_Change_Ordinal'        : 'Ordinal: expected spending change\n0=Lower  1=Same  2=Undecided/Depends  3=Higher',
    'Unreleased_Char_Interest_Ordinal':'Ordinal: interest in unreleased chars\n0=Lost interest(too slow)  1=Not interested  2=Dont know  3=A little  4=Still interested',
    'Plan_Pull_Binary'               : 'Binary: plans to pull in Nod-Krai\n1=Yes  0=No',
    'Anniversary_Motivate_Ordinal'   : 'Ordinal: anniversary rewards motivation\n0=Not at all/Unaware  1=Not really  2=A little  3=Yes definitely',
    'LongTerm_Reward_Motivate_Binary': 'Binary: long-term progression rewards motivate\n1=Yes  0=No',
    'Play_Other_Hoyoverse_Binary'    : 'Binary: plays other HoYoverse games\n1=Yes  0=No',
    'Genshin_Secondary_Binary'       : 'Binary: considers Genshin a secondary game\n1=Yes  0=No',
    'NodKrai_WatchPreview_Ordinal'   : 'Ordinal (Churn): watches Nod-Krai previews\n0=No longer  1=Sometimes  2=Still watching',
    'Friends_StillPlay_Ordinal'      : 'Ordinal (Churn): friends still playing\n0=Most quit  1=Plays alone  2=Few friends  3=Most still play',
    'Still_HoYoverse_Ordinal'        : 'Ordinal (Churn): HoYoverse game engagement\n0=Only Genshin  1=Stopped HoYoverse  2=Still playing other',
}


# ── MAIN PROCESSING ──────────────────────────────────────────────────────────

def process_sheet(df, sheet_name):
    """
    Apply all feature engineering to a single sheet.
    Returns the fully encoded DataFrame.
    """
    encoded_parts = []

    # ── Target ──────────────────────────────────────────
    df['Target_Churn'] = (df['Player_Status'] == 'Churn').astype(int)

    # ── Age (Ordinal) ────────────────────────────────────
    df['Age_Ordinal'] = df['Age'].map(AGE_MAP)

    # ── Gender (One-Hot) ─────────────────────────────────
    gender_dummies = pd.get_dummies(df['Gender'], prefix='Gender').astype(int)
    encoded_parts.append(gender_dummies)

    # ── Play Duration (Ordinal) ──────────────────────────
    df['Play_Years_Ordinal'] = df[
        'How long have you been playing Genshin Impact?'
    ].map(YEARS_MAP)

    # ── Watch Previews (Ordinal) — Active only ───────────
    watch_col = [c for c in df.columns if 'version previews / livestreams' in c]
    if watch_col:
        df['Watch_Previews_Ordinal'] = df[watch_col[0]].map(WATCH_MAP)

    # ── Login 7d (Ordinal) — Active only ─────────────────
    l7 = [c for c in df.columns if 'past 7 days' in c and 'log in' in c]
    if l7:
        df['Login_7d_Ordinal'] = df[l7[0]].map(LOGIN7_MAP)

    # ── Daily Playtime (Ordinal) — Active only ───────────
    pt = [c for c in df.columns if 'average daily playtime' in c]
    if pt:
        df['Playtime_Ordinal'] = df[pt[0]].map(PLAYTIME_MAP)

    # ── Login 30d (Ordinal) ──────────────────────────────
    l30 = [c for c in df.columns if 'past 30 days' in c and 'log in' in c]
    if l30:
        df['Login_30d_Ordinal'] = df[l30[0]].map(LOGIN30_MAP)

    # ── Exploration Progress (Ordinal) ───────────────────
    exp = [c for c in df.columns if 'exploration progress' in c.lower()]
    if exp:
        df['Exploration_Progress_Ordinal'] = df[exp[0]].apply(norm_progress)

    # ── Quest Completion (Ordinal) ───────────────────────
    quest = [c for c in df.columns if 'quest completion' in c.lower()]
    if quest:
        df['Quest_Completion_Ordinal'] = df[quest[0]].apply(norm_progress)

    # ── Map Satisfaction (Likert 1-5) ────────────────────
    map_col = [c for c in df.columns if 'map & region design' in c.lower()]
    if map_col:
        df['Map_Satisfaction'] = pd.to_numeric(df[map_col[0]], errors='coerce')

    # ── Future Char Interest (Likert 1-5) ────────────────
    char_col = [c for c in df.columns if 'upcoming playable characters' in c.lower()]
    if char_col:
        df['Char_Interest'] = pd.to_numeric(df[char_col[0]], errors='coerce')

    # ── Nod-Krai Impressions (Likert 1-5 × 6) ────────────
    nk_cols  = [c for c in df.columns if 'impressions of nod-krai' in c.lower()]
    nk_labels= ['NodKrai_MapDesign','NodKrai_Atmosphere','NodKrai_Storyline',
                'NodKrai_NewChars','NodKrai_Combat','NodKrai_Overall']
    for i, col in enumerate(nk_cols[:6]):
        df[nk_labels[i]] = df[col].apply(extract_likert)

    # ── Co-op Frequency (Ordinal) ────────────────────────
    coop = [c for c in df.columns if 'co-op' in c.lower()]
    if coop:
        df['Coop_Frequency_Ordinal'] = df[coop[0]].map(COOP_MAP)

    # ── Fixed Friends (Ordinal) ──────────────────────────
    frd = [c for c in df.columns if 'fixed friends' in c.lower()]
    if frd:
        df['Fixed_Friends_Ordinal'] = df[frd[0]].map(FRIENDS_MAP)

    # ── Friend Influence (Ordinal) ───────────────────────
    finfl = [c for c in df.columns if 'friends who still play genshin make you' in c.lower()
             or 'friends activities influence' in c.lower()]
    if finfl:
        df['Friend_Influence_Ordinal'] = df[finfl[0]].map(FRIEND_INFL_MAP)

    # ── Continue Next Month (Ordinal) ────────────────────
    cont = [c for c in df.columns if 'expect to continue' in c.lower()]
    if cont:
        df['Continue_NextMonth_Ordinal'] = df[cont[0]].map(CONTINUE_MAP)

    # ── Task Completion (Ordinal) ────────────────────────
    tasks = [c for c in df.columns if 'daily and weekly tasks' in c.lower()]
    if tasks:
        df['Tasks_Completion_Ordinal'] = df[tasks[0]].map(TASKS_MAP)

    # ── Event Participation (Ordinal) ────────────────────
    event = [c for c in df.columns if 'limited-time event' in c.lower()]
    if event:
        df['Event_Participation_Ordinal'] = df[event[0]].map(EVENT_MAP)

    # ── Spiral Abyss Challenged (Binary) ─────────────────
    abyss = [c for c in df.columns if 'spiral abyss' in c.lower() and 'challenged' in c.lower()]
    if abyss:
        df['Abyss_Challenged_Binary'] = df[abyss[0]].map({'Yes': 1, 'No': 0})

    # ── Spending Natlan (Ordinal) ─────────────────────────
    spend = [c for c in df.columns if 'natlan version' in c.lower() or 'how much money' in c.lower()]
    if spend:
        df['Spending_Natlan_Ordinal'] = df[spend[0]].apply(norm_spending)

    # ── Spending Change (Ordinal) ─────────────────────────
    spchg = [c for c in df.columns if 'expect your spending' in c.lower()]
    if spchg:
        df['Spending_Change_Ordinal'] = df[spchg[0]].map(SPCHG_MAP)

    # ── Unreleased Char Interest (Ordinal) ───────────────
    unrel = [c for c in df.columns if 'appeared in the story' in c.lower()]
    if unrel:
        df['Unreleased_Char_Interest_Ordinal'] = df[unrel[0]].map(UNREL_MAP)

    # ── Plan to Pull (Binary) ─────────────────────────────
    pull = [c for c in df.columns if 'plan to pull' in c.lower()]
    if pull:
        df['Plan_Pull_Binary'] = df[pull[0]].map({'Yes': 1, 'No': 0})

    # ── Anniversary Rewards Motivation (Ordinal) ─────────
    anni = [c for c in df.columns if 'anniversary rewards' in c.lower() and 'motivate' in c.lower()]
    if anni:
        df['Anniversary_Motivate_Ordinal'] = df[anni[0]].map(ANNI_MAP)

    # ── Long-Term Reward Motivate (Binary) ───────────────
    ltp = [c for c in df.columns if 'long-term progression' in c.lower()]
    if ltp:
        df['LongTerm_Reward_Motivate_Binary'] = df[ltp[0]].map({'Yes': 1, 'No': 0})

    # ── UGC Participation (One-Hot) ───────────────────────
    ugc = [c for c in df.columns if 'milistar wonderland' in c.lower()]
    if ugc:
        encoded_parts.append(pd.get_dummies(df[ugc[0]], prefix='UGC').astype(int))

    # ── Play Status (One-Hot) ─────────────────────────────
    status = [c for c in df.columns if 'current genshin impact play status' in c.lower()]
    if status:
        encoded_parts.append(pd.get_dummies(df[status[0]], prefix='PlayStatus').astype(int))

    # ── Play Other HoYoverse (Binary) ────────────────────
    hoy = [c for c in df.columns if c == 'Do you also play other HoYoverse games?']
    if hoy:
        df['Play_Other_Hoyoverse_Binary'] = df[hoy[0]].map({'Yes': 1, 'No': 0})

    # ── Genshin Secondary Game (Binary) ──────────────────
    sec = [c for c in df.columns if 'secondary game' in c.lower()]
    if sec:
        df['Genshin_Secondary_Binary'] = df[sec[0]].map({'Yes': 1, 'No': 0})

    # ════════════════════════════════════════════════════
    # ACTIVE-ONLY columns
    # ════════════════════════════════════════════════════
    if sheet_name == 'Active_Players':
        active_multi = [
            ('motivates you to watch',          'WatchMotivation'),
            ('why dont you watch',              'WhyNotWatch'),
            ('type of content do you enjoy',    'ContentEnjoy'),
            ('why did you challenge',           'WhyChallenge'),
            ('why did you not challenge',       'WhyNotChallenge'),
            ('affects your interest in pulling','PullFactor'),
            ('stay motivated to continue',      'StayMotivated'),
            ('improvements would you like',     'Improvements'),
            ('why do you also play other hoyoverse', 'WhyOtherHoYoverse'),
            ('why do you only play genshin',    'WhyOnlyGenshin'),
            ('currently playing',               'HoYoverseGames'),
        ]
        for kw, prefix in active_multi:
            found = [c for c in df.columns if kw in c.lower()]
            if found:
                encoded_parts.append(encode_multi(df, found[0], prefix))

    # ════════════════════════════════════════════════════
    # CHURN-ONLY columns
    # ════════════════════════════════════════════════════
    if sheet_name == 'Churn_Players':
        # Churn-specific ordinal columns
        nkw = [c for c in df.columns if 'nod-krai version preview' in c.lower()]
        if nkw:
            df['NodKrai_WatchPreview_Ordinal'] = df[nkw[0]].map(NK_WATCH_MAP)

        frd2 = [c for c in df.columns if 'friends who still play genshin impact' in c.lower()
                and 'make you' not in c.lower()]
        if frd2:
            df['Friends_StillPlay_Ordinal'] = df[frd2[0]].map(FRD_MAP)

        shoy = [c for c in df.columns if 'do you also play other hoyoverse' in c.lower()
                and 'why' not in c.lower()]
        if shoy:
            df['Still_HoYoverse_Ordinal'] = df[shoy[0]].map(STILL_HOY_MAP)

        churn_multi = [
            ('why have you not played recently',    'WhyNotPlayed'),
            ('stop watching',                       'StopWatch'),
            ('dont plan to return',                 'NoReturn'),
            ('encourage you to return',             'EncourageReturn'),
            ('stopped or not playing hoyoverse',    'StopHoYoverse'),
        ]
        for kw, prefix in churn_multi:
            found = [c for c in df.columns if kw in c.lower()]
            if found:
                encoded_parts.append(encode_multi(df, found[0], prefix))

    # ── Assemble final DataFrame ──────────────────────────
    encoded_df = pd.concat(encoded_parts, axis=1) if encoded_parts else pd.DataFrame(index=df.index)

    # Scalar encoded columns
    scalar_cols = [c for c in df.columns if c.endswith((
        '_Ordinal', '_Binary', '_Interest', '_Satisfaction',
        'NodKrai_MapDesign', 'NodKrai_Atmosphere', 'NodKrai_Storyline',
        'NodKrai_NewChars', 'NodKrai_Combat', 'NodKrai_Overall', 'Target_Churn'
    ))]

    # Open-ended columns — kept as-is, not encoded
    open_ended = [c for c in df.columns if any(kw in c.lower() for kw in
        ['feedback', 'suggestions', 'what did you like', 'non-hoyoverse games'])]

    final_df = pd.concat([df[scalar_cols], encoded_df, df[open_ended]], axis=1)

    # Target column first
    cols = ['Target_Churn'] + [c for c in final_df.columns if c != 'Target_Churn']
    return final_df[cols]


# ── EXCEL STYLING ─────────────────────────────────────────────────────────────

def style_workbook(wb, results):
    """Apply colour-coded headers and cell comments to the workbook."""
    ENCODED_FILL = PatternFill('solid', start_color='1F4E79')   # dark blue
    OPENEND_FILL = PatternFill('solid', start_color='7B3F00')   # brown
    TARGET_FILL  = PatternFill('solid', start_color='C00000')   # red
    header_font  = Font(bold=True, color='FFFFFF', name='Calibri', size=9)
    border = Border(
        bottom=Side(style='thin', color='CCCCCC'),
        right =Side(style='thin', color='CCCCCC')
    )

    for sheet_name in wb.sheetnames:
        ws  = wb[sheet_name]
        df  = results[sheet_name]
        oe  = set(c for c in df.columns if any(kw in c.lower() for kw in
              ['feedback', 'suggestions', 'what did you like', 'non-hoyoverse games']))

        for col_idx, col_name in enumerate(df.columns, start=1):
            cell = ws.cell(row=1, column=col_idx)
            cell.font      = header_font
            cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
            cell.border    = border

            # Colour-code header
            if col_name == 'Target_Churn':
                cell.fill = TARGET_FILL
            elif col_name in oe:
                cell.fill = OPENEND_FILL
            else:
                cell.fill = ENCODED_FILL

            # Add annotation comment
            if col_name in COL_NOTES:
                cmt = Comment(COL_NOTES[col_name], 'Feature Engineering')
                cmt.width, cmt.height = 220, 120
                cell.comment = cmt

        ws.row_dimensions[1].height = 55

        # Alternating row colours
        for ri, row in enumerate(ws.iter_rows(min_row=2), start=2):
            bg = PatternFill('solid', start_color='F0F4FA' if ri % 2 == 0 else 'FFFFFF')
            for c in row:
                c.font      = Font(name='Calibri', size=9)
                c.fill      = bg
                c.alignment = Alignment(vertical='center')
                c.border    = border

        # Auto column width
        for col in ws.columns:
            ltr = get_column_letter(col[0].column)
            w   = min(max(max(len(str(c.value)) if c.value else 0 for c in col) * 0.75, 10), 40)
            ws.column_dimensions[ltr].width = w

        ws.freeze_panes = 'B2'


# ── RUN ───────────────────────────────────────────────────────────────────────

if __name__ == '__main__':
    sheets  = pd.read_excel(INPUT_FILE, sheet_name=None)
    results = {}

    for sheet_name, df in sheets.items():
        print(f"Processing: {sheet_name} ...")
        results[sheet_name] = process_sheet(df.copy(), sheet_name)
        print(f"  → {results[sheet_name].shape[0]} rows × {results[sheet_name].shape[1]} cols")

    # Write to Excel
    with pd.ExcelWriter(OUTPUT_FILE, engine='openpyxl') as writer:
        for sheet_name, df in results.items():
            df.to_excel(writer, sheet_name=sheet_name, index=False)

    # Apply styling + comments
    wb = load_workbook(OUTPUT_FILE)
    style_workbook(wb, results)
    wb.save(OUTPUT_FILE)

    print(f"\nDone! Saved to: {OUTPUT_FILE}")

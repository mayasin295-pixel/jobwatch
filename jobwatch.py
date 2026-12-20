#!/usr/bin/env python3
"""בוט משרות: סורק מקורות, מדרג מול הפרופיל, שולח התראות ל-ntfy.
שימוש:  python jobwatch.py            הרצה רגילה
        python jobwatch.py --test     שליחת התראת בדיקה
        python jobwatch.py --dry      הדפסה בלבד, בלי שליחה ובלי שמירת מצב
"""
import hashlib
import html as ihtml
import json
import os
import random
import re
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import quote, urljoin

import requests
from bs4 import BeautifulSoup

import config as C

STATE_FILE = Path(__file__).with_name("state.json")
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept-Language": "he,en;q=0.8",
}


def log(*a):
    print(*a, flush=True)


LI_BLOCKED = False  # נהפך ל-True כש-LinkedIn מחזיר 429, ואז מפסיקים לפנות אליו בהרצה הזו


def get(url):
    global LI_BLOCKED
    try:
        r = requests.get(url, headers=HEADERS, timeout=25)
        if r.status_code == 429 and "linkedin.com" in url:
            LI_BLOCKED = True
        r.raise_for_status()
        return r
    except Exception as e:
        log(f"  ! {url[:90]} -> {e}")
        return None


def canon(url):
    """מזהה יציב למשרה: מספר המשרה ב-LinkedIn/דרושים, גם אם הכתובת או הדומיין משתנים."""
    m = re.search(r"linkedin\.com/jobs/view/[^?#]*?(\d{8,})/?(?:[?#]|$)", url)
    if m:
        return "li" + m.group(1)
    m = re.search(r"drushim\.co\.il/job/(\d+)", url)
    if m:
        return "dr" + m.group(1)
    return hashlib.sha1(url.encode()).hexdigest()[:16]


def job(title, url, company="", location="", desc="", hints=(), source=""):
    return {"id": canon(url), "title": " ".join(title.split()), "url": url,
            "company": company, "location": location, "desc": desc,
            "hints": [h for h in hints if h], "source": source}


# ------------------------------ מקורות ------------------------------
def src_linkedin():
    out = []
    combos = [(q, ss) for q in C.LINKEDIN_QUERIES for ss in C.LINKEDIN_SEARCHES]
    combos += [(q, C.LINKEDIN_SEARCHES[0]) for q in C.LINKEDIN_ORG_QUERIES]
    combos += [(q, C.LINKEDIN_SEARCHES[0]) for q in getattr(C, "LINKEDIN_EXTRA_QUERIES", [])]
    per = getattr(C, "LINKEDIN_PER_RUN", 5)
    if len(combos) > per:  # כל הרצה מריצה חלק מהחיפושים, וכך מכסים הכול בכמה הרצות בלי להציף את LinkedIn
        slots = -(-len(combos) // per)
        slot = int(time.time() // 1800) % slots
        combos = combos[slot * per:(slot + 1) * per]
        log(f"  LinkedIn: חלק {slot + 1} מתוך {slots}")
    for q, (loc, extra, hint) in combos:
        if LI_BLOCKED:
            log("  LinkedIn חסם (429), ממשיכים בהרצה הבאה")
            break
        url = ("https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
               f"?keywords={quote(q)}&location={quote(loc)}&f_TPR=r86400{extra}&start=0")
        r = get(url)
        time.sleep(random.uniform(4, 7))
        if not r:
            continue
        for li in BeautifulSoup(r.text, "html.parser").select("li"):
            a = li.select_one("a.base-card__full-link")
            t = li.select_one(".base-search-card__title")
            if not (a and t):
                continue
            c = li.select_one(".base-search-card__subtitle")
            l = li.select_one(".job-search-card__location")
            out.append(job(t.get_text(), a["href"].split("?")[0], c.get_text(strip=True) if c else "",
                           l.get_text(strip=True) if l else "", hints=[hint, "query: " + q], source="linkedin"))
    return out


def src_greenhouse():
    out = []
    for tok in C.GREENHOUSE:
        r = get(f"https://boards-api.greenhouse.io/v1/boards/{tok}/jobs?content=true")
        if not r:
            continue
        for j in r.json().get("jobs", []):
            d = BeautifulSoup(ihtml.unescape(j.get("content", "")), "html.parser").get_text(" ")[:1500]
            out.append(job(j["title"], j["absolute_url"], tok, (j.get("location") or {}).get("name", ""), d,
                           source="greenhouse"))
    return out


def src_lever():
    out = []
    for slug in C.LEVER:
        r = get(f"https://api.lever.co/v0/postings/{slug}?mode=json")
        if not r:
            continue
        for j in r.json():
            cat = j.get("categories") or {}
            out.append(job(j["text"], j["hostedUrl"], slug, cat.get("location", ""),
                           (j.get("descriptionPlain") or "")[:1500], hints=[cat.get("commitment", "")],
                           source="lever"))
    return out


def src_pages():
    out = []
    for name, url in C.WATCH_PAGES.items():
        r = get(url)
        if not r:
            continue
        for a in BeautifulSoup(r.text, "html.parser").select("a[href]"):
            txt = a.get_text(" ", strip=True)
            if 8 <= len(txt) <= 120:
                out.append(job(txt, urljoin(url, a["href"]), name, source="page"))
    return out


def src_drushim():
    """עמודי חברה ב-drushim.co.il: כותרת (h2/h3), ואחריה חברה, מיקום, היקף, תאריך ותיאור, עד הקישור /job/"""
    out = []
    for name, url in C.DRUSHIM_COMPANIES.items():
        r = get(url)
        if not r:
            continue
        seen = set()
        for a in BeautifulSoup(r.text, "html.parser").select('a[href*="/job/"]'):
            href = urljoin(url, a["href"])
            h = a.find_previous(["h2", "h3"])
            if href in seen or not h:
                continue
            seen.add(href)
            texts = []
            for s in h.find_all_next(string=True):
                if s.find_parent("a") is a or len(texts) > 15:
                    break
                if s.find_parent(["h2", "h3"]) is h:
                    continue
                s = " ".join(s.split())
                if s:
                    texts.append(s)
            rest = texts[2:]
            out.append(job(h.get_text(" ", strip=True), href, texts[0] if texts else name,
                           texts[1] if len(texts) > 1 else "", " ".join(rest)[:1800],
                           hints=[t for t in rest[:4] if "משרה" in t or "משמרות" in t], source="drushim"))
    return out


def src_rss():
    out = []
    for name, url in C.RSS_FEEDS.items():
        r = get(url)
        if not r:
            continue
        try:
            root = ET.fromstring(r.content.lstrip(b"\xef\xbb\xbf \r\n\t"))
        except Exception as e:
            log(f"  ! RSS {name}: {e}")
            continue
        for it in root.iter("item"):
            g = lambda t: (it.findtext(t) or "").strip()
            cats = [x.text.strip() for x in it.findall("category") if x.text]
            if any(x in C.RSS_SKIP_CATEGORIES for x in cats):
                continue
            city = g("company_city")
            city = "" if len(city) < 3 or city.upper() == "N/A" else city
            out.append(job(g("title"), g("link"), g("company_name"), city,
                           BeautifulSoup(g("description"), "html.parser").get_text(" ")[:1500], hints=cats, source="rss"))
    return out


def fetch_desc(j):
    """מביא תיאור מלא למשרות LinkedIn (עמוד אורחים). מחזיר True אם בוצעה בקשה."""
    if j["source"] != "linkedin" or j["desc"] or LI_BLOCKED:
        return False
    m = re.search(r"(\d{8,})/?$", j["url"].split("?")[0])
    if not m:
        return False
    r = get(f"https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{m.group(1)}")
    time.sleep(random.uniform(3, 5))
    if r:
        s = BeautifulSoup(r.text, "html.parser")
        d = s.select_one(".show-more-less-html__markup")
        crit = " | ".join(x.get_text(" ", strip=True) for x in s.select(".description__job-criteria-text"))
        j["desc"] = (((d.get_text(" ", strip=True) if d else "") + " " + crit).strip())[:2500]
        j["hints"] += [x.get_text(" ", strip=True) for x in s.select(".description__job-criteria-text")]
        if looks_closed(r.text):
            j["closed"] = True
    return True


JB_HREF = re.compile(r"/jobs/([^/?#]+?)-(in|dr|aj|vip|id|emp)$")


def src_jobify():
    """דפי רשימה ב-jobify360.co.il. משרות -in הן משרות LinkedIn: מחזירים כתובת LinkedIn אמיתית, כדי לאחד עם החיפוש שלנו."""
    out = []
    for name, url in C.JOBIFY_PAGES.items():
        for page in range(1, getattr(C, "JOBIFY_PAGES_PER_LIST", 2) + 1):
            u = url if page == 1 else f"{url}{'&' if '?' in url else '?'}page={page}"
            r = get(u)
            time.sleep(random.uniform(1.5, 3))
            if not r:
                break
            for a in BeautifulSoup(r.text, "html.parser").select('a[href*="/jobs/"]'):
                m = JB_HREF.search(a.get("href", ""))
                t = " ".join(a.get_text(" ", strip=True).split())
                if not m or "map_icon" not in t:
                    continue
                title, rest = [x.strip() for x in t.split("map_icon", 1)]
                m2 = re.match(r"^(?P<loc>.+?)\s+(?P<co>.+?)\s+(?P=co)$", rest)
                loc, co = (m2.group("loc"), m2.group("co")) if m2 else (rest, "")
                link = f"https://www.linkedin.com/jobs/view/{m.group(1)}" if m.group(2) == "in" else urljoin(url, a["href"])
                out.append(job(title, link, co, loc, source="jobify"))
    return out


SOURCES = [("linkedin", src_linkedin), ("drushim", src_drushim), ("jobify", src_jobify), ("rss", src_rss), ("greenhouse", src_greenhouse),
           ("lever", src_lever), ("pages", src_pages)]


# ------------------------------ סינון ודירוג ------------------------------
HEB = re.compile(r"[\u0590-\u05FF]")
IL = ["israel", "ישראל", "tel aviv", "jerusalem", "haifa", "herzliya", "petah", "petach", "ramat gan", "rehovot",
      "netanya", "kfar saba", "ra'anana", "raanana", "beer sheva", "be'er sheva", "rishon", "holon", "bnei brak",
      "modi'in", "airport city", "hod hasharon", "yokneam", "rosh ha", "ashdod", "ashkelon", "givatayim",
      "kiryat", "nazareth", "caesarea", "or yehuda", "yavne", "ness ziona", "tel hashomer"]


def israel_ok(loc, desc=""):
    """True אם המשרה בישראל (או שהמיקום לא ידוע)."""
    if not getattr(C, "ISRAEL_ONLY", False):
        return True
    loc = (loc or "").strip()
    if not loc:
        return True
    t = (loc + " " + (desc or "")[:300]).lower()
    return bool(HEB.search(loc)) or any(w in t for w in IL)



BLOCK_T = re.compile(r"(?<!\w)[הולבכמש]?(?:" + "|".join(re.escape(w) for w in sorted(C.BLOCK_TITLE, key=len, reverse=True)) + r")(?!\w)", re.I)


def blocked(title, desc=""):
    """מקצועות שדורשים רישיון או הכשרה קלינית/טכנית"""
    return bool(BLOCK_T.search(title or "")) or any(t in (desc or "").lower() for t in C.BLOCK_TEXT)


def relevant(j):
    t = j["title"].lower()
    return any(w in t for w in C.ROLE_TERMS) and not any(w in t for w in C.EXCLUDE_TERMS) and not blocked(j["title"])


def has(j, terms):
    b = " ".join([j["title"], j["company"], j["location"], j["desc"], " ".join(j["hints"])]).lower()
    return any(t.lower() in b for t in terms)


def is_part(j):
    """חלקית/פרילנס רק לפי היקף משרה מפורש (שדה סוג משרה או טקסט), לא לפי סינון חיפוש או המילה contract."""
    emp = " ".join(j["hints"]).lower()
    if any(w in emp for w in ("full-time", "full time", "משרה מלאה")):
        return False
    if any(w in emp for w in ("part-time", "part time", "contract", "freelance", "temporary", "חלקית")):
        return True
    return has(j, C.PART_TERMS)


def kw_score(j):
    part, health = is_part(j), has(j, C.HEALTH_TERMS)
    local, remote = has(j, C.LOCAL_TERMS), has(j, C.REMOTE_TERMS)
    focus = has(j, getattr(C, "FOCUS_TERMS", []))
    s = 3 + 2 * health + 2 * part + local + remote + focus
    fit = ["הכותרת תואמת תחום (אנליזה, פרויקטים, CRM או דאטה)"]
    gap = []
    if focus: fit.append("תפקיד ייעוץ או פיתוח ארגוני")
    if health: fit.append("בתחום הבריאות או החדשנות הרפואית")
    else: gap.append("לא ברור שהתפקיד בתחום הבריאות")
    if part: fit.append("מצוין שהמשרה חלקית או פרילנס")
    else: gap.append("לא מצוין שהמשרה חלקית")
    if local: fit.append("המיקום באזור המרכז")
    if remote: fit.append("אפשרות להיברידי או עבודה מהבית")
    if not (local or remote): gap.append("המיקום או ההיברידיות לא ברורים")
    if len(j["desc"]) < 50: gap.append("אין תיאור מלא, הדירוג לפי הכותרת")
    return {"score": min(s, 10), "reason": "", "fit": ", ".join(fit), "gap": ", ".join(gap), "part": part, "ai": False}


def ai_score(j):
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not key:
        return None
    prompt = (f"{C.PROFILE}\n\nמשרה:\nכותרת: {j['title']}\nחברה: {j['company']}\nמיקום: {j['location']}\n"
              f"רמזים: {', '.join(j['hints'])}\nתיאור: {j['desc'][:1500]}\n\n"
              "דרגי 1-10 עד כמה כדאי לה לגשת למשרה הזו. שקלי: התאמה לניסיון, חברה טובה ומוניטין של אנשים ותרבות, "
              "עניין וייחודיות של התפקיד, תפקיד שטח (עבודה מול משתמשים/לקוחות בשטח, הטמעה, ליווי), "
              "וגם בונוס גדול לחדשנות ברפואה (סטארט־אפ או הייטק בריאות, דאטה אנליסט או ניהול פרויקטים), ובונוס על חלקית/פרילנס, בריאות/רפואה, היברידי/מרחוק וקרבה לאלעד. "
              "תפקיד שגרתי ומשעמם = נמוך גם אם מתאים. התאמה סבירה = 5. ציני רק מה שאפשר להסיק מהפרטים שניתנו, ואם חסר תיאור כתבי זאת. אם התפקיד דורש רישיון או הכשרה קלינית (אחות, רופא, רוקח, פיזיותרפיה, טכנאי וכד') או שאינו תפקיד אנליטי, ניהולי, CRM או דאטה, תני ציון 1 וכתבי זאת ב-gap. "
              "החזירי JSON בלבד, בלי טקסט נוסף: "
              '{"score": מספר, "fit": "מה מתאים לה, עד 25 מילים בעברית", "gap": "מה פחות מתאים או לא ברור, עד 25 מילים בעברית", "part": true/false (חלקית או פרילנס)}')
    try:
        r = requests.post("https://api.anthropic.com/v1/messages", timeout=60,
                          headers={"x-api-key": key, "anthropic-version": "2023-06-01",
                                   "content-type": "application/json"},
                          json={"model": C.MODEL, "max_tokens": 400,
                                "messages": [{"role": "user", "content": prompt}]})
        r.raise_for_status()
        d = json.loads(re.search(r"\{.*\}", r.json()["content"][0]["text"], re.S).group(0))
        return {"score": int(d["score"]), "reason": "", "fit": str(d.get("fit", "")), "gap": str(d.get("gap", "")), "part": is_part(j) if j["hints"] else (bool(d.get("part")) or is_part(j)),
                "ai": True}
    except Exception as e:
        log(f"  ! דירוג AI נכשל ({e}), משתמש בדירוג מילות מפתח")
        return None


def fetch_emp(url):
    """סוג משרה (Full-time/Part-time...) מעמוד אורחים של LinkedIn. מחזיר (רשימה, האם סגורה) או None."""
    m = re.search(r"linkedin\.com/jobs/view/[^?#]*?(\d{8,})/?(?:[?#]|$)", url)
    if not m or LI_BLOCKED:
        return None
    r = get(f"https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{m.group(1)}")
    time.sleep(random.uniform(3, 5))
    if not r:
        return None
    s = BeautifulSoup(r.text, "html.parser")
    return [x.get_text(" ", strip=True) for x in s.select(".description__job-criteria-text")], looks_closed(r.text)


def unflag(v):
    """משרה שסומנה בטעות כחלקית: מסירה את הסימון ומתקנת הסבר וציון (בדירוג מילות מפתח)."""
    v["part"] = False
    if not v.get("ai"):
        f = v.get("f", "")
        for s in (", מצוין שהמשרה חלקית או פרילנס", "מצוין שהמשרה חלקית או פרילנס, ", "מצוין שהמשרה חלקית או פרילנס"):
            f = f.replace(s, "")
        v["f"] = f
        if "לא מצוין שהמשרה חלקית" not in v.get("g", ""):
            v["g"] = (v.get("g", "") + (", " if v.get("g") else "") + "לא מצוין שהמשרה חלקית")
            v["score"] = max(1, v["score"] - 2)


def fix_part_flags(state, found, cap):
    """מתקן סימוני 'חלקית' ישנים לפי נתונים מפורשים בלבד."""
    by_canon = {canon(v.get("u", "")): v for v in state["jobs"].values()}  # גם משרות ששמורות עם מזהה ישן
    for j in found:  # דרושים/RSS: הנתון המובנה מגיע בכל הרצה
        v = by_canon.get(j["id"])
        if v and v.get("part") and not v.get("pv") and j["source"] in ("drushim", "rss"):
            if is_part(j):
                v["pv"] = True
            else:
                unflag(v)
                v["pv"] = True
    for v in state["jobs"].values():
        if v.get("part") and not v.get("pv"):
            if any(w in ((v.get("t") or "") + " " + (v.get("c") or "")).lower() for w in C.PART_TERMS):
                v["pv"] = True
            elif "linkedin.com" in v.get("u", ""):
                v["part"], v["recheck"] = False, True   # יוחזר אם יאומת
            else:
                unflag(v)
    for v in [x for x in state["jobs"].values() if x.get("recheck")][:cap]:
        res = fetch_emp(v["u"])
        if res is None:
            continue
        emp, closed = res
        v["recheck"], v["pv"] = False, True
        if closed:
            v["closed"] = v["sent"] = True
        if is_part(job(v["t"], v["u"], hints=emp)):
            v["part"] = True
        else:
            unflag(v)


# ------------------------------ בדיקת משרה פתוחה ------------------------------
CLOSED = re.compile(r"not currently accepting|not accepting applications|no longer accepting|applications? (are |is )?closed|no longer available|position (has been )?filled|(job|position|posting) (is )?(no longer|closed|expired|not available)|"
                    r"this job (is )?closed|המשרה (נסגרה|אינה זמינה|לא זמינה|פגה|אינה פעילה)|לא מקבלים מועמדים|המשרה הוסרה", re.I)


def looks_closed(html_text):
    """בודק סגירה רק בטקסט הגלוי בראש העמוד, בלי סקריפטים ותבניות מוסתרות (שגורמים לזיהוי שגוי של משרות פתוחות)."""
    soup = BeautifulSoup(html_text, "html.parser")
    for t in soup(["script", "style", "template", "noscript"]):
        t.decompose()
    return bool(CLOSED.search(soup.get_text(" ", strip=True)[:3000]))


def is_open(url):
    """False רק כשברור שהמשרה סגורה. אם אי אפשר לדעת, נחשבת פתוחה."""
    try:
        r = requests.get(url, headers=HEADERS, timeout=20, allow_redirects=True)
    except Exception:
        return True
    if r.status_code in (404, 410):
        return False
    return r.status_code >= 400 or not looks_closed(r.text)


# ------------------------------ התראות ------------------------------
def notify(j, res):
    topic = os.environ.get("NTFY_TOPIC", "").strip()
    star = "🌟 " if res["part"] else ""
    body = " · ".join(x for x in [j["company"], j["location"]] if x)
    if res.get("reason"):
        body += "\n" + res["reason"]
    if res.get("fit"):
        body += "\n✓ " + res["fit"]
    if res.get("gap"):
        body += "\n✗ " + res["gap"]
    payload = {"topic": topic, "title": f"{star}{res['score']}/10 · {j['title']}"[:200], "message": body or j["title"],
               "click": j["url"], "priority": 4 if res["part"] else 3,
               "tags": ["briefcase"] + (["star"] if res["part"] else [])}
    if getattr(C, "APP_URL", ""):
        payload["actions"] = [{"action": "view", "label": "פתחי באפליקציה", "url": C.APP_URL}]
    r = requests.post(os.environ.get("NTFY_SERVER", "https://ntfy.sh"), json=payload, timeout=20)
    r.raise_for_status()


def load_state():
    try:
        return json.loads(STATE_FILE.read_text("utf-8"))
    except Exception:
        return {"jobs": {}}


def main():
    args = sys.argv[1:]
    if "--test" in args:
        notify(job("בדיקה: ההתראות עובדות!", "https://ntfy.sh"), {"score": 10, "reason": "אם את רואה את זה, הכול מוכן", "part": True})
        log("נשלחה התראת בדיקה")
        return
    dry = "--dry" in args
    if not dry and not os.environ.get("NTFY_TOPIC", "").strip():
        sys.exit("חסר NTFY_TOPIC (הגדרת Secret)")

    state, now = load_state(), time.time()
    stats = {"time": now, "src": {}}
    state["jobs"] = {k: v for k, v in state["jobs"].items() if now - v.get("ts", now) < 120 * 86400}

    # משרות שמורות מחוץ לישראל מוסתרות
    for v in state["jobs"].values():
        if not israel_ok(v.get("l", "")) or blocked(v.get("t", "")):
            v["closed"] = v["sent"] = True

    # איסוף
    found, keys = [], set()
    for name, fn in SOURCES:
        try:
            got = fn()
        except Exception as e:
            log(f"[{name}] קרס: {e}")
            continue
        log(f"[{name}] {len(got)} משרות")
        stats["src"][name] = len(got)
        for j in got:
            k = (j["title"].lower(), j["company"].lower())
            if k not in keys:
                keys.add(k)
                found.append(j)

    found = [j for j in found if israel_ok(j["location"], j["desc"])]
    stats["after_il"] = len(found)
    fix_part_flags(state, found, C.MAX_DETAIL_PER_RUN)

    # דירוג חדשות
    known_ids = set(state["jobs"]) | {canon(v["u"]) for v in state["jobs"].values()}
    known_tcl = {((v.get("t") or "").lower(), (v.get("c") or "").lower(), (v.get("l") or "").lower())
                 for v in state["jobs"].values()}
    new = [j for j in found if j["id"] not in known_ids and relevant(j)
           and (j["title"].lower(), j["company"].lower(), j["location"].lower()) not in known_tcl]
    log(f"חדשות ורלוונטיות לפי כותרת: {len(new)}")
    stats["new"], dropped = len(new), 0
    ai_calls, details = 0, 0
    for j in new:
        if details < C.MAX_DETAIL_PER_RUN and fetch_desc(j):
            details += 1
        if blocked(j["title"], j["desc"]) or j.get("closed"):
            state["jobs"][j["id"]] = {"t": j["title"], "c": j["company"], "u": j["url"], "l": j["location"],
                                      "score": 1, "r": "", "part": False, "ai": False, "sent": True,
                                      "closed": True, "ts": now}
            dropped += 1
            continue
        res = None
        if ai_calls < C.MAX_AI_PER_RUN:
            res = ai_score(j)
            ai_calls += 1 if os.environ.get("ANTHROPIC_API_KEY", "").strip() else 0
        elif os.environ.get("ANTHROPIC_API_KEY", "").strip():
            continue  # ימתין להרצה הבאה
        res = res or kw_score(j)
        state["jobs"][j["id"]] = {"t": j["title"], "c": j["company"], "u": j["url"], "l": j["location"],
                                  "score": res["score"], "r": res["reason"], "f": res.get("fit", ""), "g": res.get("gap", ""), "part": res["part"],
                                  "ai": res["ai"], "sent": False, "ts": now}

    # שליחה: קודם חלקית/פרילנס, אחר כך לפי ציון
    pending = [(i, v) for i, v in state["jobs"].items()
               if not v["sent"] and v["score"] >= (C.MIN_SCORE_AI if v["ai"] else C.MIN_SCORE_KW)]
    pending.sort(key=lambda x: (x[1]["part"], x[1]["score"]), reverse=True)
    sent = 0
    for i, v in pending[:C.MAX_PER_RUN]:
        j = job(v["t"], v["u"], v["c"], v["l"])
        res = {"score": v["score"], "reason": v["r"], "fit": v.get("f", ""), "gap": v.get("g", ""), "part": v["part"]}
        if dry:
            log(f"  [{v['score']}{'*' if v['part'] else ''}] {v['t']} | {v['c']} | {v['l']} | {v['u']}")
            continue
        if not is_open(v["u"]):
            v["sent"], v["closed"] = True, True
            log(f"  משרה סגורה, מדלג: {v['t']}")
            dropped += 1
            continue
        try:
            notify(j, res)
            v["sent"] = True
            sent += 1
        except Exception as e:
            log(f"  ! שליחה נכשלה: {e}")
    log(f"נשלחו {sent} התראות, ממתינות {max(len(pending) - sent, 0)}")
    stats.update(sent=sent, dropped=dropped)
    state["stats"] = stats
    log(f"סיכום: נמצאו {sum(stats['src'].values())} | בישראל {stats['after_il']} | חדשות ורלוונטיות {stats['new']} | "
        f"נפסלו כסגורות/חסומות {dropped} | נשלחו {sent}")
    if not dry:
        STATE_FILE.write_text(json.dumps(state, ensure_ascii=False), "utf-8")


if __name__ == "__main__":
    main()

"""הגדרות - כאן עורכים. את jobwatch.py עצמו אין צורך לשנות."""
import os

# הפרופיל שמועבר ל-Claude לצורך הדירוג (אין כאן טלפון או מייל)
PROFILE = os.environ.get("PROFILE_TEXT", "").strip() or """
אנליסטית מערכות ומנהלת פרויקטים. מחפשת דאטה אנליסט וניהול פרויקטים, בעיקר בחדשנות ברפואה; משרה חלקית או פרילנס בעדיפות; היברידי.
"""

APP_URL = "https://mayasin295-pixel.github.io/jobwatch/"   # כפתור "פתחי באפליקציה" בהתראה
MODEL = "claude-haiku-5-5"   # מודל זול ומהיר לדירוג
MIN_SCORE_AI = 5             # סף התראה כשיש מפתח AI (1-10). 5 = התאמה סבירה
MIN_SCORE_KW = 4             # סף כשאין AI
ISRAEL_ONLY = True           # רק משרות בישראל
LINKEDIN_PER_RUN = 5          # כמה חיפושי LinkedIn בכל הרצה (השאר ברוטציה)
MAX_DETAIL_PER_RUN = 8      # כמה תיאורי משרה מלאים להביא מ-LinkedIn בכל הרצה
MAX_PER_RUN = 20             # מקסימום התראות בכל הרצה (השאר ימתינו להרצה הבאה)
MAX_AI_PER_RUN = 40          # הגבלת עלות

# ---- מילים שחייבות להופיע בכותרת המשרה (אחרת מדלגים עליה) ----
ROLE_TERMS = [
    "analyst", "אנליסט", "analytics", "אפיון", "project", "פרויקט", "crm", "salesforce",
    "dynamics", "consultant", "ייעוץ", "יועץ", "יועצת", "נתונים", "data", "דאטה", "מחקר",
    "research", "הטמעה", "implementation", "pmo", "תהליכים", "ארגוני", "ארגונית", "organizational", "change management",
    "ניהול שינוי", "process", "מערכות מידע",
]
EXCLUDE_TERMS = [
    "סוכן ביטוח", "יועץ ביטוח", "יועצת ביטוח", "פנסיוני", "משכנתא", "משכנתאות", "sales consultant", "insurance agent",
    "יועץ מס", "יועץ השקעות", "real estate", "נדל", "תיווך", "קוסמטי", "beauty",
    "sales rep", "מכירות", "נציג", "מוקד", "sdr", "software engineer",
    "מפתח", "developer", "devops", "ביטחון", "hardware", "חומרה", "embedded", "firmware", "mechanical",
    "construction", "בינוי", "אדריכל", "הנדסת חשמל",
]
# מקצועות שדורשים רישיון או הכשרה קלינית/טכנית. נבדקים כמילה שלמה, בעברית ובאנגלית.
BLOCK_TITLE = ["משפטן", "משפטנית", "משפטי", "משפטית", "משפטיים", "עו\"ד", "עו״ד", "עורך דין", "עורכת דין", "עורכי דין",
               "lawyer", "attorney", "paralegal", "legal", "counsel", "אחות", "אחיות", "אח/ות", "אח\\ות", "אח מוסמך", "אחים", "nurse", "nursing", "רופא", "רופאה",
               "רופא/ה", "רופאים", "physician", "doctor", "רוקח", "רוקחת", "pharmacist", "פיזיותרפיסט",
               "פיזיותרפיסטית", "physiotherapist", "קלינאי", "קלינאית", "ריפוי בעיסוק", "עובד סוציאלי",
               "עובדת סוציאלית", "paramedic", "פרמדיק", "טכנאי", "טכנאית", "לבורנט", "מאבטח", "נהג", "שליח",
               "חשמלאי", "אינסטלטור", "מלווה אישי", "מטפל", "מטפלת", "סייע", "סייעת", "radiographer",
               "טכנולוג", "אחמ\"ש", "קופאי", "קופאית", "מלצר", "טבח"]
# ביטויים בתיאור המשרה שמעידים על דרישת רישיון
BLOCK_TEXT = ["רישיון עבודה כאחות", "רישיון לעבודה כאחות", "תעודת אחות", "nursing license", "registered nurse",
              "רישיון רופא", "תעודת רוקח", "רישום פנקס האחיות"]

# תחום מועדף: ייעוץ ופיתוח ארגוני (נותן בונוס בדירוג לפי מילות מפתח)
FOCUS_TERMS = ["ייעוץ ארגוני", "יועץ ארגוני", "יועצת ארגונית", "יועץ/ת ארגוני", "פיתוח ארגוני", "ניהול שינוי",
               "תרבות ארגונית", "organizational consult", "organizational development", "change management", "od consultant"]

# ---- סימנים לדירוג (חיפוש בכותרת, מיקום ותיאור) ----
PART_TERMS = ["part time", "part-time", "חלקית", "פרילנס", "freelance", "שעתי"]
HEALTH_TERMS = ["בית חולים", "בית-חולים", "קופת חולים", "כללית", "מכבי", "מאוחדת", "לאומית", "שיבא", "איכילוב",
                "הדסה", "רפואי", "רפואה", "בריאות", "קליני", "clinical", "health", "medical", "hospital",
                "pharma", "biotech", "digital health", "healthtech", "medtech", "startup", "סטארט"]
LOCAL_TERMS = ["אלעד", "elad", "ראש העין", "rosh ha", "פתח תקו", "petah", "petach", "תל אביב", "tel aviv",
               "רמת גן", "ramat gan", "בני ברק", "bnei brak", "גבעתיים", "קריית אונו", "שוהם", "מודיעין",
               "תל השומר", "tel hashomer", "גוש דן"]
REMOTE_TERMS = ["remote", "מהבית", "מרחוק", "work from home", "hybrid", "היברידי"]

# ---- מקורות ----
# LinkedIn (חיפוש אורחים לא רשמי; עלול להיחסם). כל חיפוש: (מיקום, פילטר נוסף, רמז)
LINKEDIN_QUERIES = ["medical data analyst", "digital health project manager", "health tech data analyst",
                    "אנליסט מערכות", "מנהל פרויקטים", "data analyst", "Salesforce CRM",
                    "ייעוץ ארגוני", "organizational consultant"]
# חיפושים נוספים (רק החיפוש הרגיל, בלי סינון חלקית)
LINKEDIN_EXTRA_QUERIES = ["יועץ ארגוני", "organizational development", "change management", "ניהול שינוי"]
LINKEDIN_SEARCHES = [
    ("Israel", "", ""),                                            # כל המשרות בישראל
    ("Israel", "&f_JT=P%2CC", "search filter"),   # חלקית / חוזה
]

# חיפוש לפי שם ארגון (רץ ללא פילטרים, ומסונן אחר כך לפי כותרת)
LINKEDIN_ORG_QUERIES = ["שיבא", "כללית", "אסף הרופא", "בילינסון", "מכבי שירותי בריאות",
                        "מאוחדת", "לאומית שירותי בריאות", "איכילוב", "אסותא"]

# עמודי חברה ב-drushim.co.il (נבדקו: נטענים עם משרות)
DRUSHIM_COMPANIES = {
    "שיבא": "https://www.drushim.co.il/דרושים-3466496-מרכז-רפואי/",
    "כללית": "https://www.drushim.co.il/%D7%93%D7%A8%D7%95%D7%A9%D7%99%D7%9D-3635748-%D7%9B%D7%9C%D7%9C%D7%99%D7%AA/",
    "אסף הרופא": "https://www.drushim.co.il/%D7%93%D7%A8%D7%95%D7%A9%D7%99%D7%9D-202961-%D7%9E%D7%A8%D7%9B%D7%96-%D7%A8%D7%A4%D7%95%D7%90%D7%99-%D7%90%D7%A1%D7%A3-%D7%94%D7%A8%D7%95%D7%A4%D7%90/",
    "אסותא אשדוד": "https://www.drushim.co.il/%D7%93%D7%A8%D7%95%D7%A9%D7%99%D7%9D-144213-%D7%90%D7%A1%D7%95%D7%AA%D7%90-%D7%91%D7%99%D7%AA-%D7%97%D7%95%D7%9C%D7%99%D7%9D/",
}

# דפי רשימה ב-Jobify (אתר מקבץ משרות). הכתובת נבדקה בפתיחה ידנית, לא מההרצות של GitHub.
JOBIFY_PAGES = {"אנליסט נתונים בתחום הבריאות": "https://jobify360.co.il/jobs/healthcare-data-analyst"}
JOBIFY_PAGES_PER_LIST = 2   # כמה עמודים לקרוא מכל רשימה

# לוחות משרות בפורמט RSS (נבדק: Secret Tel Aviv, לוח משרות הייטק בישראל)
RSS_FEEDS = {"Secret Tel Aviv": "https://jobs.secrettelaviv.com/wpjobboard/xml/rss/"}
RSS_SKIP_CATEGORIES = ["London", "New York"]

# לוחות משרות של חברות. את ה-slug לוקחים מכתובת עמוד הקריירה, למשל
# boards.greenhouse.io/<slug> או jobs.lever.co/<slug>
GREENHOUSE = []   # למשל ["examplecompany"]
LEVER = []        # למשל ["examplecompany"]

# עמודי קריירה סטטיים (בתי חולים, קופות וכו'): שם -> כתובת
# הבוט מחלץ קישורים מהעמוד ומסנן לפי ROLE_TERMS. לא עובד על עמודים שנטענים ב-JavaScript.
WATCH_PAGES = {
    # "כללית": "https://....",
}

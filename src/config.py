"""Configuration for Dragobrat Snow, Ice & Fog Tracker v3."""

from __future__ import annotations

LATITUDE = 48.248
LONGITUDE = 24.242
TIMEZONE = "Europe/Kyiv"

# Two reference altitude bands on Dragobrat:
# - Base / forest pistes (Oaza, lower hotels, Zhuravel)
# - Upper ridge / alpine zone above treeline (Stih, Zhandarmy, Chaika top)
ELEVATION_BASE_M = 1350
ELEVATION_TOP_M = 1700

PAST_DAYS = 14
FORECAST_DAYS = 10

# Minimum overall score (0..10) required to mark a day as "Топ день / Варто їхати"
BEST_DAY_MIN_SCORE = 6.0
GOOD_DAY_MIN_DEPTH_CM = 30.0

# Max camera snapshot age (hours) to be treated as LIVE (filters out summer/offline cameras!)
WEBCAM_MAX_AGE_HOURS = 12.0

DASHBOARD_URL_DEFAULT = "https://westgt.github.io/dragobrat-snow/"

# Full Dragobrat webcam catalog on snih.info (collector automatically filters out stale/offline ones!)
WEBCAMS = [
    {
        "id": "001",
        "slug": "dragobrat_gk",
        "name": "ГК «Драгобрат» (Стіг)",
        "zone": "top",
        "slope_id": "stih",
        "elevation_m": 1520,
        "url": "https://i.snih.info/camera/001/last.jpg",
        "page": "https://snih.info/uk/drahobrat/1",
    },
    {
        "id": "150",
        "slug": "doppelmayr",
        "name": "Міленіум / Допельмайр",
        "zone": "mid",
        "slope_id": "stih",
        "elevation_m": 1460,
        "url": "https://i.snih.info/camera/150/last.jpg",
        "page": "https://snih.info/uk/drahobrat/150",
    },
    {
        "id": "032",
        "slug": "chaika_base",
        "name": "Витяг «Карпатська чайка»",
        "zone": "mid",
        "slope_id": "chaika",
        "elevation_m": 1440,
        "url": "https://i.snih.info/camera/032/last.jpg",
        "page": "https://snih.info/uk/drahobrat/32",
    },
    {
        "id": "161",
        "slug": "dragobrat_center",
        "name": "ГК «Драгобрат» — центр",
        "zone": "mid",
        "slope_id": "vershyna",
        "elevation_m": 1420,
        "url": "https://i.snih.info/camera/161/last.jpg",
        "page": "https://snih.info/uk/drahobrat/161",
    },
    {
        "id": "014",
        "slug": "oaza",
        "name": "СТК «Оаза»",
        "zone": "base",
        "slope_id": "oaza",
        "elevation_m": 1360,
        "url": "https://i.snih.info/camera/014/last.jpg",
        "page": "https://snih.info/uk/drahobrat/14",
    },
    {
        "id": "171",
        "slug": "zhuravel",
        "name": "Схил витягу «Журавель»",
        "zone": "base",
        "slope_id": "zhuravel",
        "elevation_m": 1390,
        "url": "https://i.snih.info/camera/171/last.jpg",
        "page": "https://snih.info/uk/drahobrat/171",
    },
    {
        "id": "151",
        "slug": "hata_magnata",
        "name": "Хата Магната (панорама)",
        "zone": "mid",
        "slope_id": "vershyna",
        "elevation_m": 1410,
        "url": "https://i.snih.info/camera/151/last.jpg",
        "page": "https://snih.info/uk/drahobrat/151",
    },
    {
        "id": "172",
        "slug": "hotel_pik",
        "name": "Готель «Пік»",
        "zone": "base",
        "slope_id": "oaza",
        "elevation_m": 1380,
        "url": "https://i.snih.info/camera/172/last.jpg",
        "page": "https://snih.info/uk/drahobrat/172",
    },
    # High/seasonal cams — auto-included ONLY when their Last-Modified is fresh (<= 12h)!
    {
        "id": "044",
        "slug": "zhandarm",
        "name": "Бугель на Жандарм",
        "zone": "top",
        "slope_id": "zhandarm",
        "elevation_m": 1680,
        "url": "https://i.snih.info/camera/044/last.jpg",
        "page": "https://snih.info/uk/drahobrat/44",
    },
    {
        "id": "036",
        "slug": "chaika_top",
        "name": "Карпатська чайка — висадка",
        "zone": "top",
        "slope_id": "chaika",
        "elevation_m": 1620,
        "url": "https://i.snih.info/camera/036/last.jpg",
        "page": "https://snih.info/uk/drahobrat/36",
    },
    {
        "id": "008",
        "slug": "vershyna",
        "name": "Витяг «Вершина Карпат»",
        "zone": "mid",
        "slope_id": "vershyna",
        "elevation_m": 1520,
        "url": "https://i.snih.info/camera/008/last.jpg",
        "page": "https://snih.info/uk/drahobrat/8",
    },
]

# Public Telegram channels readable via t.me/s/<channel> without auth
TELEGRAM_CHANNELS = [
    {"handle": "drahobrat_insider", "title": "Драгобрат Інсайдер"},
    {"handle": "snih_official", "title": "SNIH Official"},
]

NEWS_KEYWORDS = (
    "лід", "лед", "бетон", "пухляк", "пух", "сніг", "снег", "ратрак",
    "витяг", "підйомник", "мультиліфт", "бугель", "крісло", "чайка",
    "вершина", "оаза", "стіг", "жандарм", "туман", "молоко", "вітер",
    "каміння", "каша", "запустили", "працює", "відкрили", "трас",
    "фрірайд", "лавин", "драгобрат",
)

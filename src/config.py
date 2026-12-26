"""Configuration for Dragobrat Snow, Ice & Fog Tracker."""

from __future__ import annotations

LATITUDE = 48.248
LONGITUDE = 24.242
TIMEZONE = "Europe/Kyiv"

# Two reference altitude bands on Dragobrat:
# - Base / forest pistes (Oaza, lower hotels, Zhuravel)
# - Upper ridge / alpine zone above treeline (Stih, Zhandarmy, Chaika top)
ELEVATION_BASE_M = 1350
ELEVATION_TOP_M = 1700

PAST_DAYS = 7
FORECAST_DAYS = 5

DASHBOARD_URL_DEFAULT = "https://westgt.github.io/dragobrat-snow/"

# Key Dragobrat webcams on snih.info (verified full-res JPEG endpoints)
WEBCAMS = [
    {
        "id": "044",
        "slug": "zhandarm",
        "name": "Бугель на Жандарм",
        "zone": "top",
        "elevation_m": 1680,
        "url": "https://i.snih.info/camera/044/last.jpg",
        "page": "https://snih.info/uk/drahobrat/44",
    },
    {
        "id": "036",
        "slug": "chaika_top",
        "name": "Карпатська чайка — висадка",
        "zone": "top",
        "elevation_m": 1620,
        "url": "https://i.snih.info/camera/036/last.jpg",
        "page": "https://snih.info/uk/drahobrat/36",
    },
    {
        "id": "008",
        "slug": "vershyna",
        "name": "Витяг «Вершина Карпат»",
        "zone": "mid",
        "elevation_m": 1520,
        "url": "https://i.snih.info/camera/008/last.jpg",
        "page": "https://snih.info/uk/drahobrat/8",
    },
    {
        "id": "032",
        "slug": "chaika_base",
        "name": "Витяг «Карпатська чайка»",
        "zone": "mid",
        "elevation_m": 1440,
        "url": "https://i.snih.info/camera/032/last.jpg",
        "page": "https://snih.info/uk/drahobrat/32",
    },
    {
        "id": "014",
        "slug": "oaza",
        "name": "СТК «Оаза»",
        "zone": "base",
        "elevation_m": 1360,
        "url": "https://i.snih.info/camera/014/last.jpg",
        "page": "https://snih.info/uk/drahobrat/14",
    },
    {
        "id": "171",
        "slug": "zhuravel",
        "name": "Схил витягу «Журавель»",
        "zone": "base",
        "elevation_m": 1390,
        "url": "https://i.snih.info/camera/171/last.jpg",
        "page": "https://snih.info/uk/drahobrat/171",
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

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
# Max snapshot age (hours) to trust for snow-cover calibration / timelapse capture
WEBCAM_FRESH_CAL_HOURS = 1.5

# Smart Night Mode & hysteresis snow calibration (Claude Block 3 spec)
DAYLIGHT_CACHE_TTL_HOURS = 18.0
DAYLIGHT_SUN_MARGIN_MINUTES = 25
SNOW_CONFIRM_ON_PCT = 50.0
SNOW_CONFIRM_OFF_PCT = 38.0
SNOW_CONFIRM_MIN_CAMS = 3
NIGHT_DARK_LUMA_THRESHOLD = 35.0

# 72-hour timelapse archive settings (3 key panoramic cams, compact 640x360 JPEGs)
TIMELAPSE_CAMS = (
    {"slug": "dragobrat_gk", "short": "Стіг · ГК"},
    {"slug": "oaza", "short": "Оаза"},
    {"slug": "chaika_base", "short": "Чайка"},
)
UPDATE_INTERVAL_HOURS = 1
TIMELAPSE_MAX_HOURS = 72.0
TIMELAPSE_MIN_GAP_MINUTES = 50.0
TIMELAPSE_MAX_FRAMES = 72

# Landscape treeline elevation & Snow Pie multi-slope physics constants (Block 5 v9.0)
TREELINE_M = 1480
PIE_WIND_BASE_KMH = 25.0
PIE_WIND_SPAN_KMH = 35.0
PIE_RIDGE_LOSS_COEF = 0.45
PIE_PISTE_LOSS_COEF = 0.15
PIE_FOREST_GAIN_LEE_COEF = 0.25
PIE_FOREST_GAIN_OTHER_COEF = 0.08
PIE_GROOMER_COMPACT = 0.80
PIE_POWDER_SETTLE_PER_DAY = 0.06
PIE_POWDER_SETTLE_FLOOR = 0.60
PIE_MELT_CM_PER_DEG = 0.50
PIE_RAIN_MELT_CM_PER_MM = 0.30
PIE_PROFILES = (
    {
        "id": "ridge",
        "label": "Хребет",
        "elev_m": 1650,
        "examples": "Стіг верх, Жандарм",
        "wind_k": 1.0,
        "shade": 1.0,
        "groomed": False,
    },
    {
        "id": "piste",
        "label": "Траси",
        "elev_m": 1500,
        "examples": "Чайка, Вершина",
        "wind_k": 0.7,
        "shade": 0.9,
        "groomed": True,
    },
    {
        "id": "forest",
        "label": "Ліс",
        "elev_m": 1420,
        "examples": "Журавель, Оаза, лісові гілки",
        "wind_k": 0.4,
        "shade": 0.6,
        "groomed": False,
    },
)

DASHBOARD_URL_DEFAULT = "https://westgt.github.io/dragobrat-snow/"

# Full Dragobrat webcam catalog on snih.info (collector automatically filters out stale/offline ones!)
# slope_snow_cam=True marks verified open-slope angles used for snow-cover median;
# building/forest/lift-station angles are explicitly False so they cannot skew snow cover.
WEBCAMS = [
    {
        "id": "001",
        "slug": "dragobrat_gk",
        "name": "ГК «Драгобрат» (Стіг)",
        "short_name": "Стіг · ГК",
        "zone": "top",
        "slope_id": "stih",
        "elevation_m": 1520,
        "slope_snow_cam": True,
        "url": "https://i.snih.info/camera/001/last.jpg",
        "page": "https://snih.info/uk/drahobrat/1",
    },
    {
        "id": "150",
        "slug": "doppelmayr",
        "name": "Міленіум / Допельмайр",
        "short_name": "Допельмайр",
        "zone": "mid",
        "slope_id": "stih",
        "elevation_m": 1460,
        "slope_snow_cam": False,
        "url": "https://i.snih.info/camera/150/last.jpg",
        "page": "https://snih.info/uk/drahobrat/150",
    },
    {
        "id": "032",
        "slug": "chaika_base",
        "name": "Витяг «Карпатська чайка»",
        "short_name": "Чайка",
        "zone": "mid",
        "slope_id": "chaika",
        "elevation_m": 1440,
        "slope_snow_cam": True,
        "url": "https://i.snih.info/camera/032/last.jpg",
        "page": "https://snih.info/uk/drahobrat/32",
    },
    {
        "id": "161",
        "slug": "dragobrat_center",
        "name": "ГК «Драгобрат» — центр",
        "short_name": "Центр",
        "zone": "mid",
        "slope_id": "vershyna",
        "elevation_m": 1420,
        "slope_snow_cam": True,
        "url": "https://i.snih.info/camera/161/last.jpg",
        "page": "https://snih.info/uk/drahobrat/161",
    },
    {
        "id": "014",
        "slug": "oaza",
        "name": "СТК «Оаза»",
        "short_name": "Оаза",
        "zone": "base",
        "slope_id": "oaza",
        "elevation_m": 1360,
        "slope_snow_cam": True,
        "url": "https://i.snih.info/camera/014/last.jpg",
        "page": "https://snih.info/uk/drahobrat/14",
    },
    {
        "id": "171",
        "slug": "zhuravel",
        "name": "Схил витягу «Журавель»",
        "short_name": "Журавель",
        "zone": "base",
        "slope_id": "zhuravel",
        "elevation_m": 1390,
        "slope_snow_cam": True,
        "url": "https://i.snih.info/camera/171/last.jpg",
        "page": "https://snih.info/uk/drahobrat/171",
    },
    {
        "id": "151",
        "slug": "hata_magnata",
        "name": "Хата Магната (панорама)",
        "short_name": "Хата Магната",
        "zone": "mid",
        "slope_id": "vershyna",
        "elevation_m": 1410,
        "slope_snow_cam": False,
        "url": "https://i.snih.info/camera/151/last.jpg",
        "page": "https://snih.info/uk/drahobrat/151",
    },
    {
        "id": "172",
        "slug": "hotel_pik",
        "name": "Готель «Пік»",
        "short_name": "Готель Пік",
        "zone": "base",
        "slope_id": "oaza",
        "elevation_m": 1380,
        "slope_snow_cam": False,
        "url": "https://i.snih.info/camera/172/last.jpg",
        "page": "https://snih.info/uk/drahobrat/172",
    },
    # High/seasonal cams — auto-included ONLY when their Last-Modified is fresh (<= 12h)!
    {
        "id": "044",
        "slug": "zhandarm",
        "name": "Бугель на Жандарм",
        "short_name": "Жандарм",
        "zone": "top",
        "slope_id": "zhandarm",
        "elevation_m": 1680,
        "slope_snow_cam": True,
        "url": "https://i.snih.info/camera/044/last.jpg",
        "page": "https://snih.info/uk/drahobrat/44",
    },
    {
        "id": "036",
        "slug": "chaika_top",
        "name": "Карпатська чайка — висадка",
        "short_name": "Чайка верх",
        "zone": "top",
        "slope_id": "chaika",
        "elevation_m": 1620,
        "slope_snow_cam": False,
        "url": "https://i.snih.info/camera/036/last.jpg",
        "page": "https://snih.info/uk/drahobrat/36",
    },
    {
        "id": "008",
        "slug": "vershyna",
        "name": "Витяг «Вершина Карпат»",
        "short_name": "Вершина",
        "zone": "mid",
        "slope_id": "vershyna",
        "elevation_m": 1520,
        "slope_snow_cam": False,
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

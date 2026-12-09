"""Normalize a job location string into one region label.

Labels: UAE, Egypt, Cyprus, Gulf (other), Europe, EMEA, North America, Worldwide,
Multi-region, Other, Unknown.

Matching is on whole words of a normalized text, so "uae" never matches inside
another word, and two-letter codes such as "CA" or "ON" are only trusted as the
last part of a location ("Irvine, CA").
"""

import re

REGION_KEYWORDS = {
    "UAE": ["uae", "united arab emirates", "dubai", "abu dhabi", "sharjah", "ajman"],
    "Egypt": ["egypt", "cairo", "giza", "alexandria", "qesm", "nasr city", "nasser city",
              "heliopolis", "maadi", "ad duqqi", "6th of october", "10th of ramadan", "badr city",
              "markaz"],
    "Cyprus": ["cyprus", "nicosia", "limassol", "larnaca", "paphos", "kellakiou", "latsia",
               "strovolos", "paralimni", "pano lefkaron"],
    "Gulf (other)": ["saudi arabia", "qatar", "kuwait", "bahrain", "oman", "riyadh", "doha"],
    "EMEA": ["emea", "middle east", "mena"],
    "Europe": [
        "europe", "european", "eu", "uk", "united kingdom", "ireland", "spain", "poland", "germany",
        "france", "austria", "sweden", "portugal", "netherlands", "holland", "hungary", "czechia",
        "romania", "bulgaria", "belgium", "slovakia", "slovenia", "italy", "ukraine", "switzerland",
        "norway", "iceland", "denmark", "finland", "greece", "croatia", "lithuania", "latvia",
        "estonia", "serbia", "luxembourg", "malta",
        "amsterdam", "rotterdam", "the hague", "den haag", "utrecht", "leiden", "delft", "gouda",
        "dordrecht", "zaandam", "almere", "amersfoort", "amstelveen", "hilversum", "zoetermeer",
        "schiedam", "nieuwkoop", "alphen aan den rijn", "landsmeer", "hillegom", "alblasserdam",
        "barendrecht", "beverwijk", "bleskensgraaf", "bodegraven", "giessendam", "gorinchem",
        "harmelen", "hoge rijndijk", "ijmuiden", "katwijk aan de rijn", "leerdam", "moerkapelle",
        "naarden", "nieuw vennep", "pijnacker", "ridderkerk", "roelofarendsveen", "sassenheim",
        "schoonrewoerd", "velsen noord", "waddinxveen", "weesp", "westzaan",
    ],
    "North America": ["usa", "us", "united states", "canada", "northern america", "north america",
                      "california", "san francisco", "los angeles", "toronto", "new york"],
    "Other": ["latam", "apac", "americas", "asia", "brazil", "mexico", "argentina", "australia",
              "new zealand", "singapore", "israel", "china", "japan", "india", "hong kong",
              "malaysia", "philippines", "thailand", "vietnam", "south korea", "costa rica",
              "turkiye", "turkey", "alaminos", "africa", "nigeria", "kenya", "south africa"],
}
NORTH_AMERICA_CODES = {"CA", "ON", "TX", "NY", "WA", "MA"}
WORLDWIDE_WORDS = ["anywhere", "worldwide", "global"]
NOT_A_LOCATION = ["alumni", "hour", "month", "not specified"]


def normalize_text(text):
    text = (text if isinstance(text, str) else "").lower()
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return f" {text.strip()} "


def _has(norm, phrase):
    return f" {phrase} " in norm


def _region_of_part(part):
    if part.strip().upper() in NORTH_AMERICA_CODES:
        return "North America"
    norm = normalize_text(part)
    for label, words in REGION_KEYWORDS.items():
        if any(_has(norm, w) for w in words):
            return label
    return None


def normalize_region(location):
    """Return one region label for a raw location string."""
    norm = normalize_text(location)
    if norm.strip() == "" or any(_has(norm, w) for w in NOT_A_LOCATION):
        return "Unknown"
    if any(_has(norm, w) for w in WORLDWIDE_WORDS):
        return "Worldwide"
    if _has(norm, "multi country"):
        return "Multi-region"
    parts = [p for p in re.split(r"[,;/|]", location) if p.strip()]
    labels = {_region_of_part(p) for p in parts}
    labels.discard(None)
    if len(labels) == 1:
        return labels.pop()
    if len(labels) > 1:
        return "Multi-region"
    return _region_of_part(location) or "Other"

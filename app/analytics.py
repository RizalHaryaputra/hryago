import re
from urllib.parse import urlparse

BOT_UA_PATTERN = re.compile(
    r"(whatsapp|telegrambot|linkedinbot|slackbot|discordbot|twitterbot|"
    r"facebookexternalhit|facebot|googlebot|bingbot|yandexbot|baiduspider|"
    r"duckduckbot|applebot|embedly|pinterest|skypeuripreview|preview|crawler|spider)",
    re.IGNORECASE,
)

MOBILE_UA_PATTERN = re.compile(
    r"(android|iphone|ipad|ipod|windows phone|mobile|blackberry|opera mini|iemobile)",
    re.IGNORECASE,
)

REFERER_LABELS = {
    "linkedin.com": "LinkedIn",
    "lnkd.in": "LinkedIn",
    "wa.me": "WhatsApp",
    "whatsapp.com": "WhatsApp",
    "t.me": "Telegram",
    "telegram.org": "Telegram",
    "t.co": "X / Twitter",
    "twitter.com": "X / Twitter",
    "x.com": "X / Twitter",
    "instagram.com": "Instagram",
    "l.instagram.com": "Instagram",
    "facebook.com": "Facebook",
    "l.facebook.com": "Facebook",
    "m.facebook.com": "Facebook",
    "github.com": "GitHub",
    "google.com": "Google",
    "youtube.com": "YouTube",
    "youtu.be": "YouTube",
}


def is_preview_bot(user_agent: str) -> bool:
    if not user_agent:
        return False
    return bool(BOT_UA_PATTERN.search(user_agent))


def parse_device_type(user_agent: str) -> str:
    if user_agent and MOBILE_UA_PATTERN.search(user_agent):
        return "Mobile"
    return "Desktop"


def parse_referer(referer: str) -> str:
    if not referer:
        return "Direct"
    host = (urlparse(referer).hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    if not host:
        return "Direct"
    for domain, label in REFERER_LABELS.items():
        if host == domain or host.endswith(f".{domain}"):
            return label
    return host

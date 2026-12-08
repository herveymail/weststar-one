"""Your logo (Settings › Branding): shown on the sign-in page, in the menu and in the client portal.
Served publicly at /brand/logo/ (the sign-in page needs it before anyone signs in)."""
import hashlib
import os
import re

from django.conf import settings
from django.http import FileResponse, Http404

from .models import Setting

TYPES = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp", "svg": "image/svg+xml"}
MAX_BYTES = 2 * 1024 * 1024
UNSAFE_SVG = re.compile(rb"<\s*script|\bon[a-z]+\s*=|javascript:|<\s*foreignObject|<\s*iframe|<\s*embed|<\s*object|xlink:href\s*=\s*[\"'](?!#)|href\s*=\s*[\"'](?!#)", re.I)


def _dir():
    d = os.path.join(settings.MEDIA_ROOT, "brand")
    os.makedirs(d, exist_ok=True)
    return d


def logo_url() -> str:
    name = Setting.get("brand.logo", "")
    return f"/brand/logo/?v={name.split('.')[0][-8:]}" if name else ""


def logo_is_light() -> bool:
    """True for a white or very pale logo (made for dark backgrounds): on white paper it needs a coloured band behind it."""
    name = Setting.get("brand.logo", "")
    return _is_light(name) if name and "/" not in name and ".." not in name else False


_light_seen: dict = {}


def _is_light(name: str) -> bool:
    if name in _light_seen:  # the file name carries a hash of the image, so the answer never changes for a name
        return _light_seen[name]
    path, light = os.path.join(_dir(), name), False
    try:
        if name.endswith(".svg"):
            with open(path, "rb") as f:
                colours = re.findall(rb"(?:fill|stroke|stop-color)\s*[:=]\s*[\"']?\s*(#[0-9a-fA-F]{3,6}|white|[a-z]+)", f.read())
            real = [c.lower() for c in colours if c.lower() not in (b"none", b"currentcolor", b"transparent")]
            pale = [c for c in real if c in (b"white", b"#fff", b"#ffffff") or (len(c) == 7 and min(int(c[i:i + 2], 16) for i in (1, 3, 5)) >= 225)]
            light = bool(real) and len(pale) == len(real)
        else:
            from PIL import Image, ImageStat
            with Image.open(path) as im:
                im = im.convert("RGBA")
                im.thumbnail((160, 160))
                mask = im.getchannel("A").point(lambda v: 255 if v > 40 else 0)
                if mask.getbbox() and im.getchannel("A").getextrema()[0] < 40:  # only a logo with a see-through background can vanish
                    light = ImageStat.Stat(im.convert("L"), mask=mask).mean[0] >= 215
    except Exception:  # noqa: BLE001, S110 — an unreadable logo just isn't treated as light
        light = False
    if os.path.exists(path):
        _light_seen[name] = light
    return light


def save_logo(f) -> str:
    """Returns '' when saved, else the problem in plain words."""
    ext = (f.name.rsplit(".", 1)[-1] if "." in f.name else "").lower()
    if ext not in TYPES:
        return "The logo must be a PNG, JPG, WebP or SVG file."
    if f.size > MAX_BYTES:
        return "The logo must be 2 MB or smaller."
    data = f.read()
    if ext == "svg" and UNSAFE_SVG.search(data):
        return "That SVG has scripts or links in it. Export a plain SVG, or use a PNG."
    if ext in ("png", "jpg", "jpeg", "webp") and not (data[:8] == b"\x89PNG\r\n\x1a\n" or data[:3] == b"\xff\xd8\xff" or data[8:12] == b"WEBP"):
        return "That file isn't a real image."
    name = f"logo-{hashlib.sha256(data).hexdigest()[:12]}.{ext}"
    for old in os.listdir(_dir()):
        if old.startswith("logo-"):
            os.remove(os.path.join(_dir(), old))
    with open(os.path.join(_dir(), name), "wb") as out:
        out.write(data)
    Setting.put("brand.logo", name)
    return ""


def remove_logo():
    for old in os.listdir(_dir()):
        if old.startswith("logo-"):
            os.remove(os.path.join(_dir(), old))
    Setting.objects.filter(key="brand.logo").delete()


def logo_view(request):
    name = Setting.get("brand.logo", "")
    path = os.path.join(_dir(), name) if name and "/" not in name and ".." not in name else ""
    if not path or not os.path.exists(path):
        raise Http404
    r = FileResponse(open(path, "rb"), content_type=TYPES.get(name.rsplit(".", 1)[-1], "application/octet-stream"))
    r["Cache-Control"] = "public, max-age=86400"
    r["X-Content-Type-Options"] = "nosniff"
    r["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'; sandbox"
    return r


def _shade(hex_color: str, amt: float) -> str:
    """Darken (amt < 0) or lighten (amt > 0) a #rrggbb colour — same maths as the old login page."""
    import re
    m = re.fullmatch(r"#?([0-9a-fA-F]{6})", (hex_color or "").strip())
    h = m.group(1) if m else "0b2545"
    out = "#"
    for i in (0, 2, 4):
        v = int(h[i:i + 2], 16)
        v = v * (1 + amt) if amt < 0 else v + (255 - v) * amt
        out += f"{max(0, min(255, round(v))):02x}"
    return out


def _notice(key):
    from .legal import notice
    return notice(key)


def login_brand() -> dict:
    """Everything the split sign-in pages (staff and client portal) show, like the old Weststar One."""
    import re

    from .models import Setting
    color = (Setting.get("brand.login_color", "") or "").strip()
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        color = "#1e4f8f"
    site = (Setting.get("company.website", "") or "").strip()
    return {
        "lb_name": Setting.get("company.name", "") or Setting.get("brand.app_name", "") or "Weststar ONE",
        "lb_phone": Setting.get("company.phone", ""),
        "lb_tel": re.sub(r"[^0-9+]", "", Setting.get("company.phone", "") or ""),
        "lb_email": Setting.get("company.email", "") or Setting.get("email.support_address", ""),
        "lb_site": site, "lb_site_url": site if site.startswith(("http://", "https://")) else (f"https://{site}" if site else ""),
        "lb_site_label": re.sub(r"^https?://", "", site).rstrip("/"),
        "lb_panel": color, "lb_panel2": _shade(color, -0.45),
        "lb_terms": Setting.get("brand.login_terms", ""),
        "lb_notice_staff": _notice("notice_staff"), "lb_notice_portal": _notice("notice_portal"), "lb_notice_tickets": _notice("notice_tickets"),
        "lb_year": __import__("django.utils.timezone", fromlist=["now"]).now().year,
    }

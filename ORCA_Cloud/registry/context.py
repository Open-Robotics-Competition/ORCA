from pathlib import Path
from django.conf import settings

from django.templatetags.static import static


STYLESHEET = Path(__file__).resolve().parent / "static" / "site.css"


def site_assets(request):
    # Development uses unhashed static paths. Refresh the cache key even on CSS-only edits.
    return {"dev_mode": settings.DEV_MODE,
            "stylesheet_url": f"{static('site.css')}?v={STYLESHEET.stat().st_mtime_ns}"}

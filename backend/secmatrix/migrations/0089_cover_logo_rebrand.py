"""Update the built-in "Logo SecMatrix" cover image to the new SecMatrix logo
(vectorized Cairo wordmark, rendered to PNG), dropping the previous mark.

Fresh installs already get the new logo via ``DEFAULT_COVER_IMAGES`` (seeded in
startup). This migration brings existing installs in line, but only for cover
images named ``Logo SecMatrix`` whose data still matches the *previous* default
logo — a user who replaced the logo with their own is left untouched.
"""

import hashlib

from django.db import migrations

# sha256 of the previous default "Logo SecMatrix" data URI (set by migration
# 0085). Only images whose current data hashes to this are replaced.
_OLD_LOGO_SHA = "b56c82762d0f21b3c49c16ba761c67a82cf94d514557de653eb130afac011fe3"


def _new_logo_data():
    from secmatrix.services.default_cover import DEFAULT_COVER_IMAGES
    for img in DEFAULT_COVER_IMAGES:
        if img.get("name") == "Logo SecMatrix":
            return img.get("data")
    return None


def forward(apps, schema_editor):
    ReportTheme = apps.get_model("secmatrix", "ReportTheme")
    new_data = _new_logo_data()
    if not new_data:
        return
    for theme in ReportTheme.objects.all():
        images = theme.images or []
        changed = False
        for img in images:
            if not isinstance(img, dict) or img.get("name") != "Logo SecMatrix":
                continue
            cur = img.get("data") or ""
            if hashlib.sha256(cur.encode("utf-8")).hexdigest() == _OLD_LOGO_SHA:
                img["data"] = new_data
                changed = True
        if changed:
            theme.images = images
            theme.save(update_fields=["images"])


def backward(apps, schema_editor):
    # One-way data fix; nothing to undo.
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("secmatrix", "0088_branding_local_assets"),
    ]

    operations = [
        migrations.RunPython(forward, backward),
    ]

"""Remap stored role values from the old enum to the EOC Users Role Matrix enum.

Old: 10 HQ Admin, 20 Regional Admin, 30 Staff, 40 Partner, 50 Viewer
New: 10 Super Admin, 20 HQ User, 30 PMER User, 40 Regional Admin, 50 Regional User

Old values overlap with new ones (e.g. 20 and 40 swap meaning), so the remap runs as a
single UPDATE with CASE on the *old* value. Every row is read before it is written,
so a row is never remapped twice.

Mapping (forward):
- HQ Admin (10)        -> Super Admin (10), region cleared (national role)
- Regional Admin (20)  -> Regional Admin (40)
- Staff/Partner/Viewer -> Regional User (50) if a region is set, else HQ User (20)
"""

from django.db import migrations
from django.db.models import Case, IntegerField, Q, Value, When

OLD_HQ_ADMIN, OLD_REGIONAL_ADMIN, OLD_STAFF, OLD_PARTNER, OLD_VIEWER = 10, 20, 30, 40, 50
SUPER_ADMIN, HQ_USER, PMER_USER, REGIONAL_ADMIN, REGIONAL_USER = 10, 20, 30, 40, 50

OLD_READ_ONLY = (OLD_STAFF, OLD_PARTNER, OLD_VIEWER)


def remap_forward(apps, schema_editor):
    User = apps.get_model("users", "User")
    User.objects.update(
        role=Case(
            When(role=OLD_HQ_ADMIN, then=Value(SUPER_ADMIN)),
            When(role=OLD_REGIONAL_ADMIN, then=Value(REGIONAL_ADMIN)),
            When(Q(role__in=OLD_READ_ONLY, region__isnull=False), then=Value(REGIONAL_USER)),
            When(role__in=OLD_READ_ONLY, then=Value(HQ_USER)),
            default="role",
            output_field=IntegerField(),
        ),
    )
    # National roles must not carry a region.
    User.objects.filter(role=SUPER_ADMIN, region__isnull=False).update(region=None)


def remap_backward(apps, schema_editor):
    """Best-effort reverse: Staff/Partner/Viewer distinction is lost, so read-only roles go back to Viewer."""
    User = apps.get_model("users", "User")
    User.objects.update(
        role=Case(
            When(role=SUPER_ADMIN, then=Value(OLD_HQ_ADMIN)),
            When(role=REGIONAL_ADMIN, then=Value(OLD_REGIONAL_ADMIN)),
            When(role=PMER_USER, then=Value(OLD_STAFF)),
            When(role__in=(HQ_USER, REGIONAL_USER), then=Value(OLD_VIEWER)),
            default="role",
            output_field=IntegerField(),
        ),
    )


class Migration(migrations.Migration):
    dependencies = [
        ("users", "0002_alter_user_region_alter_user_role"),
    ]

    operations = [
        migrations.RunPython(remap_forward, remap_backward),
    ]

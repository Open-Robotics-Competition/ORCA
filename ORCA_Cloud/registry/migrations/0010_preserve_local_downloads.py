"""Preserve venue downloads made before remote hosting was available."""
from django.db import migrations


def reserve_downloads(apps, schema_editor):
    db = schema_editor.connection.alias
    downloads = apps.get_model("registry", "VenueKey").objects.using(db).filter(
        downloaded=True, event_id__isnull=False)
    apps.get_model("registry", "Event").objects.using(db).filter(
        pk__in=downloads.values("event_id")).update(local_reserved=True)


class Migration(migrations.Migration):
    dependencies = [("registry", "0009_hosted_events")]
    operations = [migrations.RunPython(reserve_downloads, migrations.RunPython.noop)]

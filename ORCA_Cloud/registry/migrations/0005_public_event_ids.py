from django.db import migrations, models


def assign_ids(apps, schema_editor):
    db = schema_editor.connection.alias
    events = apps.get_model("registry", "Event").objects.using(db)
    days = apps.get_model("registry", "EventDay").objects.using(db)
    # Existing SQLite registries have no creation timestamp. Preserve insertion order.
    ordered = (events.extra(select={"creation_order": "rowid"}).order_by("creation_order")
               if schema_editor.connection.vendor == "sqlite" else events.order_by("pk"))
    counts = {}
    for event in ordered:
        n = counts[event.date] = counts.get(event.date, 0) + 1
        event.public_id = f"ORC-{event.game.upper()}-{event.date:%m-%d-%Y}-{n}"
        event.save(using=db, update_fields=["public_id"])
    for date, n in counts.items():
        days.create(date=date, last_number=n)


class Migration(migrations.Migration):
    dependencies = [("registry", "0004_event_venue_codes")]
    operations = [
        migrations.CreateModel(name="EventDay", fields=[
            ("date", models.DateField(primary_key=True, serialize=False)),
            ("last_number", models.PositiveIntegerField(default=0)),
        ]),
        migrations.CreateModel(name="EventAlias", fields=[
            ("public_id", models.CharField(max_length=64, primary_key=True, serialize=False)),
            ("event", models.ForeignKey(on_delete=models.CASCADE, to="registry.event")),
        ]),
        migrations.AddField(model_name="event", name="public_id",
                            field=models.CharField(max_length=64, null=True, editable=False)),
        migrations.RunPython(assign_ids, migrations.RunPython.noop),
        migrations.AlterField(model_name="event", name="public_id",
                              field=models.CharField(max_length=64, unique=True, editable=False)),
    ]

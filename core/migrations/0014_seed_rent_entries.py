from datetime import date
from django.db import migrations


def seed_rent_entries(apps, schema_editor):
    User = apps.get_model("auth", "User")
    RentEntry = apps.get_model("core", "RentEntry")

    parth = User.objects.filter(username="parth").first()
    if not parth or RentEntry.objects.filter(user=parth).exists():
        return

    rows = [
        (2, 2026, date(2026, 3, 10), "6000.00", "", None, None, "6000.00", "divyesh bhai", "gita ben", "offline", ""),
        (3, 2026, date(2026, 4, 10), "6000.00", "", None, None, "6000.00", "divyesh bhai", "gita ben", "offline", ""),
        (4, 2026, date(2026, 5, 8), "6000.00", "", None, None, "6000.00", "divyesh bhai", "parth", "online", ""),
        (5, 2026, date(2026, 6, 5), "6000.00", "", None, None, "6000.00", "divyesh bhai", "parth", "online", ""),
        (6, 2026, date(2026, 7, 8), "6000.00", "", None, None, "6000.00", "divyesh bhai", "parth", "online", ""),
        (7, 2026, date(2026, 8, 5), "6000.00", "", None, None, "6000.00", "divyesh bhai", "parth", "online", ""),
        (8, 2026, date(2026, 9, 8), "6000.00", "", None, None, "6000.00", "divyesh bhai", "parth", "online", ""),
        (9, 2026, date(2026, 10, 8), "6100.00", "0-300", "300.00", "8.00", "10000.00", "bansi ben", "parth", "online", ""),
        (10, 2026, None, "6100.00", "", None, None, "6100.00", "divyesh bhai", "parth", "adjustment", "4800 ghee + 1300 shing = 6100"),
        (11, 2026, date(2026, 12, 4), "6100.00", "300-500", "200.00", "8.00", "7700.00", "divyesh bhai", "parth", "online", ""),
    ]

    RentEntry.objects.bulk_create([
        RentEntry(
            user=parth,
            rent_month=m,
            rent_year=y,
            receive_date=rd,
            rent_amount=amt,
            unit_from_to=u_range,
            units=units,
            unit_price=u_price,
            total_amount=total,
            paid_from=p_from,
            paid_to=p_to,
            payment_mode=mode,
            notes=notes,
        )
        for (m, y, rd, amt, u_range, units, u_price, total, p_from, p_to, mode, notes) in rows
    ])


def unseed_rent_entries(apps, schema_editor):
    User = apps.get_model("auth", "User")
    RentEntry = apps.get_model("core", "RentEntry")
    parth = User.objects.filter(username="parth").first()
    if parth:
        RentEntry.objects.filter(user=parth).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0013_rententry"),
    ]

    operations = [
        migrations.RunPython(seed_rent_entries, unseed_rent_entries),
    ]

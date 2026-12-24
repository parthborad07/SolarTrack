from django.contrib import admin
from .models import EnergyReading, SolarProfile, ElectricityBill, RentEntry


@admin.register(EnergyReading)
class EnergyReadingAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "user",
        "reading_date",
        "generation_kwh",
        "solar_power_kw",
        "grid_import_kwh",
        "grid_export_kwh",
        "torrent_ip_md_kw",
    )
    list_filter = ("user", "reading_date")
    search_fields = ("user__username", "user__email")
    date_hierarchy = "reading_date"
    ordering = ("-reading_date", "-id")


@admin.register(SolarProfile)
class SolarProfileAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "system_name",
        "capacity_kw",
        "city",
        "consumer_no",
        "solar_buyback_rate",
        "installation_date",
        "is_rent_viewer",
        "rent_owner",
        "updated_at",
    )
    list_filter = ("city", "installation_date", "is_rent_viewer")
    search_fields = ("user__username", "user__email", "system_name", "consumer_no", "city")
    ordering = ("user__username",)


@admin.register(ElectricityBill)
class ElectricityBillAdmin(admin.ModelAdmin):
    list_display = (
        "bill_number",
        "user",
        "start_date",
        "end_date",
        "billing_days",
        "solar_generated",
        "import_units",
        "export_units",
        "net_units",
        "final_bill_amount",
        "carried_forward_credit",
        "created_at",
    )
    list_filter = ("user", "end_date", "created_at")
    search_fields = ("bill_number", "user__username", "user__email")
    date_hierarchy = "end_date"
    ordering = ("-end_date", "-id")
    readonly_fields = ("created_at",)


@admin.register(RentEntry)
class RentEntryAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "rent_month",
        "rent_year",
        "receive_date",
        "rent_amount",
        "unit_from_to",
        "units",
        "unit_price",
        "total_amount",
        "paid_from",
        "paid_to",
        "payment_mode",
    )
    list_filter = ("user", "rent_year", "payment_mode")
    search_fields = ("paid_from", "paid_to", "notes")
    ordering = ("-rent_year", "-rent_month", "-id")
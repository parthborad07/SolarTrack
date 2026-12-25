from django.db import models
from django.conf import settings

class EnergyReading(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="energy_readings",
        null=True,
        blank=True,
    )
    reading_date = models.DateField()

    # Solar meter
    generation_kwh = models.DecimalField(max_digits=12, decimal_places=2)
    solar_power_kw = models.DecimalField(
        max_digits=12, decimal_places=3, null=True, blank=True
    )

    # Torrent meter
    grid_import_kwh = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )
    grid_export_kwh = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )
    torrent_ip_md_kw = models.DecimalField(
        max_digits=12, decimal_places=3, null=True, blank=True
    )
    @property
    def torrent_ep_kwh_2(self):
        if self.grid_export_kwh is None or self.grid_import_kwh is None:
            return None

        return self.grid_export_kwh - self.grid_import_kwh


    class Meta:
        ordering = ["-reading_date"]

    def __str__(self):
        return f"{self.reading_date}: {self.generation_kwh} kWh generated"


class SolarProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="solar_profile",
    )
    system_name = models.CharField(max_length=100, default="Home Solar")
    capacity_kw = models.DecimalField(
        max_digits=8, decimal_places=2, null=True, blank=True
    )
    installation_date = models.DateField(null=True, blank=True)
    city = models.CharField(max_length=100, blank=True)
    consumer_no = models.CharField(max_length=50, default="012345678", blank=True)
    solar_buyback_rate = models.DecimalField(
        max_digits=6, decimal_places=2, default=2.25, help_text="Surplus Solar Buyback Rate (Rs/unit)"
    )
    is_rent_viewer = models.BooleanField(default=False)
    rent_owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="rent_viewers",
    )
    rent_tenant_filter = models.CharField(max_length=100, blank=True)
    rent_security_deposit = models.DecimalField(max_digits=10, decimal_places=2, default=10000.00)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.system_name} - {self.user.username}"


class ElectricityBill(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="electricity_bills",
    )
    bill_number = models.CharField(max_length=50, unique=True)
    start_reading = models.ForeignKey(
        EnergyReading,
        on_delete=models.CASCADE,
        related_name="bills_as_start",
    )
    end_reading = models.ForeignKey(
        EnergyReading,
        on_delete=models.CASCADE,
        related_name="bills_as_end",
    )
    start_date = models.DateField()
    end_date = models.DateField()
    billing_days = models.IntegerField(default=60)

    # Meter Readings & Units
    import_start = models.DecimalField(max_digits=12, decimal_places=2)
    import_end = models.DecimalField(max_digits=12, decimal_places=2)
    import_units = models.DecimalField(max_digits=12, decimal_places=2)  # A (Import Units)

    export_start = models.DecimalField(max_digits=12, decimal_places=2)
    export_end = models.DecimalField(max_digits=12, decimal_places=2)
    export_units = models.DecimalField(max_digits=12, decimal_places=2)  # B (Export Units)

    solar_start = models.DecimalField(max_digits=12, decimal_places=2)
    solar_end = models.DecimalField(max_digits=12, decimal_places=2)
    solar_generated = models.DecimalField(max_digits=12, decimal_places=2)

    net_units = models.DecimalField(max_digits=12, decimal_places=2)      # A - B
    billed_units = models.DecimalField(max_digits=12, decimal_places=2, default=0.0)
    surplus_units = models.DecimalField(max_digits=12, decimal_places=2, default=0.0)

    # Torrent Power Exact Breakdown Fields (A to J)
    energy_charges = models.DecimalField(max_digits=10, decimal_places=2, default=0.0)          # A
    fixed_charges = models.DecimalField(max_digits=10, decimal_places=2, default=50.0)           # B
    base_fpppa_rate = models.DecimalField(max_digits=6, decimal_places=2, default=3.72)
    base_fpppa = models.DecimalField(max_digits=10, decimal_places=2, default=0.0)               # C
    fpppa_percentage_rate = models.DecimalField(max_digits=6, decimal_places=2, default=8.00)
    fpppa_percentage_charge = models.DecimalField(max_digits=10, decimal_places=2, default=0.0)  # D
    total_without_duty = models.DecimalField(max_digits=10, decimal_places=2, default=0.0)       # E (A+B+C+D)
    govt_duty = models.DecimalField(max_digits=10, decimal_places=2, default=0.0)                # F (15% of E)
    total_with_duty = models.DecimalField(max_digits=10, decimal_places=2, default=0.0)          # G (E+F)
    previous_dues = models.DecimalField(max_digits=10, decimal_places=2, default=0.0)            # H
    solar_credit = models.DecimalField(max_digits=10, decimal_places=2, default=0.0)             # I (Surplus * 2.25)
    final_bill_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0.0)       # J (Final Payable)
    carried_forward_credit = models.DecimalField(max_digits=10, decimal_places=2, default=0.0)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-end_date", "-id"]

    def __str__(self):
        return f"Bill {self.bill_number} ({self.start_date} to {self.end_date}) - Rs {self.final_bill_amount}"


class RentEntry(models.Model):
    MONTH_CHOICES = [
        (1, "January (1)"),
        (2, "February (2)"),
        (3, "March (3)"),
        (4, "April (4)"),
        (5, "May (5)"),
        (6, "June (6)"),
        (7, "July (7)"),
        (8, "August (8)"),
        (9, "September (9)"),
        (10, "October (10)"),
        (11, "November (11)"),
        (12, "December (12)"),
    ]
    PAYMENT_MODES = [
        ("online", "Online"),
        ("offline", "Offline"),
        ("adjustment", "Adjustment / Goods"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="rent_entries",
    )
    rent_month = models.PositiveSmallIntegerField(choices=MONTH_CHOICES)
    rent_year = models.PositiveIntegerField(default=2026)
    receive_date = models.DateField(null=True, blank=True)
    rent_amount = models.DecimalField(max_digits=10, decimal_places=2)

    unit_from_to = models.CharField(max_length=50, blank=True)
    units = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    unit_price = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)

    total_amount = models.DecimalField(max_digits=10, decimal_places=2)
    paid_from = models.CharField(max_length=100, blank=True)
    paid_to = models.CharField(max_length=100, blank=True)
    payment_mode = models.CharField(max_length=30, choices=PAYMENT_MODES, default="online")
    notes = models.CharField(max_length=255, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-rent_year", "-rent_month", "-id"]

    @property
    def month_short_name(self):
        names = [
            "", "Jan", "Feb", "Mar", "Apr", "May", "Jun",
            "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
        ]
        if 1 <= self.rent_month <= 12:
            return names[self.rent_month]
        return str(self.rent_month)

    @property
    def electricity_charge(self):
        if self.units is not None and self.unit_price is not None:
            return round(float(self.units) * float(self.unit_price), 2)
        return 0.0

    def __str__(self):
        return f"{self.month_short_name} {self.rent_year} - Rs {self.total_amount} ({self.paid_from or 'Tenant'})"
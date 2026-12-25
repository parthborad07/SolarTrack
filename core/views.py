import uuid
from calendar import monthrange
from datetime import date, timedelta
from collections import defaultdict
from functools import wraps

from django.contrib import messages
from django.contrib.auth import login as auth_login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.http import HttpResponseForbidden
from django.shortcuts import redirect, render, get_object_or_404
from django.utils import timezone

from .forms import EnergyReadingForm, SolarProfileForm, SignUpForm, RentEntryForm
from .models import EnergyReading, SolarProfile, ElectricityBill, RentEntry
from .billing import compute_torrent_bill


def _get_rent_viewer_profile(user):
    """Return the user's SolarProfile if this account is a read-only rent viewer, else None."""
    if not user or not user.is_authenticated:
        return None
    solar_profile = SolarProfile.objects.filter(user=user).first()
    if solar_profile and solar_profile.is_rent_viewer:
        return solar_profile
    return None


def _solar_owner_required(view_func):
    """Block rent-only viewer accounts from solar, billing, and profile pages."""
    @wraps(view_func)
    @login_required
    def _wrapped(request, *args, **kwargs):
        if _get_rent_viewer_profile(request.user) is not None:
            return redirect("core:rent-sheet")
        return view_func(request, *args, **kwargs)

    return _wrapped


@login_required
def post_login_redirect(request):
    """Route logged-in users to Rent Sheet (view-only) or Solar Dashboard based on role."""
    if _get_rent_viewer_profile(request.user) is not None:
        return redirect("core:rent-sheet")
    return redirect("core:dashboard")


def landing_page(request):
    """
    Public landing page introducing SolarTrack: what rooftop solar tracking is,
    how bi-directional net metering works, and Torrent Power tariff calculations.
    Users must log in to access personal dashboards and readings.
    """
    if request.user.is_authenticated:
        return redirect("core:post-login")

    return render(
        request,
        "core/landing.html",
        {
            "is_auth": request.user.is_authenticated,
        },
    )


def signup_view(request):
    """
    User registration view. Allows new users to create their credentials and
    automatically initialize their solar rooftop plant profile.
    Immediately logs in the user and redirects to the dashboard upon success.
    """
    if request.user.is_authenticated:
        return redirect("core:post-login")

    if request.method == "POST":
        form = SignUpForm(request.POST)
        if form.is_valid():
            user = form.save()
            auth_login(request, user)
            return redirect("core:dashboard")
    else:
        form = SignUpForm()

    return render(request, "registration/signup.html", {"form": form})


def _calculate_daily_consumption(previous_reading, current_reading):
    """
    Calculate home electricity consumption (kWh) between two readings:
    Home Used = Solar Generated + Grid Import - Grid Export.
    Returns None if meter registers are missing or contain invalid negative deltas.
    """
    if previous_reading is None or current_reading is None:
        return None
    if (
        previous_reading.grid_import_kwh is None
        or previous_reading.grid_export_kwh is None
        or current_reading.grid_import_kwh is None
        or current_reading.grid_export_kwh is None
    ):
        return None

    gen_diff = current_reading.generation_kwh - previous_reading.generation_kwh
    import_diff = current_reading.grid_import_kwh - previous_reading.grid_import_kwh
    export_diff = current_reading.grid_export_kwh - previous_reading.grid_export_kwh

    if gen_diff < 0 or import_diff < 0 or export_diff < 0:
        return None

    consumption = gen_diff + import_diff - export_diff
    if consumption < 0:
        return None
    return round(float(consumption), 2)


def _build_daily_energy_maps(unique_readings):
    """
    Build per-date generation, home-consumption, and estimated-flag maps from date-sorted readings.
    When days are skipped between readings (days_diff > 1), distribute the interval difference
    evenly across all days in that gap and mark every day in the gap as estimated.
    """
    daily_gen_map = {}
    daily_cons_map = {}
    daily_estimated_map = {}

    for idx in range(1, len(unique_readings)):
        prev_r = unique_readings[idx - 1]
        curr_r = unique_readings[idx]
        days_diff = (curr_r.reading_date - prev_r.reading_date).days
        if days_diff <= 0:
            continue

        gen_diff = curr_r.generation_kwh - prev_r.generation_kwh
        per_day_gen = round(float(gen_diff) / days_diff, 2) if gen_diff >= 0 else None

        total_cons = _calculate_daily_consumption(prev_r, curr_r)
        per_day_cons = round(total_cons / days_diff, 2) if total_cons is not None else None
        is_gap_averaged = days_diff > 1

        for offset in range(1, days_diff + 1):
            day_date = prev_r.reading_date + timedelta(days=offset)
            if per_day_gen is not None:
                daily_gen_map[day_date] = per_day_gen
                daily_estimated_map[day_date] = is_gap_averaged
            if per_day_cons is not None:
                daily_cons_map[day_date] = per_day_cons

    return daily_gen_map, daily_cons_map, daily_estimated_map


@_solar_owner_required
def dashboard(request):
    readings = list(
        EnergyReading.objects.filter(user=request.user).order_by("reading_date", "pk")
    )

    today = timezone.localdate()

    month_param = request.GET.get("month")
    period = request.GET.get("period", "month")
    if month_param == "all":
        period = "year"
    elif period not in ("month", "year"):
        period = "month"

    try:
        selected_year = int(request.GET.get("year", today.year))
        if not 1900 <= selected_year <= 2100:
            selected_year = today.year
    except (TypeError, ValueError):
        selected_year = today.year

    if period == "year":
        selected_month = "all"
    else:
        try:
            selected_month = int(month_param) if month_param else today.month
            if not 1 <= selected_month <= 12:
                selected_month = today.month
        except (TypeError, ValueError):
            selected_month = today.month

    # Map readings by date (keeping latest reading per date) and distribute any skipped-day gaps
    reading_by_date = {}
    for reading in readings:
        reading_by_date[reading.reading_date] = reading
    unique_readings = list(reading_by_date.values())
    daily_gen_map, daily_cons_map, daily_estimated_map = _build_daily_energy_maps(unique_readings)

    chart_labels = []
    daily_values = []
    estimated_values = []
    consumption_values = []
    is_estimated_flags = []

    if period == "month":
        # Days from 1 to the end of the selected month
        number_of_days = monthrange(selected_year, selected_month)[1]
        dates_to_show = [
            date(selected_year, selected_month, day)
            for day in range(1, number_of_days + 1)
        ]

        month_start = date(selected_year, selected_month, 1)
        selected_month_name = month_start.strftime("%B")
        x_axis_title = f"Month: {selected_month_name} {selected_year}"

        for current_date in dates_to_show:
            chart_labels.append(current_date.strftime("%d"))
            gen_val = daily_gen_map.get(current_date)
            cons_val = daily_cons_map.get(current_date)
            is_estimated = daily_estimated_map.get(current_date, False)

            if gen_val is not None:
                if not is_estimated:
                    daily_values.append(gen_val)
                    estimated_values.append(None)
                    is_estimated_flags.append(False)
                else:
                    daily_values.append(None)
                    estimated_values.append(gen_val)
                    is_estimated_flags.append(True)
            else:
                daily_values.append(None)
                estimated_values.append(None)
                is_estimated_flags.append(False)

            consumption_values.append(cons_val)

        chart_title = f"Daily Solar Generation vs Home Consumption — {selected_month_name} {selected_year}"
        stat_daily_values = [
            val for val in (daily_gen_map.get(d) for d in dates_to_show) if val is not None
        ]
        stat_consumption_values = [v for v in consumption_values if v is not None]

    else:
        chart_labels = [
            "Jan", "Feb", "Mar", "Apr", "May", "Jun",
            "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
        ]
        selected_month_name = ""
        x_axis_title = f"Year: {selected_year}"

        monthly_differences = defaultdict(list)
        monthly_consumption_diffs = defaultdict(list)
        logged_months = {
            r.reading_date.month
            for r in unique_readings
            if r.reading_date.year == selected_year
        }

        for day_date, val in daily_gen_map.items():
            if day_date.year == selected_year:
                monthly_differences[day_date.month].append(val)

        for day_date, val in daily_cons_map.items():
            if day_date.year == selected_year:
                monthly_consumption_diffs[day_date.month].append(val)

        # Calculate monthly total generation & total home consumption (kWh) for each month
        daily_values = []
        estimated_values = []
        consumption_values = []
        is_estimated_flags = []
        for month_number in range(1, 13):
            differences = monthly_differences[month_number]
            if differences:
                month_total_gen = round(sum(differences), 2)
                if month_number in logged_months:
                    daily_values.append(month_total_gen)
                    estimated_values.append(None)
                    is_estimated_flags.append(False)
                else:
                    daily_values.append(None)
                    estimated_values.append(month_total_gen)
                    is_estimated_flags.append(True)
            else:
                daily_values.append(None)
                estimated_values.append(None)
                is_estimated_flags.append(False)

            cons_diffs = monthly_consumption_diffs[month_number]
            if cons_diffs:
                consumption_values.append(round(sum(cons_diffs), 2))
            else:
                consumption_values.append(None)

        chart_title = f"Monthly Solar Generation vs Home Consumption — {selected_year}"
        stat_daily_values = [
            val for day_date, val in daily_gen_map.items() if day_date.year == selected_year
        ]
        stat_consumption_values = [
            val for day_date, val in daily_cons_map.items() if day_date.year == selected_year
        ]

    current_year = today.year

    # Current year and preceding 5 years
    years = list(range(current_year, current_year - 6, -1))

    # Include any additional years present in readings
    reading_years = {
        reading.reading_date.year for reading in readings
    }
    years = sorted(set(years) | reading_years, reverse=True)

    # Ensure selected year is in dropdown
    if selected_year not in years:
        years.append(selected_year)
        years.sort(reverse=True)

    latest_reading = readings[-1] if readings else None

    # Get Solar Profile
    solar_profile, _ = SolarProfile.objects.get_or_create(user=request.user)

    # Calculate individual deltas for all readings
    readings_with_delta = []
    prev_r = None
    for r in readings:
        delta = None
        if prev_r is not None:
            delta = round(float(r.generation_kwh - prev_r.generation_kwh), 2)
        readings_with_delta.append({
            "reading": r,
            "delta": delta,
        })
        prev_r = r

    recent_readings = list(reversed(readings_with_delta))
    latest_delta = readings_with_delta[-1]["delta"] if readings_with_delta else None

    # System capacity and live load utilization
    capacity_kw = float(solar_profile.capacity_kw) if (solar_profile and solar_profile.capacity_kw) else 3.69
    power_kw = float(latest_reading.solar_power_kw) if (latest_reading and latest_reading.solar_power_kw is not None) else None
    capacity_utilization = round((power_kw / capacity_kw) * 100, 1) if (power_kw is not None and capacity_kw) else None

    # Net Units (A - B) calculation matching Bill Generator page
    net_units = None
    is_net_exporter = False
    is_cycle_net_exporter = False
    billing_start_reading = None

    if readings and latest_reading:
        # Priority: End date/reading of last generated bill
        last_bill = ElectricityBill.objects.filter(user=request.user).order_by("-end_date", "-id").first()
        if (
            last_bill
            and last_bill.end_reading
            and last_bill.end_reading.reading_date < latest_reading.reading_date
        ):
            billing_start_reading = last_bill.end_reading
        elif len(readings) >= 2:
            ideal_target_date = latest_reading.reading_date - timedelta(days=60)
            earlier_readings = [r for r in readings if r.reading_date < latest_reading.reading_date]
            if earlier_readings:
                billing_start_reading = min(earlier_readings, key=lambda r: abs((r.reading_date - ideal_target_date).days))
            else:
                billing_start_reading = readings[0]

        if billing_start_reading and billing_start_reading.reading_date <= latest_reading.reading_date:
            cycle_bill = compute_torrent_bill(
                start_reading=billing_start_reading,
                end_reading=latest_reading,
                buyback_rate=float(solar_profile.solar_buyback_rate or 2.25),
            )
            net_units = cycle_bill["net_units"]
            is_cycle_net_exporter = cycle_bill["is_net_exporter"]
        elif latest_reading.grid_export_kwh is not None and latest_reading.grid_import_kwh is not None:
            net_units = round(float(latest_reading.grid_import_kwh - latest_reading.grid_export_kwh), 2)
            is_cycle_net_exporter = net_units <= 0

    # Card 5: Net Energy Balance (IP - EP directly from latest meter reading)
    net_export = None
    is_net_exporter = False
    if latest_reading and latest_reading.grid_import_kwh is not None and latest_reading.grid_export_kwh is not None:
        net_export = round(float(latest_reading.grid_import_kwh - latest_reading.grid_export_kwh), 2)
        is_net_exporter = net_export <= 0

    # Period statistics (using all recorded intervals, including across skipped days)
    period_total = round(sum(stat_daily_values), 1) if stat_daily_values else 0.0
    period_avg = round(period_total / len(stat_daily_values), 2) if stat_daily_values else 0.0
    period_max = round(max(stat_daily_values), 1) if stat_daily_values else 0.0

    period_consumption_total = round(sum(stat_consumption_values), 1) if stat_consumption_values else 0.0

    return render(
        request,
        "core/dashboard.html",
        {
            "latest_reading": latest_reading,
            "latest_delta": latest_delta,
            "recent_readings": recent_readings,
            "solar_profile": solar_profile,
            "capacity_kw": capacity_kw,
            "capacity_utilization": capacity_utilization,
            "net_export": net_export,
            "net_units": net_units,
            "is_net_exporter": is_net_exporter,
            "is_cycle_net_exporter": is_cycle_net_exporter,
            "period": period,
            "selected_year": selected_year,
            "selected_month": selected_month,
            "period_total": period_total,
            "period_avg": period_avg,
            "period_max": period_max,
            "period_consumption_total": period_consumption_total,
            "years_asc": sorted(years),
            "months": [
                (1, "January"), (2, "February"), (3, "March"),
                (4, "April"), (5, "May"), (6, "June"),
                (7, "July"), (8, "August"), (9, "September"),
                (10, "October"), (11, "November"), (12, "December"),
            ],
            "chart_labels": chart_labels,
            "daily_values": daily_values,
            "estimated_values": estimated_values,
            "consumption_values": consumption_values,
            "is_estimated_flags": is_estimated_flags,
            "chart_title": chart_title,
            "selected_month_name": selected_month_name,
            "x_axis_title": x_axis_title,
        },
    )


@_solar_owner_required
def add_reading(request):
    if request.method == "POST":
        form = EnergyReadingForm(request.POST)
        if form.is_valid():
            reading = form.save(commit=False)
            reading.user = request.user
            reading.save()
            return redirect("core:dashboard")
    else:
        form = EnergyReadingForm()

    return render(request, "core/reading_form.html", {"form": form, "is_edit": False})


@_solar_owner_required
def edit_reading(request, reading_id):
    reading = get_object_or_404(EnergyReading, id=reading_id, user=request.user)

    if request.method == "POST":
        form = EnergyReadingForm(request.POST, instance=reading)
        if form.is_valid():
            form.save()
            return redirect("core:dashboard")
    else:
        form = EnergyReadingForm(instance=reading)

    return render(
        request,
        "core/reading_form.html",
        {"form": form, "is_edit": True, "reading": reading},
    )

@_solar_owner_required
def profile(request):
    solar_profile, _ = SolarProfile.objects.get_or_create(user=request.user)

    if request.method == "POST":
        form = SolarProfileForm(request.POST, instance=solar_profile)
        if form.is_valid():
            form.save()
            return redirect("core:profile")
    else:
        form = SolarProfileForm(instance=solar_profile)

    rent_entries = RentEntry.objects.filter(user=request.user)
    return render(
        request,
        "core/profile.html",
        {
            "form": form,
            "plant": solar_profile,
            "rent_count": rent_entries.count(),
            "latest_rent": rent_entries.first(),
        },
    )


def _parse_float_param(request, key, default):
    """Read a non-negative float query/form parameter, preserving 0 values and falling back cleanly."""
    raw = request.GET.get(key)
    if raw is None or raw == "":
        raw = request.POST.get(key)
    if raw is None or raw == "":
        return default
    try:
        return max(0.0, float(raw))
    except (TypeError, ValueError):
        return default


@_solar_owner_required
def billing_dashboard(request):
    solar_profile, _ = SolarProfile.objects.get_or_create(user=request.user)
    readings = list(EnergyReading.objects.filter(user=request.user).order_by("reading_date", "id"))

    start_reading = None
    end_reading = None

    start_id = request.GET.get("start_id") or request.POST.get("start_id")
    end_id = request.GET.get("end_id") or request.POST.get("end_id")

    if start_id:
        try:
            start_reading = EnergyReading.objects.get(id=int(start_id), user=request.user)
        except (EnergyReading.DoesNotExist, ValueError):
            start_reading = None

    if end_id:
        try:
            end_reading = EnergyReading.objects.get(id=int(end_id), user=request.user)
        except (EnergyReading.DoesNotExist, ValueError):
            end_reading = None

    if not end_reading and readings:
        end_reading = readings[-1]

    if not start_reading and readings:
        # Priority for Previous Reading: End reading/date of the last generated bill
        last_bill = ElectricityBill.objects.filter(user=request.user).order_by("-end_date", "-id").first()
        if (
            last_bill
            and last_bill.end_reading
            and end_reading
            and last_bill.end_reading.reading_date < end_reading.reading_date
        ):
            start_reading = last_bill.end_reading
        elif end_reading and len(readings) >= 2:
            # Fallback: Try to pick a reading roughly 50 to 75 days prior (Torrent 2-month cycle)
            ideal_target_date = end_reading.reading_date - timedelta(days=60)
            earlier_readings = [r for r in readings if r.reading_date < end_reading.reading_date]
            if earlier_readings:
                closest_prev = min(earlier_readings, key=lambda r: abs((r.reading_date - ideal_target_date).days))
                start_reading = closest_prev
            else:
                start_reading = readings[0]
        else:
            start_reading = readings[0]

    # Rates and charges
    fixed_charge = _parse_float_param(request, "fixed_charge", 50.0)
    prev_dues = _parse_float_param(request, "prev_dues", 0.0)
    base_fpppa_rate = _parse_float_param(request, "base_fpppa_rate", 3.72)
    fpppa_percentage_rate = _parse_float_param(request, "fpppa_percentage_rate", 8.0)
    buyback_rate = float(solar_profile.solar_buyback_rate or 2.25)

    bill_data = None
    if start_reading and end_reading and start_reading.reading_date <= end_reading.reading_date:
        bill_data = compute_torrent_bill(
            start_reading=start_reading,
            end_reading=end_reading,
            fixed_charge=fixed_charge,
            buyback_rate=buyback_rate,
            previous_dues=prev_dues,
            base_fpppa_rate=base_fpppa_rate,
            fpppa_percentage_rate=fpppa_percentage_rate,
        )

    # Save Bill on POST
    if request.method == "POST" and "save_bill" in request.POST and bill_data:
        bill_no = f"TP-{bill_data['end_date'].strftime('%Y%m')}-{uuid.uuid4().hex[:5].upper()}"
        bill = ElectricityBill.objects.create(
            user=request.user,
            bill_number=bill_no,
            start_reading=start_reading,
            end_reading=end_reading,
            start_date=bill_data["start_date"],
            end_date=bill_data["end_date"],
            billing_days=bill_data["billing_days"],
            import_start=bill_data["import_start"],
            import_end=bill_data["import_end"],
            import_units=bill_data["import_units"],
            export_start=bill_data["export_start"],
            export_end=bill_data["export_end"],
            export_units=bill_data["export_units"],
            solar_start=bill_data["solar_start"],
            solar_end=bill_data["solar_end"],
            solar_generated=bill_data["solar_generated"],
            net_units=bill_data["net_units"],
            billed_units=bill_data["billed_units"],
            surplus_units=bill_data["surplus_units"],
            energy_charges=bill_data["energy_charges"],
            fixed_charges=bill_data["fixed_charges"],
            base_fpppa_rate=bill_data["base_fpppa_rate"],
            base_fpppa=bill_data["base_fpppa"],
            fpppa_percentage_rate=bill_data["fpppa_percentage_rate"],
            fpppa_percentage_charge=bill_data["fpppa_percentage_charge"],
            total_without_duty=bill_data["total_without_duty"],
            govt_duty=bill_data["govt_duty"],
            total_with_duty=bill_data["total_with_duty"],
            previous_dues=bill_data["previous_dues"],
            solar_credit=bill_data["solar_credit"],
            final_bill_amount=bill_data["final_bill_amount"],
            carried_forward_credit=bill_data["carried_forward_credit"],
        )
        return redirect("core:bill-invoice", bill_id=bill.id)

    past_bills = ElectricityBill.objects.filter(user=request.user).order_by("-end_date", "-id")

    return render(
        request,
        "core/bill_generator.html",
        {
            "solar_profile": solar_profile,
            "readings": list(reversed(readings)),
            "start_reading": start_reading,
            "end_reading": end_reading,
            "fixed_charge": fixed_charge,
            "prev_dues": prev_dues,
            "base_fpppa_rate": base_fpppa_rate,
            "fpppa_percentage_rate": fpppa_percentage_rate,
            "bill_data": bill_data,
            "past_bills": past_bills,
        },
    )


@_solar_owner_required
def bill_invoice(request, bill_id):
    bill = get_object_or_404(ElectricityBill, id=bill_id, user=request.user)
    solar_profile, _ = SolarProfile.objects.get_or_create(user=request.user)

    bill_data = compute_torrent_bill(
        start_reading=bill.start_reading,
        end_reading=bill.end_reading,
        fixed_charge=float(bill.fixed_charges),
        buyback_rate=float(solar_profile.solar_buyback_rate or 2.25),
        previous_dues=float(bill.previous_dues),
        base_fpppa_rate=float(bill.base_fpppa_rate),
        fpppa_percentage_rate=float(bill.fpppa_percentage_rate),
    )

    return render(
        request,
        "core/bill_invoice.html",
        {
            "bill": bill,
            "solar_profile": solar_profile,
            "bill_data": bill_data,
        },
    )


@_solar_owner_required
def delete_bill(request, bill_id):
    if request.method == "POST":
        bill = get_object_or_404(ElectricityBill, id=bill_id, user=request.user)
        bill_no = bill.bill_number
        bill.delete()
        messages.success(request, f"Bill {bill_no} has been deleted successfully.")
    return redirect("core:billing-dashboard")


@login_required
def rent_sheet(request):
    """Professional home rent & sub-meter electricity sheet view (editable for owner, view-only for tenants)."""
    viewer_profile = _get_rent_viewer_profile(request.user)
    is_read_only = viewer_profile is not None

    if is_read_only:
        if request.method == "POST":
            return HttpResponseForbidden("Read-only access: tenants cannot modify rent entries.")
        owner_user = viewer_profile.rent_owner
        form = None
        all_entries = RentEntry.objects.filter(user=owner_user) if owner_user else RentEntry.objects.none()
        viewer_tenant_filter = viewer_profile.rent_tenant_filter.strip()
        if viewer_tenant_filter:
            all_entries = all_entries.filter(paid_from__iexact=viewer_tenant_filter)
        rent_viewers = []
    else:
        owner_user = request.user
        viewer_tenant_filter = ""
        if request.method == "POST":
            form = RentEntryForm(request.POST)
            if form.is_valid():
                entry = form.save(commit=False)
                entry.user = request.user
                entry.save()
                messages.success(
                    request,
                    f"Rent entry for {entry.month_short_name} {entry.rent_year} added successfully.",
                )
                return redirect("core:rent-sheet")
        else:
            latest = RentEntry.objects.filter(user=request.user).first()
            next_month = ((latest.rent_month % 12) + 1) if latest else timezone.localdate().month
            next_year = (
                latest.rent_year + (1 if latest.rent_month == 12 else 0)
                if latest
                else timezone.localdate().year
            )
            form = RentEntryForm(initial={
                "rent_month": next_month,
                "rent_year": next_year,
                "rent_amount": latest.rent_amount if latest else 6100,
                "unit_price": latest.unit_price if (latest and latest.unit_price is not None) else 8,
                "paid_from": latest.paid_from if latest else "",
                "paid_to": latest.paid_to if latest else request.user.username,
                "payment_mode": "online",
            })

        all_entries = RentEntry.objects.filter(user=request.user)
        rent_viewers = list(
            SolarProfile.objects.select_related("user")
            .filter(is_rent_viewer=True, rent_owner=request.user)
            .order_by("user__username")
        )

    years = sorted({e.rent_year for e in all_entries} | {timezone.localdate().year}, reverse=True)
    tenants = sorted({e.paid_from.strip() for e in all_entries if e.paid_from.strip()})

    selected_year = request.GET.get("year", "all")
    selected_tenant = request.GET.get("tenant", "all")
    selected_mode = request.GET.get("mode", "all")

    entries_qs = all_entries
    if selected_year != "all":
        try:
            entries_qs = entries_qs.filter(rent_year=int(selected_year))
        except ValueError:
            selected_year = "all"

    if not viewer_tenant_filter and selected_tenant != "all":
        entries_qs = entries_qs.filter(paid_from__iexact=selected_tenant)

    if selected_mode != "all":
        entries_qs = entries_qs.filter(payment_mode=selected_mode)

    # Chronological order (like a sheet: Feb -> Nov, or filtered)
    entries = list(entries_qs.order_by("rent_year", "rent_month", "id"))

    total_rent = round(sum(float(e.rent_amount) for e in entries), 2)
    total_units = round(sum(float(e.units or 0) for e in entries), 2)
    total_electricity = round(sum(e.electricity_charge for e in entries), 2)
    total_collected = round(sum(float(e.total_amount) for e in entries), 2)
    online_count = sum(1 for e in entries if e.payment_mode == "online")
    offline_count = sum(1 for e in entries if e.payment_mode == "offline")
    owner_profile = SolarProfile.objects.filter(user=owner_user).first() if owner_user else None
    security_deposit = owner_profile.rent_security_deposit if owner_profile else 10000

    return render(
        request,
        "core/rent_sheet.html",
        {
            "entries": entries,
            "form": form,
            "is_read_only": is_read_only,
            "viewer_tenant_filter": viewer_tenant_filter,
            "rent_viewers": rent_viewers,
            "security_deposit": security_deposit,
            "years": years,
            "tenants": tenants,
            "selected_year": selected_year,
            "selected_tenant": selected_tenant,
            "selected_mode": selected_mode,
            "total_rent": total_rent,
            "total_units": total_units,
            "total_electricity": total_electricity,
            "total_collected": total_collected,
            "online_count": online_count,
            "offline_count": offline_count,
            "open_modal": (not is_read_only) and request.method == "POST" and not form.is_valid(),
        },
    )


@login_required
def edit_rent_entry(request, entry_id):
    """Update an existing RentEntry belonging to the logged-in owner."""
    if _get_rent_viewer_profile(request.user) is not None:
        return HttpResponseForbidden("Read-only access.")
    entry = get_object_or_404(RentEntry, id=entry_id, user=request.user)
    if request.method == "POST":
        form = RentEntryForm(request.POST, instance=entry)
        if form.is_valid():
            form.save()
            messages.success(
                request,
                f"Rent entry for {entry.month_short_name} {entry.rent_year} updated.",
            )
            return redirect("core:rent-sheet")
    return redirect("core:rent-sheet")


@login_required
def delete_rent_entry(request, entry_id):
    """Delete an existing RentEntry belonging to the logged-in owner."""
    if _get_rent_viewer_profile(request.user) is not None:
        return HttpResponseForbidden("Read-only access.")
    if request.method == "POST":
        entry = get_object_or_404(RentEntry, id=entry_id, user=request.user)
        label = f"{entry.month_short_name} {entry.rent_year}"
        entry.delete()
        messages.success(request, f"Rent entry ({label}) removed.")
    return redirect("core:rent-sheet")


@login_required
def create_rent_viewer(request):
    """Create a read-only tenant login linked to the owner's rent sheet."""
    if _get_rent_viewer_profile(request.user) is not None:
        return HttpResponseForbidden("Read-only access.")
    if request.method == "POST":
        username = (request.POST.get("username") or "").strip()
        password = request.POST.get("password") or ""
        tenant_filter = (request.POST.get("tenant_filter") or "").strip()

        if not username or len(password) < 4:
            messages.error(request, "Please enter a username and a password (min 4 characters).")
        elif User.objects.filter(username__iexact=username).exists():
            messages.error(request, f"Username '{username}' is already taken. Choose another one.")
        else:
            viewer_user = User.objects.create_user(username=username, password=password)
            SolarProfile.objects.create(
                user=viewer_user,
                system_name="Rent Viewer",
                is_rent_viewer=True,
                rent_owner=request.user,
                rent_tenant_filter=tenant_filter,
            )
            messages.success(
                request,
                f"View-only tenant login '{username}' created! They will only see the Rent Sheet.",
            )
    return redirect("core:rent-sheet")


@login_required
def delete_rent_viewer(request, viewer_id):
    """Revoke and delete a read-only tenant viewer login."""
    if _get_rent_viewer_profile(request.user) is not None:
        return HttpResponseForbidden("Read-only access.")
    if request.method == "POST":
        viewer_profile = get_object_or_404(
            SolarProfile,
            id=viewer_id,
            is_rent_viewer=True,
            rent_owner=request.user,
        )
        uname = viewer_profile.user.username
        viewer_profile.user.delete()
        messages.success(request, f"Tenant login '{uname}' removed.")
    return redirect("core:rent-sheet")


@login_required
def update_rent_deposit(request):
    """Update the refundable security deposit amount shown on the owner's rent sheet."""
    if _get_rent_viewer_profile(request.user) is not None:
        return HttpResponseForbidden("Read-only access.")
    if request.method == "POST":
        raw = request.POST.get("rent_security_deposit", "")
        try:
            amount = round(max(0.0, float(raw)), 2)
        except (TypeError, ValueError):
            messages.error(request, "Please enter a valid deposit amount.")
            return redirect("core:rent-sheet")

        solar_profile, _ = SolarProfile.objects.get_or_create(user=request.user)
        solar_profile.rent_security_deposit = amount
        solar_profile.save(update_fields=["rent_security_deposit"])
        messages.success(request, f"Security deposit updated to Rs {amount:g}.")
    return redirect("core:rent-sheet")


def page_not_found(request, exception=None):
    """
    Custom 404 Page Not Found view with solar hero background.
    Invoked automatically by Django on HTTP 404 or directly via /404/ preview.
    """
    is_auth = False
    if hasattr(request, "user") and request.user.is_authenticated:
        is_auth = True

    return render(
        request,
        "404.html",
        {
            "is_auth": is_auth,
            "path": getattr(request, "path", "/unknown-url"),
        },
        status=404,
    )

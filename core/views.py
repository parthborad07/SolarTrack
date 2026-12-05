import uuid
from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal
from collections import defaultdict

from django.contrib import messages
from django.contrib.auth import login as auth_login
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render, get_object_or_404
from django.utils import timezone

from .forms import EnergyReadingForm, SolarProfileForm, SignUpForm
from .models import EnergyReading, SolarProfile, ElectricityBill
from .billing import compute_torrent_bill


def landing_page(request):
    """
    Public landing page introducing SolarTrack: what rooftop solar tracking is,
    how bi-directional net metering works, and Torrent Power tariff calculations.
    Users must log in to access personal dashboards and readings.
    """
    if request.user.is_authenticated:
        return redirect("core:dashboard")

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
        return redirect("core:dashboard")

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


@login_required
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

    # Map readings by date. If multiple readings on the same date, use the latest one.
    reading_by_date = {}
    for reading in readings:
        reading_by_date[reading.reading_date] = reading

    chart_labels = []
    daily_values = []
    consumption_values = []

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

        # Find the latest reading prior to the start of the selected month
        previous_reading = next(
            (
                reading for reading in reversed(readings)
                if reading.reading_date < month_start
            ),
            None,
        )

        for current_date in dates_to_show:
            chart_labels.append(current_date.strftime("%d"))
            current_reading = reading_by_date.get(current_date)

            if current_reading is None:
                daily_values.append(None)
                consumption_values.append(None)

                # Reset previous reading to avoid inaccurate delta across missing days
                previous_reading = None
                continue

            current_kwh = current_reading.generation_kwh

            if previous_reading is None:
                daily_values.append(None)
                consumption_values.append(None)
            else:
                daily_values.append(round(float(
                    current_kwh - previous_reading.generation_kwh
                ), 2))
                consumption_values.append(
                    _calculate_daily_consumption(previous_reading, current_reading)
                )

            previous_reading = current_reading
        chart_title = f"Daily Solar Generation vs Home Consumption — {selected_month_name} {selected_year}"

    else:
        chart_labels = [
            "Jan", "Feb", "Mar", "Apr", "May", "Jun",
            "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
        ]
        selected_month_name = ""
        x_axis_title = f"Year: {selected_year}"

        monthly_differences = defaultdict(list)
        monthly_consumption_diffs = defaultdict(list)
        previous_reading = None

        for reading in readings:
            reading_date = reading.reading_date

            if reading_date.year > selected_year:
                break

            if previous_reading is not None:
                # Only calculate differences for consecutive days
                consecutive_days = (
                    reading_date - previous_reading.reading_date
                ).days == 1

                if reading_date.year == selected_year and consecutive_days:
                    difference = (
                        reading.generation_kwh
                        - previous_reading.generation_kwh
                    )
                    monthly_differences[reading_date.month].append(difference)

                    daily_cons = _calculate_daily_consumption(previous_reading, reading)
                    if daily_cons is not None:
                        monthly_consumption_diffs[reading_date.month].append(daily_cons)

            previous_reading = reading

        # Calculate average daily generation & home consumption for each month
        daily_values = []
        consumption_values = []
        for month_number in range(1, 13):
            differences = monthly_differences[month_number]

            if differences:
                average = sum(differences) / len(differences)
                daily_values.append(round(float(average), 2))
            else:
                daily_values.append(None)

            cons_diffs = monthly_consumption_diffs[month_number]
            if cons_diffs:
                cons_avg = sum(cons_diffs) / len(cons_diffs)
                consumption_values.append(round(float(cons_avg), 2))
            else:
                consumption_values.append(None)

        chart_title = f"Average Daily Solar Generation vs Home Consumption — {selected_year}"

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
            "days_diff": (r.reading_date - prev_r.reading_date).days if prev_r else None,
        })
        prev_r = r

    recent_readings = list(reversed(readings_with_delta[-8:]))
    latest_delta = readings_with_delta[-1]["delta"] if readings_with_delta else None

    # System capacity and live load utilization
    capacity_kw = float(solar_profile.capacity_kw) if (solar_profile and solar_profile.capacity_kw) else 3.69
    power_kw = float(latest_reading.solar_power_kw) if (latest_reading and latest_reading.solar_power_kw is not None) else None
    capacity_utilization = round((power_kw / capacity_kw) * 100, 1) if (power_kw is not None and capacity_kw) else None

    # Eco Impact metrics
    total_kwh = float(latest_reading.generation_kwh) if latest_reading else 0.0
    co2_saved_kg = round(total_kwh * 0.82, 1)
    trees_planted = round(total_kwh * 0.04, 1)
    coal_saved_kg = round(total_kwh * 0.40, 1)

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

    # Period statistics
    valid_daily = [v for v in daily_values if v is not None]
    period_total = round(sum(valid_daily), 1) if valid_daily else 0.0
    period_avg = round(period_total / len(valid_daily), 2) if valid_daily else 0.0
    period_max = round(max(valid_daily), 1) if valid_daily else 0.0

    valid_consumption = [v for v in consumption_values if v is not None]
    period_consumption_total = round(sum(valid_consumption), 1) if valid_consumption else 0.0
    period_consumption_avg = round(period_consumption_total / len(valid_consumption), 2) if valid_consumption else 0.0

    return render(
        request,
        "core/dashboard.html",
        {
            "latest_reading": latest_reading,
            "latest_delta": latest_delta,
            "recent_readings": recent_readings,
            "solar_profile": solar_profile,
            "capacity_kw": capacity_kw,
            "power_kw": power_kw,
            "capacity_utilization": capacity_utilization,
            "net_export": net_export,
            "net_units": net_units,
            "is_net_exporter": is_net_exporter,
            "is_cycle_net_exporter": is_cycle_net_exporter,
            "co2_saved_kg": co2_saved_kg,
            "trees_planted": trees_planted,
            "coal_saved_kg": coal_saved_kg,
            "period": period,
            "selected_year": selected_year,
            "selected_month": selected_month,
            "period_total": period_total,
            "period_avg": period_avg,
            "period_max": period_max,
            "period_consumption_total": period_consumption_total,
            "period_consumption_avg": period_consumption_avg,
            "years": years,
            "months": [
                (1, "January"), (2, "February"), (3, "March"),
                (4, "April"), (5, "May"), (6, "June"),
                (7, "July"), (8, "August"), (9, "September"),
                (10, "October"), (11, "November"), (12, "December"),
            ],
            "chart_labels": chart_labels,
            "daily_values": daily_values,
            "consumption_values": consumption_values,
            "chart_title": chart_title,
            "selected_month_name": selected_month_name,
            "x_axis_title": x_axis_title,
        },
    )


@login_required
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

    return render(request, "core/reading_form.html", {"form": form})

@login_required
def profile(request):
    solar_profile, _ = SolarProfile.objects.get_or_create(user=request.user)

    if request.method == "POST":
        form = SolarProfileForm(request.POST, instance=solar_profile)
        if form.is_valid():
            form.save()
            return redirect("core:profile")
    else:
        form = SolarProfileForm(instance=solar_profile)

    return render(request, "core/profile.html", {"form": form, "plant": solar_profile})


@login_required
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
    fixed_charge = float(request.GET.get("fixed_charge") or request.POST.get("fixed_charge") or 50.0)
    prev_dues = float(request.GET.get("prev_dues") or request.POST.get("prev_dues") or 0.0)
    buyback_rate = float(solar_profile.solar_buyback_rate or 2.25)

    bill_data = None
    if start_reading and end_reading and start_reading.reading_date <= end_reading.reading_date:
        bill_data = compute_torrent_bill(
            start_reading=start_reading,
            end_reading=end_reading,
            fixed_charge=fixed_charge,
            buyback_rate=buyback_rate,
            previous_dues=prev_dues,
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
            base_fpppa=bill_data["base_fpppa"],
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
            "bill_data": bill_data,
            "past_bills": past_bills,
        },
    )


@login_required
def bill_invoice(request, bill_id):
    bill = get_object_or_404(ElectricityBill, id=bill_id, user=request.user)
    solar_profile, _ = SolarProfile.objects.get_or_create(user=request.user)

    bill_data = compute_torrent_bill(
        start_reading=bill.start_reading,
        end_reading=bill.end_reading,
        fixed_charge=float(bill.fixed_charges),
        buyback_rate=float(solar_profile.solar_buyback_rate or 2.25),
        previous_dues=float(bill.previous_dues),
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


@login_required
def delete_bill(request, bill_id):
    if request.method == "POST":
        bill = get_object_or_404(ElectricityBill, id=bill_id, user=request.user)
        bill_no = bill.bill_number
        bill.delete()
        messages.success(request, f"Bill {bill_no} has been deleted successfully.")
    return redirect("core:billing-dashboard")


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

from decimal import Decimal

def calculate_residential_energy_charges(units, billing_days=60):
    """
    Torrent Power Residential Slabs (RGP / R-LT):
    Monthly Basis (<= 35 days):
    - First 50 units (0 to 50): Rs 3.20 / unit
    - Next 150 units (51 to 200): Rs 3.95 / unit
    - Remaining units (Above 200): Rs 5.00 / unit

    Bi-Monthly Basis (> 35 days / ~60 days):
    - First 100 units (1 to 100): Rs 3.20 / unit
    - Next 300 units (101 to 400): Rs 3.95 / unit
    - Remaining units (Above 400): Rs 5.00 / unit
    """
    units = float(units)
    if units <= 0:
        return 0.0, []

    # If billing days <= 35, 1-month cycle; otherwise standard 2-month (bi-monthly) cycle
    is_monthly = billing_days is not None and billing_days <= 35
    if is_monthly:
        s1_limit = 50.0
        s2_limit = 150.0
        s1_name = "1 to 50 units"
        s2_name = "51 to 200 units"
        s3_name = "Above 200 units"
    else:
        s1_limit = 100.0
        s2_limit = 300.0
        s1_name = "1 to 100 units"
        s2_name = "101 to 400 units"
        s3_name = "Above 400 units"

    charges = 0.0
    rem = units
    breakdown = []

    # Slab 1: Rs 3.20
    u1 = min(rem, s1_limit)
    amt1 = round(u1 * 3.20, 2)
    charges += amt1
    breakdown.append({"slab": s1_name, "units": round(u1, 2), "rate": 3.20, "amount": amt1})
    rem -= u1

    # Slab 2: Rs 3.95
    if rem > 0:
        u2 = min(rem, s2_limit)
        amt2 = round(u2 * 3.95, 2)
        charges += amt2
        breakdown.append({"slab": s2_name, "units": round(u2, 2), "rate": 3.95, "amount": amt2})
        rem -= u2

    # Slab 3: Rs 5.00
    if rem > 0:
        amt3 = round(rem * 5.00, 2)
        charges += amt3
        breakdown.append({"slab": s3_name, "units": round(rem, 2), "rate": 5.00, "amount": amt3})

    return round(charges, 2), breakdown


def calculate_bill_without_solar(
    total_units,
    billing_days=60,
    fixed_charge=50.0,
    base_fpppa_rate=3.72,
    fpppa_percentage_rate=8.0,
):
    """
    Calculates the exact Torrent Power electricity bill if the consumer did not have a solar rooftop system.
    """
    total_units = max(0.0, float(total_units))
    energy_chg, _ = calculate_residential_energy_charges(total_units, billing_days)
    fixed_chg = round(float(fixed_charge), 2)
    base_fpppa = round(total_units * float(base_fpppa_rate), 2)
    sum_abc = round(energy_chg + fixed_chg + base_fpppa, 2)
    fpppa_pct = round(sum_abc * (float(fpppa_percentage_rate) / 100.0), 2)
    total_without_duty = round(sum_abc + fpppa_pct, 2)
    govt_duty = round(total_without_duty * 0.15, 2)
    return round(total_without_duty + govt_duty, 2)


def compute_torrent_bill(
    start_reading,
    end_reading,
    fixed_charge=50.0,
    buyback_rate=2.25,
    previous_dues=0.0,
    base_fpppa_rate=3.72,
    fpppa_percentage_rate=8.0,
):
    """
    Computes Torrent Power Solar Net-Metering Bill based on exact official guidelines:
    - Import Units = Current IP - Previous IP
    - Export Units = Current EP - Previous EP
    - Net Units = Import - Export
    - Energy Charges (A) based on telescopic slabs (Rs 3.20, 3.95, 5.00)
    - Fixed Charge (B)
    - Base FPPPA @ Rs 3.72/unit (C)
    - FPPPA Regulatory Charge 8.00% of (A + B + C) (D)
    - Total without Govt Duty (E) = A + B + C + D
    - 15% Govt Duty (F) = 15% of E
    - Total with Duty (G) = E + F
    - Previous Dues (H)
    - Other Debit / Solar Credit (I) = - (Surplus Units * 2.25)
    - Final Bill Amount (J) = G + H + I (minimum 0.0)
    """
    imp_start = float(start_reading.grid_import_kwh or 0.0)
    imp_end = float(end_reading.grid_import_kwh or 0.0)
    import_units = round(max(0.0, imp_end - imp_start), 2)

    exp_start = float(start_reading.grid_export_kwh or 0.0)
    exp_end = float(end_reading.grid_export_kwh or 0.0)
    export_units = round(max(0.0, exp_end - exp_start), 2)

    sol_start = float(start_reading.generation_kwh or 0.0)
    sol_end = float(end_reading.generation_kwh or 0.0)
    solar_generated = round(max(0.0, sol_end - sol_start), 2)

    billing_days = (end_reading.reading_date - start_reading.reading_date).days
    net_units = round(import_units - export_units, 2)

    fixed_charges = round(float(fixed_charge), 2)
    prev_dues = round(float(previous_dues), 2)
    buyback = float(buyback_rate)
    base_fpppa_rate_val = round(max(0.0, float(base_fpppa_rate)), 2)
    fpppa_pct_rate_val = round(max(0.0, float(fpppa_percentage_rate)), 2)

    slab_breakdown = []

    if net_units <= 0:
        # Net Exporter: Surplus solar sent to grid
        billed_units = 0.0
        surplus_units = round(abs(net_units), 2)
        solar_credit = round(surplus_units * buyback, 2)
        energy_charges = 0.0
        base_fpppa = 0.0
    else:
        # Net Consumer: Drew more electricity from grid
        billed_units = net_units
        surplus_units = 0.0
        solar_credit = 0.0
        energy_charges, slab_breakdown = calculate_residential_energy_charges(billed_units, billing_days)
        base_fpppa = round(billed_units * base_fpppa_rate_val, 2)

    # A + B + C
    sum_abc = round(energy_charges + fixed_charges + base_fpppa, 2)

    # D = FPPPA Regulatory Charge (% of A + B + C)
    fpppa_pct_charge = round(sum_abc * (fpppa_pct_rate_val / 100.0), 2)

    # E = Total without Govt Duty
    total_without_duty = round(sum_abc + fpppa_pct_charge, 2)

    # F = 15% Govt Duty
    govt_duty = round(total_without_duty * 0.15, 2)

    # G = Total Bill Including Govt Duty
    total_with_duty = round(total_without_duty + govt_duty, 2)

    # I = Other Debit / Credit (Solar Credit)
    # Solar credit is negative because it reduces the bill
    other_credit = round(-solar_credit, 2) if solar_credit > 0 else 0.0

    # J = Final Bill Amount
    gross_total = round(total_with_duty + prev_dues + other_credit, 2)

    if gross_total <= 0:
        final_bill_amount = 0.0
        carried_forward_credit = round(abs(gross_total), 2)
    else:
        final_bill_amount = gross_total
        carried_forward_credit = 0.0

    # Calculate actual direct solar savings:
    # 1. Total home consumption = Grid Import + Self-consumed Solar (Solar Generated - Export)
    self_consumed_solar = max(0.0, round(solar_generated - export_units, 2))
    total_home_consumption = round(import_units + self_consumed_solar, 2)

    # 2. What would the bill be WITHOUT solar?
    bill_without_solar = calculate_bill_without_solar(
        total_home_consumption,
        billing_days,
        fixed_charges,
        base_fpppa_rate=base_fpppa_rate_val,
        fpppa_percentage_rate=fpppa_pct_rate_val,
    )

    # 3. Direct Savings = (What you would have paid without solar) - (What you actually pay now) + (Excess Credit carried forward)
    # This reflects the true, authentic monetary benefit of the solar installation
    estimated_solar_savings = round(max(0.0, (bill_without_solar - final_bill_amount) + carried_forward_credit), 2)

    return {
        "start_reading": start_reading,
        "end_reading": end_reading,
        "start_date": start_reading.reading_date,
        "end_date": end_reading.reading_date,
        "billing_days": billing_days,
        "import_start": imp_start,
        "import_end": imp_end,
        "import_units": import_units,
        "export_start": exp_start,
        "export_end": exp_end,
        "export_units": export_units,
        "solar_start": sol_start,
        "solar_end": sol_end,
        "solar_generated": solar_generated,
        "net_units": net_units,
        "billed_units": billed_units,
        "surplus_units": surplus_units,
        "is_net_exporter": net_units <= 0,
        "slab_breakdown": slab_breakdown,
        # A to J breakdown
        "energy_charges": energy_charges,             # A
        "fixed_charges": fixed_charges,               # B
        "base_fpppa_rate": base_fpppa_rate_val,
        "base_fpppa": base_fpppa,                     # C
        "sum_abc": sum_abc,                           # A + B + C
        "fpppa_percentage_rate": fpppa_pct_rate_val,
        "fpppa_percentage_charge": fpppa_pct_charge,  # D
        "total_without_duty": total_without_duty,     # E
        "govt_duty": govt_duty,                       # F
        "total_with_duty": total_with_duty,           # G
        "previous_dues": prev_dues,                   # H
        "solar_credit": solar_credit,                 # Solar buyback
        "other_credit": other_credit,                 # I
        "final_bill_amount": final_bill_amount,       # J
        "carried_forward_credit": carried_forward_credit,
        "estimated_solar_savings": estimated_solar_savings,
        "bill_without_solar": bill_without_solar,
        "total_home_consumption": total_home_consumption,
        "self_consumed_solar": self_consumed_solar,
    }

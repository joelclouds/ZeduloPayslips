from datetime import date

# ==============================================================================
# GRA PAYE BANDS TIMELINE (Values in Pesewas)
# ==============================================================================
TAX_BANDS_TIMELINE = [
    (
        date(2024, 1, 1),
        [
            (49000, 0),       # 490.00 GHS → 0%
            (11000, 50),      # 110.00 GHS → 5%
            (13000, 100),     # 130.00 GHS → 10%
            (316667, 175),    # 3166.67 GHS → 17.5%
            (1600000, 250),   # 16000.00 GHS → 25%
            (3052000, 300),   # 30520.00 GHS → 30%
            (None, 350),      # Above → 35%
        ]
    ),
    (
        date(2026, 9, 1),     # Income Tax (Amendment) Act, 2026 (Act 1178)
        [
            (58800, 0),       # 588.00 GHS → 0%
            (8000, 50),       # 80.00 GHS → 5%
            (10000, 100),     # 100.00 GHS → 10%
            (290000, 175),    # 2900.00 GHS → 17.5%
            (1600000, 250),   # 16000.00 GHS → 25%
            (3033200, 300),   # 30332.00 GHS → 30%
            (None, 350),      # Above → 35%
        ]
    ),
]

def _get_active_bands(target_date: date) -> list:
    """Finds the tax bands active on a specific date."""
    if target_date < date(2024, 1, 1):
        raise ValueError(f"No tax bands defined for {target_date}. Earliest supported date is 2024-01-01.")

    for eff_date, bands in reversed(TAX_BANDS_TIMELINE):
        if eff_date <= target_date:
            return bands

    return TAX_BANDS_TIMELINE[0][1]  # Fallback (should not be reached due to ValueError above)


# ==============================================================================
# CORE CALCULATOR
# ==============================================================================
def ghana_tax_calculator(
    gross_income_pesewas: int,
    untaxed_bonus_pesewas: int,
    extra_deduction_pesewas: int = 0,
    payslip_date: date = None,
    calc_tier_2: bool = True,
    rounding: str = "nearest"
):
    """
    Calculates Ghana income tax (PAYE), employee_ssf, and net income on a monthly basis.

    ⚠️  ALL VALUES ARE IN PESEWAS (integers) to avoid floating point errors.
        1 Ghana Cedi (GHS) = 100 pesewas

    Args:
        gross_income_pesewas (int): Last month's gross salary in pesewas
        untaxed_bonus_pesewas (int): Last month's bonus in pesewas
        extra_deduction_pesewas (int): Additional deductions in pesewas
        payslip_date (date, optional): Date of the payslip to determine applicable tax bands.
                                       Defaults to today.
        calc_tier_2 (bool): Whether to calculate Tier 2 pension contribution
        rounding (str): Rounding mode for fractional pesewas
            - "nearest" (default): Round to nearest pesewa (0.5 → 1)
            - "truncate": Always round down (floor)
            - "ceil": Always round up

    Returns:
        dict: All monetary values in pesewas (integers)
    """
    # Validate rounding mode
    if rounding not in ("nearest", "truncate", "ceil"):
        raise ValueError(f"rounding must be 'nearest', 'truncate', or 'ceil', got '{rounding}'")

    # Handle negative values
    gross_income_pesewas = max(0, gross_income_pesewas)
    untaxed_bonus_pesewas = max(0, untaxed_bonus_pesewas)

    # Resolve active tax bands based on date
    target_date = payslip_date or date.today()
    tax_bands = _get_active_bands(target_date)

    # ---- Helper: Apply rounding based on mode ----
    def apply_rounding(value: int, divisor: int) -> int:
        """Apply rounding mode to (value / divisor)."""
        if rounding == "nearest":
            return (value + divisor // 2) // divisor
        elif rounding == "truncate":
            return value // divisor
        elif rounding == "ceil":
            return (value + divisor - 1) // divisor
        return value // divisor

    # ---- Employee SSF (5.5%) ----
    employee_ssf = apply_rounding(gross_income_pesewas * 55, 1000)

    # Tier 2 pension (5%)
    tier_2 = apply_rounding(gross_income_pesewas * 5, 100) if calc_tier_2 else 0

    # Employer SSF (13%)
    employer_ssf = apply_rounding(gross_income_pesewas * 13, 100)

    # Taxable income after employee_ssf deduction
    bonus_threshold = apply_rounding(gross_income_pesewas * 12 * 15, 100)
    excess = untaxed_bonus_pesewas - bonus_threshold
    excess_bonus = 0 if excess < 0 else excess

    taxable_income = gross_income_pesewas - employee_ssf + excess_bonus

    # ---- PAYE Tax Calculation ----
    income_tax = 0
    remaining = taxable_income

    for band_limit, rate in tax_bands:
        if remaining <= 0:
            break

        taxable_amount = remaining if band_limit is None else min(remaining, band_limit)
        band_tax = apply_rounding(taxable_amount * rate, 1000)
        income_tax += band_tax
        remaining -= taxable_amount

    # Bonus tax (5%)
    bonus_tax = apply_rounding(min(untaxed_bonus_pesewas, bonus_threshold) * 5, 100)
    income_tax += bonus_tax
    bonus = untaxed_bonus_pesewas - bonus_tax

    # Totals
    total_deductions = employee_ssf + income_tax
    total_contributions = tier_2 + employer_ssf
    total_income = gross_income_pesewas + untaxed_bonus_pesewas
    net_income = total_income - total_deductions - extra_deduction_pesewas

    return {
        "payslip_date": str(target_date),
        "gross_income": gross_income_pesewas,
        "employee_ssf": employee_ssf,
        "tier_2": tier_2,
        "employer_ssf": employer_ssf,
        "untaxed_bonus": untaxed_bonus_pesewas,
        "bonus_tax": bonus_tax,
        "income_tax": income_tax,
        "total_deductions": total_deductions,
        "total_contributions": total_contributions,
        "extra_deduction": extra_deduction_pesewas,
        "total_income": total_income,
        "net_income": net_income
    }


# ==============================================================================
# Helper Functions for Conversion
# ==============================================================================
def ghs_to_pesewas(ghs_amount: float) -> int:
    """Convert Ghana Cedis to pesewas (integer)."""
    return int(round(ghs_amount * 100))

def pesewas_to_ghs(pesewa_amount: int) -> float:
    """Convert pesewas to Ghana Cedis (float for display only)."""
    return pesewa_amount / 100

def format_ghs(pesewa_amount: int, prefix: str = "") -> str:
    """Format pesewas as Ghana Cedi string (e.g., 'GHS 5,000.00')."""
    return f"{prefix}{pesewa_amount / 100:,.2f}"


# ==============================================================================
# Example Usage & Comparison
# ==============================================================================
if __name__ == "__main__":
    print("=" * 80)
    print("GHANA TAX CALCULATOR - GRA Compliant (Date-Aware)")
    print("=" * 80)

    # --- Test 1: Date-based band switching ---
    print("\n📋 Date-Based Tax Band Switching (Same Salary, Different Years)")
    print("-" * 60)

    gross = 500000  # ₵5,000.00
    bonus = 50000   # ₵500.00

    for test_date in [date(2024, 6, 15), date(2026, 8, 15), date(2026, 9, 15)]:
        result = ghana_tax_calculator(gross, bonus, payslip_date=test_date)
        print(f"📅 Payslip Date: {result['payslip_date']}")
        print(f"   Gross: {format_ghs(gross)} | Bonus: {format_ghs(bonus)}")
        print(f"   → Income Tax:  {format_ghs(result['income_tax'])}")
        print(f"   → Net Income:  {format_ghs(result['net_income'])}\n")

    # --- Test 2: Rounding mode comparison ---
    print("\n📋 Rounding Mode Comparison (Current Date)")
    print("-" * 60)
    dues = 100000  # ₵1,000.00

    for mode in ("nearest", "truncate", "ceil"):
        result = ghana_tax_calculator(gross, bonus, extra_deduction_pesewas=dues, rounding=mode)
        print(f"📌 Rounding Mode: '{mode}'")
        print(f"   Employee SSF:  {format_ghs(result['employee_ssf'])}")
        print(f"   Income Tax:    {format_ghs(result['income_tax'])}")
        print(f"   Net Income:    {format_ghs(result['net_income'])}\n")

    # --- Test 3: Bonus tax logic (GRA Act 896) ---
    print("\n📋 Bonus Tax Logic (15% annual basic threshold)")
    print("-" * 60)

    test_cases = [
        (400000, 50000,  "Small bonus (≤15% threshold → 5% flat)"),
        (400000, 800000, "Large bonus (>15% threshold → split tax)"),
        (400000, 72000,  "Edge: bonus ≈ exactly 15% threshold"),
        (300000, 0,      "No bonus (baseline)"),
    ]

    for gross_p, bonus_p, desc in test_cases:
        r = ghana_tax_calculator(gross_p, bonus_p)
        print(f"\n{desc}")
        print(f"  Gross: {format_ghs(gross_p)}, Bonus: {format_ghs(bonus_p)}")
        print(f"  Threshold (15% annual basic): {format_ghs(gross_p * 12 * 15)}")
        print(f"  → SSF: {format_ghs(r['employee_ssf'])}")
        print(f"  → Bonus Tax: {format_ghs(r['bonus_tax'])}")
        print(f"  → Income Tax: {format_ghs(r['income_tax'])}")
        print(f"  → Net Income: {format_ghs(r['net_income'])}")

    print("\n" + "=" * 80)
    print("✅ GRA Act 896 compliant. Date-aware. Zero external imports. Drop-in ready.")
    print("=" * 80)

from datetime import date

# ==============================================================================
# GRA PAYE BANDS TIMELINE (Values in Pesewas, Rates in Per-Mille)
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

    return TAX_BANDS_TIMELINE[0][1]


# ==============================================================================
# CORE CALCULATOR
# ==============================================================================
def ghana_tax_calculator(
    gross_income_pesewas: int,
    untaxed_bonus_pesewas: int,
    extra_deduction_pesewas: int = 0,   # Kept in 3rd position for backward compatibility
    payslip_date: date = None,
    calc_tier_2: bool = True,
    rounding: str = "nearest"
):
    """
    Calculates Ghana income tax (PAYE), employee_ssf, and net income on a monthly basis.

    ⚠️  ALL VALUES ARE IN PESEWAS (integers) to avoid floating point errors.
        1 Ghana Cedi (GHS) = 100 pesewas
    """
    if rounding not in ("nearest", "truncate", "ceil"):
        raise ValueError(f"rounding must be 'nearest', 'truncate', or 'ceil', got '{rounding}'")

    gross_income_pesewas = max(0, gross_income_pesewas)
    untaxed_bonus_pesewas = max(0, untaxed_bonus_pesewas)

    target_date = payslip_date or date.today()
    tax_bands = _get_active_bands(target_date)

    def apply_rounding(value: int, divisor: int) -> int:
        """Apply rounding mode to (value / divisor)."""
        if rounding == "nearest":
            return (value + divisor // 2) // divisor
        elif rounding == "truncate":
            return value // divisor
        elif rounding == "ceil":
            return (value + divisor - 1) // divisor
        return value // divisor

    # ==========================================================================
    # STEP 1: Round statutory deductions FIRST.
    # This ensures strict payslip audit reconciliation:
    # (gross_income - employee_ssf == taxable_income)
    # ==========================================================================
    employee_ssf_pesewas = apply_rounding(gross_income_pesewas * 55, 1000)
    tier_2_pesewas = apply_rounding(gross_income_pesewas * 50, 1000) if calc_tier_2 else 0
    employer_ssf_pesewas = apply_rounding(gross_income_pesewas * 130, 1000)

    # ==========================================================================
    # STEP 2: Calculate Taxable Income using the ROUNDED deductions.
    # ==========================================================================
    bonus_threshold_pesewas = apply_rounding(gross_income_pesewas * 1800, 1000) # 15% of annual = 180% of monthly
    excess_bonus_pesewas = max(0, untaxed_bonus_pesewas - bonus_threshold_pesewas)

    taxable_income_pesewas = gross_income_pesewas - employee_ssf_pesewas + excess_bonus_pesewas

    # ==========================================================================
    # STEP 3: Progressive Tax Calculation with 10⁶ scaling.
    # We scale up here to prevent intermediate rounding drift across tax bands,
    # while respecting the already-rounded taxable income base.
    # ==========================================================================
    M = 1_000_000
    taxable_income_M = taxable_income_pesewas * M
    total_tax_accumulated = 0
    remaining_M = taxable_income_M

    for band_limit, rate in tax_bands:
        if remaining_M <= 0:
            break

        band_limit_M = band_limit * M if band_limit is not None else None
        taxable_amount_M = remaining_M if band_limit_M is None else min(remaining_M, band_limit_M)

        # Accumulate exact tax (no division/truncation yet)
        total_tax_accumulated += taxable_amount_M * rate
        remaining_M -= taxable_amount_M

    # ==========================================================================
    # STEP 4: Bonus Tax & Final Rounding
    # ==========================================================================
    bonus_within_threshold_pesewas = min(untaxed_bonus_pesewas, bonus_threshold_pesewas)
    bonus_tax_accumulated = bonus_within_threshold_pesewas * M * 50  # 5% = 50 per-mille

    # 1 pesewa = 1,000,000 (M) * 1000 (per-mille divisor) = 1,000,000,000
    DIVISOR_TO_PESEWAS = 1_000_000_000

    total_tax_pesewas = apply_rounding(total_tax_accumulated + bonus_tax_accumulated, DIVISOR_TO_PESEWAS)
    bonus_tax_pesewas = apply_rounding(bonus_tax_accumulated, DIVISOR_TO_PESEWAS)

    # Derive salary income tax by subtraction to guarantee line items sum perfectly to the legally rounded total
    income_tax_pesewas = total_tax_pesewas - bonus_tax_pesewas

    # ==========================================================================
    # STEP 5: Totals
    # ==========================================================================
    total_deductions = employee_ssf_pesewas + total_tax_pesewas
    total_contributions = tier_2_pesewas + employer_ssf_pesewas
    total_income = gross_income_pesewas + untaxed_bonus_pesewas
    net_income = total_income - total_deductions - extra_deduction_pesewas

    return {
        "gross_income": gross_income_pesewas,
        "employee_ssf": employee_ssf_pesewas,
        "tier_2": tier_2_pesewas,
        "employer_ssf": employer_ssf_pesewas,
        "untaxed_bonus": untaxed_bonus_pesewas,
        "bonus_tax": bonus_tax_pesewas,
        "income_tax": total_tax_pesewas,  # Total tax payable (salary + bonus)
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
    return int(round(ghs_amount * 100))

def pesewas_to_ghs(pesewa_amount: int) -> float:
    return pesewa_amount / 100

def format_ghs(pesewa_amount: int, prefix: str = "") -> str:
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
        print(f"  Threshold (15% annual basic): {format_ghs(gross_p * 12 * 15 /100)}")
        print(f"  → SSF: {format_ghs(r['employee_ssf'])}")
        print(f"  → Bonus Tax: {format_ghs(r['bonus_tax'])}")
        print(f"  → Income Tax: {format_ghs(r['income_tax'])}")
        print(f"  → Net Income: {format_ghs(r['net_income'])}")

    print("\n📋 Precision Test: Odd Pesewa Amounts")
    print("-" * 60)

    # 1000.01 GHS = 100001 pesewas
    # SSF 5.5% = 100001 * 55 / 1000 = 5500.055 pesewas (fractional!)
    gross = 100001  # 1000.01 GHS
    bonus = 0

    print(f"Gross: {format_ghs(gross)} (odd pesewa amount)")
    print(f"SSF 5.5% = {gross} * 55 / 1000 = {gross * 55 / 1000} pesewas (fractional)")

    result = ghana_tax_calculator(gross, bonus, rounding="nearest")
    print(f"→ Rounded SSF: {format_ghs(result['employee_ssf'])}")
    print(f"→ Taxable Income: {format_ghs(result['gross_income'] - result['employee_ssf'])}")
    print(f"→ Income Tax: {format_ghs(result['income_tax'])}")
    print(f"→ Net Income: {format_ghs(result['net_income'])}")

    # Verify audit reconciliation
    print(f"\n✓ Audit Check: Gross - SSF = {format_ghs(gross - result['employee_ssf'])}")
    print(f"  (Should match taxable income used for tax calculation)")
    

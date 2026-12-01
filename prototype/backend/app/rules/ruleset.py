"""Rule set v1. Commercial Finance owns these values (Phase 3 adds a screen for them)."""

RULESET = {
    "version": "v1",
    "allowed_terms_years": [1, 2, 3],
    "term_tolerance_years": 0.05,
    "phasing_min_year1_share": 0.5,
    "ssp_required_models": ["Consumption", "Subscription+Overage"],
}

"""Versioned choices and supported assets. Unknown is distinct from a negative answer."""

from pathlib import Path
import json
import math

SECTORS = [
    "Information Technology",
    "Health Care",
    "Financials",
    "Consumer Discretionary",
    "Communication Services",
    "Industrials",
    "Consumer Staples",
    "Energy",
    "Utilities",
    "Real Estate",
    "Materials",
]


def asset_catalog() -> list[dict]:
    return json.loads((Path(__file__).parent / "assets.json").read_text())


def _question(id, title, options=None, *, kind="single", required=True, show_if=None):
    q = {
        "id": id,
        "title": title,
        "type": kind,
        "required": required,
        "options": [{"value": v, "label": label} for v, label in (options or [])],
    }
    if show_if:
        q["show_if"] = show_if
    return q


def questionnaire() -> dict:
    return {
        "sections": [
            {
                "id": "goals",
                "title": "Your direction",
                "questions": [
                    _question(
                        "goal",
                        "What is this portfolio for?",
                        [
                            ("growth", "Long-term growth"),
                            ("income", "Regular income"),
                            ("preservation", "Preserving capital"),
                        ],
                    ),
                    _question(
                        "horizon",
                        "When might you first need this money?",
                        [
                            ("under_3", "Within 3 years"),
                            ("3_5", "3–5 years"),
                            ("5_10", "5–10 years"),
                            ("over_10", "More than 10 years"),
                        ],
                    ),
                    _question("planned_amount", "Starting portfolio amount (USD)", kind="number"),
                    _question(
                        "contributions", "Planned monthly contribution (USD)", kind="number", required=False
                    ),
                ],
            },
            {
                "id": "capacity",
                "title": "Your circumstances",
                "questions": [
                    _question(
                        "cash_reserves",
                        "How much emergency cash is separate from this portfolio?",
                        [
                            ("under_3", "Less than 3 months"),
                            ("3_6", "3–6 months"),
                            ("over_6", "More than 6 months"),
                            ("unsure", "Not sure"),
                        ],
                    ),
                    _question(
                        "income_stability",
                        "How predictable is your income?",
                        [("stable", "Stable"), ("variable", "Variable"), ("none", "No regular income")],
                    ),
                    _question(
                        "liquidity",
                        "Do you expect withdrawals in the next year?",
                        [
                            ("none", "No planned withdrawals"),
                            ("some", "Some withdrawals"),
                            ("substantial", "Substantial withdrawals"),
                        ],
                    ),
                    _question(
                        "experience",
                        "How familiar are you with investing?",
                        [
                            ("new", "New to investing"),
                            ("some", "Some experience"),
                            ("experienced", "Experienced"),
                        ],
                    ),
                ],
            },
            {
                "id": "risk",
                "title": "Your comfort with risk",
                "questions": [
                    _question(
                        "risk_willingness",
                        "Which trade-off fits you?",
                        [
                            ("averse", "Smaller swings, lower potential growth"),
                            ("neutral", "Balance growth and fluctuations"),
                            ("seeking", "Larger swings for potential growth"),
                        ],
                    ),
                    _question(
                        "loss_response",
                        "Your portfolio falls 20%. What would you most likely do?",
                        [
                            ("sell", "Reduce exposure"),
                            ("hold", "Hold and review"),
                            ("buy", "Consider adding"),
                            ("unsure", "Not sure"),
                        ],
                    ),
                ],
            },
            {
                "id": "preferences",
                "title": "Your preferences",
                "questions": [
                    _question(
                        "sectors",
                        "Which sectors interest you?",
                        [(x, x) for x in SECTORS],
                        kind="multi",
                        required=False,
                    ),
                    _question(
                        "crypto_inclusion",
                        "Include spot cryptocurrency in proposed portfolios?",
                        kind="boolean",
                    ),
                    _question(
                        "crypto_assets",
                        "Which cryptocurrencies may be considered?",
                        [("BTC-USD", "Bitcoin"), ("ETH-USD", "Ethereum"), ("SOL-USD", "Solana")],
                        kind="multi",
                        show_if={"field": "crypto_inclusion", "value": True},
                    ),
                    _question(
                        "max_crypto_weight",
                        "Maximum cryptocurrency allocation (0–20%)",
                        kind="number",
                        show_if={"field": "crypto_inclusion", "value": True},
                    ),
                    _question(
                        "exclusions",
                        "Assets to exclude",
                        [(a["symbol"], a["symbol"]) for a in asset_catalog()],
                        kind="multi",
                        required=False,
                    ),
                    _question(
                        "review_cadence",
                        "Review frequency",
                        [("monthly", "Monthly"), ("quarterly", "Quarterly")],
                    ),
                    _question(
                        "material_deviation_alerts",
                        "Show alerts for material allocation drift?",
                        kind="boolean",
                    ),
                    _question(
                        "deviation_threshold",
                        "Allocation drift threshold (percentage points)",
                        kind="number",
                        required=False,
                    ),
                ],
            },
        ]
    }


def validate_answers(answers: dict) -> dict:
    specs = {q["id"]: q for s in questionnaire()["sections"] for q in s["questions"]}
    if set(answers) - set(specs):
        raise ValueError("Unknown profile field.")
    result = {}
    for key, value in answers.items():
        if value is None:
            continue
        q = specs[key]
        allowed = [o["value"] for o in q["options"]]
        if q["type"] == "boolean":
            valid = type(value) is bool
        elif q["type"] == "number":
            valid = type(value) in (int, float) and math.isfinite(value) and value >= 0
            upper = {"max_crypto_weight": 20, "deviation_threshold": 100}.get(key, 1e10)
            valid = valid and value <= upper
        elif q["type"] == "multi":
            valid = (
                isinstance(value, list)
                and len(value) <= len(allowed)
                and all(v in allowed for v in value)
                and len(set(value)) == len(value)
            )
        else:
            valid = value in allowed
        if not valid:
            raise ValueError(f"Invalid answer for {key}.")
        result[key] = value
    if result.get("crypto_inclusion") is False:
        result["crypto_assets"] = []
        result["max_crypto_weight"] = 0
    return result


def profile_envelope(answers: dict, version=0, updated_at=None) -> dict:
    required = []
    for section in questionnaire()["sections"]:
        for q in section["questions"]:
            show = q.get("show_if")
            if q["required"] and (not show or answers.get(show["field"]) == show["value"]):
                required.append(q["id"])
    missing = [key for key in required if answers.get(key) is None or answers.get(key) == []]
    summary = dict(answers)
    summary["max_crypto_weight"] = answers.get("max_crypto_weight", 0) / 100
    summary["max_asset_weight"] = 0.25  # Versioned product diversification policy, not a risk score.
    summary["deviation_threshold"] = answers.get("deviation_threshold", 5) / 100
    summary["currency"] = "USD"
    summary["policy_version"] = "long-only-diversified-v1"
    return {
        "version": version,
        "answers": answers,
        "summary": summary,
        "complete": not missing,
        "unresolved": missing,
        "updated_at": updated_at,
    }

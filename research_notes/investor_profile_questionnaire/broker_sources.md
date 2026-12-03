# Brokerage references for an editable investor profile

Research date: 2026-12-01. Scope: a planning website, not account opening or trade execution. This note distinguishes source facts from product inferences; it does not claim that a questionnaire constitutes a validated risk assessment or satisfies brokerage requirements.

## What information do brokerages collect, and why?

### Takeaway

An account application combines investment-profile questions with identity, tax-reporting, and account-funding information. Our planning profile should borrow the investment questions selectively rather than reproduce the entire application.

### Cited findings

- FINRA's investor education lists age, employment, other investments, financial situation and needs, tax status, experience, objectives, horizon, liquidity, and risk tolerance as information firms may request, depending on services. It separately explains Social Security/tax IDs for tax reporting and government identification for verifying identity. Investment recommendations draw on information about the customer. — [FINRA, Brokerage Accounts](https://www.finra.org/investors/investing/investment-accounts/brokerage-accounts)
- Fidelity describes a typical application as requesting personal details, residential address, employment information, investment profile, and bank information for online investing. Identity documents may be requested; funding through a linked bank account is a separate step. The article is dated November 5, 2026. This is an educational description, not a verified inventory of every current Fidelity application field. — [Fidelity, How to open a brokerage account](https://www.fidelity.com/learning-center/smart-money/how-to-open-a-brokerage-account)

### Inferences for this product

| Data family | Planning-profile treatment proposed for discussion |
| --- | --- |
| Goal, horizon, planned withdrawals, finances, experience, existing investments, risk responses | Relevant to a portfolio starting point; gather the most consequential constraints first. |
| Income and employment | Ask about financial stability/capacity in plain language; exact employer details are not needed to explain a provisional portfolio. |
| Tax/account context | Record unknown explicitly; defer detail unless the product actually supports an account- or tax-specific decision. |
| SSN/TIN, passport or driver's license number, exact address, bank credentials | Exclude from this planning questionnaire's scope; they are not evidence of investment preference. |

These are scope and data-minimization choices, not conclusions about what a financial service legally must collect.

### Gaps

These sources do not establish the minimal sufficient question set for this app or prove a 3–5-minute completion time.

## What concrete question structures can the template borrow?

### Takeaway

Use separate fields for purpose, time, financial constraints, experience, and willingness to accept loss. A single “risk-seeking/neutral/averse” label would discard information that the reference form collects separately.

### Cited findings

FINRA's sample retail application uses:

- Financial ranges and separate entries for recurring expenses, anticipated special expenses, their timing, and liquidity importance.
- Experience by investment type, plus decision-making support.
- Other holdings and this account's share of the overall financial portfolio.
- Multiple-select goals, covering income, retirement, long-term accumulation, legacy, education, housing, speculation, and other purposes.
- Horizon bands from under one year through over twenty years.
- Risk choices explained through principal-loss and volatility trade-offs, rather than an unexplained label alone.

The form also includes guidance to clarify apparently inconsistent objectives. It is a brokerage template with placeholders and was not established here as a dated, current production questionnaire. — [FINRA, Brokerage Account Application (Retail), financial situation, experience, and objectives sections](https://www.finra.org/sites/default/files/Industry/p117272.pdf)

### Inferences for this product

- For the first session, select a primary goal and allow secondary goals; preserve the distinction between when money is needed and general investing interest.
- Ask whether the proposed portfolio represents most savings or only part of existing investments. This is materially different from investment amount alone.
- Pair a loss scenario with capacity questions about foreseeable withdrawals and financial stability. Preserve answers independently; do not invent an additive risk score.
- Use “not sure” and conditional follow-up to avoid forced guesses. Simplifying the form for novices is a design proposal, not a validated adaptation.
- Do not transplant the sample's income/tax brackets or all product-experience categories into our questionnaire without a product reason.

### Gaps

The template does not supply a validated scoring formula for this app, expected portfolio allocations, or evidence that a specific number of questions takes 3–5 minutes. It is not evidence that market-sector taste should override financial constraints.

## How should the profile change after onboarding?

### Takeaway

A revisitable investment profile has a concrete commercial precedent and matches the user's explicit Settings requirement.

### Cited findings

Schwab says significant income or investment-horizon changes can warrant updating the investor questionnaire so a new allocation can be recommended. Its documented web route is Account → Review Profile → Edit Profile; the mobile route includes Portfolio Settings → Review Investment Profile. — [Schwab, Portfolio Customization Tips, section 3](https://www.schwab.com/learn/story/portfolio-customization-tips)

### Inferences for this product

- Settings should expose every questionnaire preference, including review cadence, alerts, sector interests, restrictions, and risk answers. Monthly/quarterly review and deviation alerts come from the user's requirements, not from this Schwab source.
- Record profile revision and last-confirmed time; have later AI requests consume the current structured profile, with unknowns and unresolved contradictions visible.
- Show the consequences of changed inputs before replacing a portfolio plan. A changed preference should trigger reassessment, not silently become an executed trade.

### Gaps

The cited public page does not establish Schwab's internal scoring or exact backend behavior. The proposed profile versioning and AI-context design are our implementation inferences.

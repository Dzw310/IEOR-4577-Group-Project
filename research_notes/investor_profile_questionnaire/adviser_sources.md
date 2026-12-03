# Official adviser questionnaire and profile references

Research date: 2026-12-01. Scope: published provider questionnaires and methods relevant to a short onboarding profile for long-term, low-frequency portfolio users. These sources describe provider practice; they do not validate our proposed questionnaire or establish universal investor needs.

## What do actual short questionnaires ask?

### Takeaway

Schwab provides a concrete short questionnaire worth studying for question domains and interaction structure. It is evidence that several risk dimensions can be covered compactly, not proof that our adapted questions take 3–5 minutes or yield a validated risk classification.

### Cited findings

- Schwab's live Investor Profile Questionnaire has seven questions. It covers when withdrawals begin; how long the money must last after withdrawals start; investment knowledge; willingness to exchange greater risk for greater returns; asset types previously/currently owned; action after a hypothetical 25% three-month stock decline; and selection among hypothetical annual gain/loss ranges. It presents financial goals, time horizon, willingness, and capacity as allocation inputs. — [Schwab Investor Profile Questionnaire](https://hgtoolsweb.schwab.com/pcu/mp/riskProfileQuestionnaire.action)

### Inferences for this project

- Separate "when will you need the money?" from "will you withdraw it at once or gradually?" A single horizon field loses useful information.
- Ask novices a concrete loss scenario rather than relying only on labels such as risk-averse, neutral, or seeking. Those labels can be derived later with an explanation.
- Keep knowledge/experience separate from risk preference: little investing knowledge does not establish a person's financial capacity or acceptable loss.
- Do not copy Schwab's numeric outcomes, scoring, or allocation mapping into our product and present them as our validated model.

### Gaps

The exposed form does not provide a full household financial picture. It does not establish a completion-time benchmark or prove that respondents behave as they answer in hypothetical scenarios.

## How do goals, withdrawal patterns, and individual overrides interact?

### Takeaway

Betterment demonstrates goal-specific profiling and a distinction between the provider's suggested allocation and the user's selected allocation.

### Cited findings

- Betterment describes recommendations starting from each financial goal, with an investment horizon covering both when funds are needed and whether withdrawals are immediate or gradual. Its recommended allocation evolves as the target date approaches. Customers can choose a more aggressive or conservative allocation; the provider explains potential implications when their selection differs from its guidance. It also shows contrasting short-term return scenarios and monitors allocation drift. — [How Betterment manages risks in your portfolio](https://www.betterment.com/resources/how-betterment-manages-risk)

### Inferences for this project

- Store the system recommendation and the user's explicit preference separately. If they conflict, explain the tradeoff and ask a focused follow-up instead of silently replacing either.
- A complete portfolio can be an initial proposal, followed by a short conversation that changes constraints or preferences and produces a revised proposal.
- Monthly/quarterly review is a product cadence chosen by our user. It should not automatically imply monthly/quarterly trades.

### Gaps

This method article is not a complete screenshot-by-screenshot signup questionnaire, nor evidence of the exact current Settings path. It does not justify our sector choices or initial question count.

## How are financial capacity, willingness, and updates treated?

### Takeaway

Wealthfront explicitly models objective capacity separately from subjective willingness. Its published update process supports treating a profile as changeable information.

### Cited findings

- Wealthfront's methodology describes separate questions for objective capacity and subjective willingness, using age/current income in its projections and checking subjective-answer consistency. Its composite risk score places more weight on the more cautious dimension. It periodically asks whether financial circumstances changed and describes quarterly reminders to keep information current. The paper distinguishes reviewing a risk score from repeatedly changing it to time markets. It also describes user portfolio customization and threshold-based monitoring of allocation deviations. — [Wealthfront Classic Portfolio Investment Methodology White Paper](https://research.wealthfront.com/whitepapers/investment-methodology/)

### Inferences for this project

- Ask directly about accessible reserves, cash-flow stability, near-term withdrawals, and whether losses would disrupt essential spending. These are proposed capacity questions for our audience, not a claimed transcription of Wealthfront's questionnaire.
- An income band alone cannot establish capacity. The same income can support very different obligations and liquidity needs.
- Conflicting answers should produce a clarification state. Do not invent missing inputs or automatically copy Wealthfront's scoring rule.
- Settings should edit the canonical stored profile. Every accepted edit should produce a new version, invalidate stale derived recommendations, and make resulting differences reviewable. AI conversation can propose edits, but inferred preferences should not silently become user-confirmed answers.

### Gaps

The public white paper does not enumerate every current onboarding question or expose its complete scoring model. The exact risk-setting support page was discovered but could not be extracted, so no claim about its current UI flow is relied upon. Provider methodology is not independent evidence of forecasting accuracy.

## Proposed design boundary for the parent template

The following are project recommendations, not provider facts:

- Cover goals/horizon and withdrawal pattern, investable amount/contributions, financial capacity, subjective loss response, experience, asset/sector preferences, exclusions, and review/alert settings. Use conditional follow-ups to control burden.
- Keep sector enthusiasm subordinate to overall allocation constraints; liking technology does not establish a willingness or ability to hold a concentrated technology portfolio.
- Include an explicit unknown/need-help response. Unknown must remain unknown rather than defaulting to a moderate investor.
- Store raw choices, derived interpretations, unresolved conflicts, explicit overrides, source, confirmation timestamp, and profile version separately. Supply the current confirmed profile as structured AI context; do not hardcode a persona into a static prompt.
- Treat 3–5 minutes as a design target requiring timed testing with novice users. The sources above establish relevant dimensions, not that this target has already been met.

Extraction coverage: all three cited official pages were retrieved with Tavily advanced extraction. Eight search/extract calls were used; a support-page extraction produced no usable body. No product code changed.

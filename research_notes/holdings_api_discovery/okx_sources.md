# OKX read-only portfolio import

Checked 2026-12-01 against official OKX API V5 documentation, with Context7 `/websites/okx_docs-v5_en` corroboration and an independent historical-coverage check. The owner authorized including OKX if its APIs support holdings and transaction data. Capability is confirmed; the planned integration is included in scope, but no product code, credentials, accounts or live connection were created.

## Confirmed capabilities

| Purpose | Endpoint | Evidence and limits |
| --- | --- | --- |
| Trading-account asset balances | `GET /api/v5/account/balance` | Currency-level asset/equity details, available and frozen amounts, timestamps. Interpret balance fields in the context of account mode; do not treat margin equity as unencumbered spot holdings. [Official balance reference](https://www.okx.com/docs-v5/en/#trading-account-rest-api-get-balance) |
| Funding-account asset balances | `GET /api/v5/asset/balances` | Currency balance, available and frozen amounts. This is a separate account location from the trading account. [Official funding reference](https://www.okx.com/docs-v5/en/#funding-account-rest-api-get-balance) |
| Executed spot trades | `GET /api/v5/trade/fills-history?instType=SPOT` | Recent three months, paginated; prices, quantities and fees. [Official fills reference](https://www.okx.com/docs-v5/en/#order-book-trading-trade-get-transaction-details-last-3-months) |
| Completed orders | `GET /api/v5/trade/orders-history-archive` | Recent three months. Order records and individual executions are different records; avoid counting both as separate investments. [Official orders reference](https://www.okx.com/docs-v5/en/#order-book-trading-trade-get-order-history-last-3-months) |
| Trading-account balance changes | `GET /api/v5/account/bills-archive` | Recent three months of balance-changing bills. [Official bills reference](https://www.okx.com/docs-v5/en/#trading-account-rest-api-get-bills-details-last-3-months) |
| Older account bills | `POST` then `GET /api/v5/account/bills-history-archive` | Asynchronous quarterly bill-file generation/download since February 1, 2021, excluding the current quarter; documentation limits this route to unified-account data. This is an archive workflow, not unlimited historical fills through the preceding endpoint. [Apply](https://www.okx.com/docs-v5/en/#trading-account-rest-api-apply-bills-details-since-2021), [download](https://www.okx.com/docs-v5/en/#trading-account-rest-api-get-bills-details-since-2021) |

`GET /api/v5/account/positions` lists margin/derivative position types rather than ordinary spot inventory. The spot portfolio connector should use the asset balance surfaces above. [Positions reference](https://www.okx.com/docs-v5/en/#trading-account-rest-api-get-positions)

## Authorization

OKX API keys have separate `Read`, `Trade` and `Withdraw` permissions. Read covers account information, bills and order history. Private REST authentication uses API key, secret key and passphrase with signed requests. This connector requires read access; it does not require trade or withdrawal permissions. [API-key permissions](https://www.okx.com/docs-v5/en/#overview-api-key-creation-api-key-permissions), [REST authentication](https://www.okx.com/docs-v5/en/#overview-rest-authentication)

Actual API host, regional account availability and permitted third-party application use need checking against the account region and current API terms during implementation. Do not infer the user's country or exchange eligibility from their display language or timezone.

## Implications for later design

- Show OKX as a planned optional read-only connection alongside manual entry, under account/data-source settings. Confirm covered accounts and supported spot assets, and display last successful synchronization.
- Keep actual holdings separate from the user's target allocation and crypto preference. An exclusion from new recommendations must not erase assets already held.
- Preserve available and frozen balances without double-counting. Do not merge derivatives, borrowed assets, Earn/staking or unsupported account modes into ordinary spot holdings; disclose incomplete coverage.
- Import execution records and cash flows with pagination, stable identifiers and deduplication. Internal transfers must not become investment profits. Source records and coverage dates should be retained.
- Historical acquisition outside OKX, deposits, withdrawals and incomplete history can prevent reconstructing trustworthy cost basis or lifetime returns. Use a clear coverage start date and identify missing history; a supported API does not guarantee a complete historical portfolio.
- Keep credentials in backend credential storage, outside investment-profile JSON, repository, logs and AI/A2A context. Agents receive normalized assets and transactions, with source timestamps and coverage metadata. Detailed storage and permission design remains pending.

The scope addition does not authorize trading, funds movement, an actual account connection or collection of credentials in this conversation.

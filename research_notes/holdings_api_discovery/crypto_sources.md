# Crypto holdings API feasibility

Checked 2026-12-01 against official Coinbase and Kraken documentation. Discovery only: no credentials used, applications registered, accounts connected, or integration implemented.

Subsequent scope decision: the owner requested OKX; its read-only balances and transaction APIs were verified and added to the planned first version. See `okx_sources.md`. The Coinbase/Kraken recommendations below remain research alternatives, not a selection overriding OKX.

## Coinbase

- Consumer OAuth is intended for a third-party app acting on a consenting user's Coinbase account; API keys are the documented alternative for automation of one's own account. [OAuth overview](https://docs.cdp.coinbase.com/coinbase-app/oauth2-integration/overview)
- `GET https://api.coinbase.com/v2/accounts` lists accounts and balances with `wallet:accounts:read`. Transaction history is a different endpoint/scope (`wallet:transactions:read`). A read-only portfolio app should not copy the quickstart's payment example scopes such as `wallet:transactions:send`. [Available APIs](https://docs.cdp.coinbase.com/coinbase-app/oauth2-integration/available-apis)
- Material onboarding limitation: the current quickstart says new OAuth client creation is temporarily disabled; it also describes OAuth client access as limited to approved partners, obtained through Coinbase whitelisting. Existing clients continue to work. No OAuth sandbox or test users are offered by that page. Thus do not promise an immediately available public “Connect Coinbase” integration for this project. [OAuth quickstart](https://docs.cdp.coinbase.com/coinbase-app/oauth2-integration/quickstart)
- Advanced Trade is a separate V3 API surface, including `GET /api/v3/brokerage/accounts`, returning currency, available balance, holds and portfolio identifiers. OAuth access to V3 accounts is constrained to portfolios/accounts the user granted access to. OAuth is not categorically unsupported by Advanced Trade; its authorization route and access restrictions differ from using an API key. [List Accounts](https://docs.cdp.coinbase.com/api-reference/advanced-trade-api/rest-api/accounts/list-accounts), [OAuth portfolio access](https://docs.cdp.coinbase.com/coinbase-app/advanced-trade-apis/guides/oauth-access)

## Kraken

- `POST https://api.kraken.com/0/private/Balance` reads cash/asset balances net of pending withdrawals. Authentication uses an API key plus a signature derived from the private key, nonce, payload and path. Required permission is Query Funds. A wallet selector may be needed for multiple wallets; default-wallet data must not silently be described as all holdings. [Get Account Balance](https://docs.kraken.com/api-reference/account-data/get-account-balance)
- Query Funds enables Balance/BalanceEx/TradeBalance. Order/trade history and ledgers need their own read permissions. Trading and withdrawal permissions are distinct and unnecessary for holdings-only sync. Official documentation explicitly includes a read-only monitoring-dashboard permission example. [API key permissions](https://docs.kraken.com/exchange/guides/rest/api-keys)
- The balance reference documents staking/earn suffixes and alternate asset identifiers; normalization must preserve asset identity rather than blindly treating each symbol as a different coin or combining economically different instruments. A detailed connector should verify coverage before claiming staking, derivatives or every account is supported.

## Product recommendation (our inference)

Keep manual holdings as a complete supported route. Kraken is a plausible candidate for a later narrow, read-only spot-balance connector; API-key creation is more effort for this project's novice audience than a functioning OAuth flow. Coinbase OAuth is the more natural authorization experience but its present access restriction makes it a dependency to verify before committing to delivery.

A balance snapshot is sufficient for current valuation and allocation only when covered assets and prices are known. It is not sufficient by itself for trustworthy lifetime returns or cost basis: transactions, transfers, fees and relevant external history may be needed. Label import coverage, valuation time and last successful sync. Loss of authorization should preserve a dated snapshot rather than show zeros.

Credential handling proposal: keep secrets in a backend credential store, outside frontend code, logs, profile templates and AI/A2A prompts. Give agents normalized holdings and source timestamps, not tokens. Request only the read permissions actually used; users should be able to disconnect. These are proposed integration constraints, not a claim the current application already implements them.

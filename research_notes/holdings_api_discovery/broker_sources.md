# Brokerage holdings API discovery

Checked 2026-12-01. Primary documentation research only; no provider account, production approval, credentials or working connection established. The owner accepts manual holdings entry and prefers API retrieval where feasible.

## SnapTrade: brokerage aggregation candidate

- [Getting started](https://docs.snaptrade.com/docs/getting-started): applications can use a Commercial API key with per-user registration and a Connection Portal, or an OAuth app through which users share accounts already connected in SnapTrade Personal. The default Commercial connection type is `read`; OAuth can request only `read`.
- [OAuth apps](https://docs.snaptrade.com/docs/oauth-apps): test apps are limited to five users; production requires SnapTrade's approval process. OAuth apps access brokers supported by Personal without separate broker approvals. Commercial API-key integrations can require separate broker approval; these routes must not be conflated.
- [Account data](https://docs.snaptrade.com/docs/account-data): positions describe current non-cash holdings; balances describe cash and buying power; activities describe transaction history, including deposits, withdrawals, fees and dividends. Current holdings alone do not prove complete historical investment performance.
- Context7 corroborated the current authentication/production distinction using `/websites/snaptrade`. Actual supported broker, geography, data freshness, pricing and production eligibility must be checked when choosing a provider; no claim of universal broker coverage or guaranteed free production access.

## Alpaca: direct broker candidate

- [OAuth integration](https://docs.alpaca.markets/us/docs/using-oauth2-and-trading-api): third-party applications obtain user authorization. Read-only endpoint access is assumed by default; trading and account-write are separate scopes. Default access supports paper accounts and the OAuth client's associated live account; do not infer unrestricted third-party live-account availability.
- [Open positions](https://docs.alpaca.markets/us/reference/getallopenpositions): `/v2/positions` returns current open positions, including cost basis and market value. Closed positions no longer appear in this endpoint.
- [Connect API](https://docs.alpaca.markets/us/docs/about-connect-api): app registration is required; monetized apps require written approval and live trading for other users requires approval. No claim that this exploratory project has obtained access or selected Alpaca.

## Product implications proposed for later design

1. Keep manual entry available and offer optional read-only account connections; target allocations remain distinct from actual holdings.
2. Carry account source, coverage and holdings/quote timestamps. Connection failure or stale data is not an empty account.
3. Do not double-count one account added manually and subsequently synchronized. Users should review imported coverage before treating it as their full portfolio.
4. Current balances support current allocation analysis. Historical return charts need adequate transaction/cash-flow history or an honestly labeled tracking start date; simulations remain separate.
5. Store secrets on the backend with per-user access control. Pass normalized holdings to the agents, never broker credentials in profile data or model prompts. This is a proposed implementation boundary, not an implemented feature.
6. Market-price lookup and authenticated account-holdings access are separate responsibilities. A working price-data connector does not establish private-account access.

See `crypto_sources.md` for Coinbase/Kraken evidence and current access restrictions. No production connector has been chosen; an integration option is a research finding, not a launch promise.

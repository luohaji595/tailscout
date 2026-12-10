# TailScout Research Brief

_Generated 2026-12-09 12:53 UTC · Data: CoinGecko API (Solana onchain pools + markets) · On-chain checks: Solana JSON-RPC_

**SOL snapshot:** $61.92 (+3.3% in 24h)
**Candidates scanned:** 254 (trending pools, new pools, megafilter, long-tail Solana-ecosystem markets) · **217 unflagged · 37 flagged**

## Top opportunities (unflagged only)

### 1. Portal (PORTAL) — score 58/100

- Price $0.017877 · 24h +36.7% · volume $56.5M · liquidity —
- Score breakdown: momentum 7/30 · volume 25/25 · liquidity 14/25 · age 12/20
- 24h move +36.7% (momentum 7/30)
- 24h volume $56,520,230 (volume 25/25)
- depth $15,928,940 (liquidity 14/25)
- Verify: CoinGecko [portal-2](https://www.coingecko.com/en/coins/portal-2)

### 2. HumidiFi (WET) — score 56/100

- Price $0.042713 · 24h +36.6% · volume $17.0M · liquidity —
- Score breakdown: momentum 7/30 · volume 25/25 · liquidity 12/25 · age 12/20
- 24h move +36.6% (momentum 7/30)
- 24h volume $17,031,128 (volume 25/25)
- depth $9,823,953 (liquidity 12/25)
- Verify: CoinGecko [humidifi](https://www.coingecko.com/en/coins/humidifi)

### 3. ApeCoin (APE) — score 52/100

- Price $0.043717 · 24h +1.6% · volume $40.7M · liquidity —
- Score breakdown: momentum 0/30 · volume 23/25 · liquidity 17/25 · age 12/20
- 24h move +1.6% (momentum 0/30)
- 24h volume $40,717,569 (volume 23/25)
- depth $43,716,900 (liquidity 17/25)
- Verify: CoinGecko [apecoin](https://www.coingecko.com/en/coins/apecoin)

### 4. Bubblemaps (BMT) — score 51/100

- Price $0.013324 · 24h +4.5% · volume $13.9M · liquidity —
- Score breakdown: momentum 1/30 · volume 25/25 · liquidity 13/25 · age 12/20
- 24h move +4.5% (momentum 1/30)
- 24h volume $13,905,262 (volume 25/25)
- depth $10,441,915 (liquidity 13/25)
- Verify: CoinGecko [bubblemaps](https://www.coingecko.com/en/coins/bubblemaps)

### 5. Vine (VINE) — score 51/100

- Price $0.007314 · 24h +8.2% · volume $13.0M · liquidity —
- Score breakdown: momentum 2/30 · volume 25/25 · liquidity 12/25 · age 12/20
- 24h move +8.2% (momentum 2/30)
- 24h volume $12,958,814 (volume 25/25)
- depth $7,313,296 (liquidity 12/25)
- Verify: CoinGecko [vine](https://www.coingecko.com/en/coins/vine)

## Analyst notes

_Mode: deterministic template (no LLM configured) · generated 2026-12-09T12:53:40.886421+00:00_

**Portal (PORTAL)** — Portal (PORTAL) is the cleanest profile in this scan at 58/100 with no risk flags: 24h move +36.7% (momentum 7/30); 24h volume $56,520,230 (volume 25/25); depth $15,928,940 (liquidity 14/25).
  - source: CoinGecko pool payload: score 58/100 (momentum 7, volume 25, liquidity 14, age 12)

**HumidiFi (WET)** — HumidiFi (WET) is the cleanest profile in this scan at 56/100 with no risk flags: 24h move +36.6% (momentum 7/30); 24h volume $17,031,128 (volume 25/25); depth $9,823,953 (liquidity 12/25).
  - source: CoinGecko pool payload: score 56/100 (momentum 7, volume 25, liquidity 12, age 12)

**ApeCoin (APE)** — ApeCoin (APE) is the cleanest profile in this scan at 52/100 with no risk flags: 24h move +1.6% (momentum 0/30); 24h volume $40,717,569 (volume 23/25); depth $43,716,900 (liquidity 17/25).
  - source: CoinGecko pool payload: score 52/100 (momentum 0, volume 23, liquidity 17, age 12)

**Pumpball / SOL** — Pumpball / SOL is flagged (THIN_LIQUIDITY, HOURLY_CHURN, BRAND_NEW, MINT_AUTHORITY_ACTIVE, FREEZE_AUTHORITY_ACTIVE) and scored 59/100: only $3,964 of liquidity — even a modest sell can move the price violently or fail to exit. the last hour alone traded 5.1x the pool's entire liquidity ($20,165 vs $3,964) — turnover this violent is bot/wash territory, and real exits get crushed.
  - source: CoinGecko pool payload + scoring thresholds in tailscout/scoring.py; on-chain checks in tailscout/checks.py

**CLAUDIA / SOL** — CLAUDIA / SOL is flagged (MINT_AUTHORITY_ACTIVE, FREEZE_AUTHORITY_ACTIVE) and scored 55/100: the mint authority is still active on-chain — the creator can mint new supply at will and dilute every holder. the freeze authority is still active on-chain — the creator can freeze holder accounts and block selling.
  - source: CoinGecko pool payload + scoring thresholds in tailscout/scoring.py; on-chain checks in tailscout/checks.py

## Risk alerts

### Pumpball / SOL — score 59/100 — THIN_LIQUIDITY, HOURLY_CHURN, BRAND_NEW, MINT_AUTHORITY_ACTIVE, FREEZE_AUTHORITY_ACTIVE

Price $0.000007 · 24h +214.8% · volume $20K · liquidity $4K
- **THIN_LIQUIDITY:** only $3,964 of liquidity — even a modest sell can move the price violently or fail to exit
- **HOURLY_CHURN:** the last hour alone traded 5.1x the pool's entire liquidity ($20,165 vs $3,964) — turnover this violent is bot/wash territory, and real exits get crushed
- **BRAND_NEW:** pool is only 0.0h old — no track record; new pools are where most rug pulls happen
- **MINT_AUTHORITY_ACTIVE:** the mint authority is still active on-chain — the creator can mint new supply at will and dilute every holder
- **FREEZE_AUTHORITY_ACTIVE:** the freeze authority is still active on-chain — the creator can freeze holder accounts and block selling
- On-chain (Solana RPC + CoinGecko token info): mint authority ACTIVE · freeze authority ACTIVE · top-10 holders — · GT score 21/100
- Verify: pool [8WxZc8xy9xVkrzVpe38H3eyJukgQgoaFqFw3QcYMF6aG](https://www.geckoterminal.com/solana/pools/8WxZc8xy9xVkrzVpe38H3eyJukgQgoaFqFw3QcYMF6aG) · mint [GjVFe2QmgbAWct4k4yVJowrHEFuSgYHSnu5H1cXUpump](https://www.geckoterminal.com/solana/tokens/GjVFe2QmgbAWct4k4yVJowrHEFuSgYHSnu5H1cXUpump)

### CLAUDIA / SOL — score 55/100 — MINT_AUTHORITY_ACTIVE, FREEZE_AUTHORITY_ACTIVE

Price $0.015146 · 24h +15.3% · volume $1.4M · liquidity $581K
- **MINT_AUTHORITY_ACTIVE:** the mint authority is still active on-chain — the creator can mint new supply at will and dilute every holder
- **FREEZE_AUTHORITY_ACTIVE:** the freeze authority is still active on-chain — the creator can freeze holder accounts and block selling
- On-chain (Solana RPC + CoinGecko token info): mint authority ACTIVE · freeze authority ACTIVE · top-10 holders 20% · GT score 93/100
- Verify: pool [Fe7bpDYCs74GqiCUF14HwgUMToPKV1d9mDYVX5BTohFr](https://www.geckoterminal.com/solana/pools/Fe7bpDYCs74GqiCUF14HwgUMToPKV1d9mDYVX5BTohFr) · mint [2j5SaS7xy776qCBpyPQbZjyQSAtKiFgrwjfErthnW2ZM](https://www.geckoterminal.com/solana/tokens/2j5SaS7xy776qCBpyPQbZjyQSAtKiFgrwjfErthnW2ZM)

### ALM / SOL — score 55/100 — THIN_LIQUIDITY, OVERHEATED, HIGH_CHURN, BRAND_NEW, MINT_AUTHORITY_ACTIVE, FREEZE_AUTHORITY_ACTIVE

Price $0.001067 · 24h +1083.4% · volume $2.9M · liquidity $71K
- **THIN_LIQUIDITY:** only $71,018 of liquidity — even a modest sell can move the price violently or fail to exit
- **OVERHEATED:** up +1,083% in 24h — parabolic moves like this usually retrace hard; late entries fund early exits
- **HIGH_CHURN:** 24h volume is 41x the pool's liquidity — churn this extreme often means wash trading or a crowd rushing the exit
- **BRAND_NEW:** pool is only 15.3h old — no track record; new pools are where most rug pulls happen
- **MINT_AUTHORITY_ACTIVE:** the mint authority is still active on-chain — the creator can mint new supply at will and dilute every holder
- **FREEZE_AUTHORITY_ACTIVE:** the freeze authority is still active on-chain — the creator can freeze holder accounts and block selling
- On-chain (Solana RPC + CoinGecko token info): mint authority ACTIVE · freeze authority ACTIVE · top-10 holders 31% · GT score 68/100
- Verify: pool [HCJQeigNKtXYAhtaTUnBQVdhePZcJ923xT1yijvhFVad](https://www.geckoterminal.com/solana/pools/HCJQeigNKtXYAhtaTUnBQVdhePZcJ923xT1yijvhFVad) · mint [BqAxNGA9h6Aib8ByZTg4tre3v98iH3vijMceF568pump](https://www.geckoterminal.com/solana/tokens/BqAxNGA9h6Aib8ByZTg4tre3v98iH3vijMceF568pump)

### SPCX / USDC — score 54/100 — MINT_AUTHORITY_ACTIVE, FREEZE_AUTHORITY_ACTIVE

Price $133.29 · 24h +2.0% · volume $4.0M · liquidity $2.4M
- **MINT_AUTHORITY_ACTIVE:** the mint authority is still active on-chain — the creator can mint new supply at will and dilute every holder
- **FREEZE_AUTHORITY_ACTIVE:** the freeze authority is still active on-chain — the creator can freeze holder accounts and block selling
- On-chain (Solana RPC + CoinGecko token info): mint authority ACTIVE · freeze authority ACTIVE · top-10 holders 38% · GT score 63/100
- Verify: pool [FjuBy7jjf9DXj9d3R7cHpvcnoFW2iQxf7F7P3vqx4Jza](https://www.geckoterminal.com/solana/pools/FjuBy7jjf9DXj9d3R7cHpvcnoFW2iQxf7F7P3vqx4Jza) · mint [SPCXxcqXj6e5dJDVNovHN8744zkbhM2bYudU45BimGb](https://www.geckoterminal.com/solana/tokens/SPCXxcqXj6e5dJDVNovHN8744zkbhM2bYudU45BimGb)

### LAURA / WBTC — score 52/100 — THIN_LIQUIDITY

Price $0.000307 · 24h -2.8% · volume $503K · liquidity $51K
- **THIN_LIQUIDITY:** only $51,135 of liquidity — even a modest sell can move the price violently or fail to exit
- On-chain (Solana RPC + CoinGecko token info): mint authority renounced · freeze authority renounced · top-10 holders 32% · GT score 65/100
- Verify: pool [8XaK2NrSqHPvKPEAGb8emmzZn9iRQ2QPcxDcqT8picfW](https://www.geckoterminal.com/solana/pools/8XaK2NrSqHPvKPEAGb8emmzZn9iRQ2QPcxDcqT8picfW) · mint [CEiGQGYpAtgP6X6RSusNg17UBEAYgWBnzsNegLyTETCH](https://www.geckoterminal.com/solana/tokens/CEiGQGYpAtgP6X6RSusNg17UBEAYgWBnzsNegLyTETCH)

### STONK / SOL — score 52/100 — MINT_AUTHORITY_ACTIVE, FREEZE_AUTHORITY_ACTIVE

Price $0.061332 · 24h +9.8% · volume $873K · liquidity $481K
- **MINT_AUTHORITY_ACTIVE:** the mint authority is still active on-chain — the creator can mint new supply at will and dilute every holder
- **FREEZE_AUTHORITY_ACTIVE:** the freeze authority is still active on-chain — the creator can freeze holder accounts and block selling
- On-chain (Solana RPC + CoinGecko token info): mint authority ACTIVE · freeze authority ACTIVE · top-10 holders 21% · GT score 91/100
- Verify: pool [zxTpi4BtaWX3mgdAPoezkMD1hxx8CdeCfrqXMWvSCLX](https://www.geckoterminal.com/solana/pools/zxTpi4BtaWX3mgdAPoezkMD1hxx8CdeCfrqXMWvSCLX) · mint [6GmAFSYs4gk3FDao5FzzySQpPZaWsa4rUJHacpMpUNgx](https://www.geckoterminal.com/solana/tokens/6GmAFSYs4gk3FDao5FzzySQpPZaWsa4rUJHacpMpUNgx)

### BITCAT / SOL — score 49/100 — THIN_LIQUIDITY, HIGH_CHURN, HOURLY_CHURN, BRAND_NEW, MINT_AUTHORITY_ACTIVE, FREEZE_AUTHORITY_ACTIVE

Price $0.000488 · 24h +76.5% · volume $1.7M · liquidity $49K
- **THIN_LIQUIDITY:** only $48,840 of liquidity — even a modest sell can move the price violently or fail to exit
- **HIGH_CHURN:** 24h volume is 34x the pool's liquidity — churn this extreme often means wash trading or a crowd rushing the exit
- **HOURLY_CHURN:** the last hour alone traded 3.2x the pool's entire liquidity ($157,912 vs $48,840) — turnover this violent is bot/wash territory, and real exits get crushed
- **BRAND_NEW:** pool is only 14.4h old — no track record; new pools are where most rug pulls happen
- **MINT_AUTHORITY_ACTIVE:** the mint authority is still active on-chain — the creator can mint new supply at will and dilute every holder
- **FREEZE_AUTHORITY_ACTIVE:** the freeze authority is still active on-chain — the creator can freeze holder accounts and block selling
- On-chain (Solana RPC + CoinGecko token info): mint authority ACTIVE · freeze authority ACTIVE · top-10 holders 9% · GT score 78/100
- Verify: pool [SwXRqtT7AwkwfVJSrHKcXXbeHY8GX9J89Ciqyb2aSp8](https://www.geckoterminal.com/solana/pools/SwXRqtT7AwkwfVJSrHKcXXbeHY8GX9J89Ciqyb2aSp8) · mint [EiM3h4mnZR9xuWysArnUSJoR577gWNxDfY2QLFTYpump](https://www.geckoterminal.com/solana/tokens/EiM3h4mnZR9xuWysArnUSJoR577gWNxDfY2QLFTYpump)

### Blip / WBTC — score 49/100 — THIN_LIQUIDITY

Price $0.000116 · 24h -33.8% · volume $204K · liquidity $33K
- **THIN_LIQUIDITY:** only $32,823 of liquidity — even a modest sell can move the price violently or fail to exit
- On-chain (Solana RPC + CoinGecko token info): mint authority renounced · freeze authority renounced · top-10 holders 31% · GT score 35/100
- Verify: pool [2SsqUyn6b56CVFYPuntD7Yjz9XMZVVjEq6CFySjof46c](https://www.geckoterminal.com/solana/pools/2SsqUyn6b56CVFYPuntD7Yjz9XMZVVjEq6CFySjof46c) · mint [2V1VcRwbu9qpdfApnZ8iMwX8dTjZJK8eRy55jR5Upump](https://www.geckoterminal.com/solana/tokens/2V1VcRwbu9qpdfApnZ8iMwX8dTjZJK8eRy55jR5Upump)

### mihao / SOL — score 48/100 — MINT_AUTHORITY_ACTIVE, FREEZE_AUTHORITY_ACTIVE

Price $0.002651 · 24h -22.2% · volume $389K · liquidity $197K
- **MINT_AUTHORITY_ACTIVE:** the mint authority is still active on-chain — the creator can mint new supply at will and dilute every holder
- **FREEZE_AUTHORITY_ACTIVE:** the freeze authority is still active on-chain — the creator can freeze holder accounts and block selling
- On-chain (Solana RPC + CoinGecko token info): mint authority ACTIVE · freeze authority ACTIVE · top-10 holders 26% · GT score 86/100
- Verify: pool [Ho1aSG6WGH1FfXdEHrK2f4Ggt1Hoxo9s5jcLMDqeyeBz](https://www.geckoterminal.com/solana/pools/Ho1aSG6WGH1FfXdEHrK2f4Ggt1Hoxo9s5jcLMDqeyeBz) · mint [4CxjZyMNoF1p6eXHXHv1TWpS2X47CuUmLwtGe18spump](https://www.geckoterminal.com/solana/tokens/4CxjZyMNoF1p6eXHXHv1TWpS2X47CuUmLwtGe18spump)

### STONK / SOL — score 48/100 — MINT_AUTHORITY_ACTIVE, FREEZE_AUTHORITY_ACTIVE

Price $0.060456 · 24h +10.9% · volume $1.2M · liquidity $1.0M
- **MINT_AUTHORITY_ACTIVE:** the mint authority is still active on-chain — the creator can mint new supply at will and dilute every holder
- **FREEZE_AUTHORITY_ACTIVE:** the freeze authority is still active on-chain — the creator can freeze holder accounts and block selling
- On-chain (Solana RPC + CoinGecko token info): mint authority ACTIVE · freeze authority ACTIVE · top-10 holders 21% · GT score 91/100
- Verify: pool [AfrddTGYwCVEQB1gxCAhR8i48o6qtxYqksdVkeLudEhg](https://www.geckoterminal.com/solana/pools/AfrddTGYwCVEQB1gxCAhR8i48o6qtxYqksdVkeLudEhg) · mint [6GmAFSYs4gk3FDao5FzzySQpPZaWsa4rUJHacpMpUNgx](https://www.geckoterminal.com/solana/tokens/6GmAFSYs4gk3FDao5FzzySQpPZaWsa4rUJHacpMpUNgx)

### FUNNY / SOL — score 46/100 — THIN_LIQUIDITY, MINT_AUTHORITY_ACTIVE, FREEZE_AUTHORITY_ACTIVE

Price $0.000472 · 24h +34.9% · volume $46K · liquidity $45K
- **THIN_LIQUIDITY:** only $45,046 of liquidity — even a modest sell can move the price violently or fail to exit
- **MINT_AUTHORITY_ACTIVE:** the mint authority is still active on-chain — the creator can mint new supply at will and dilute every holder
- **FREEZE_AUTHORITY_ACTIVE:** the freeze authority is still active on-chain — the creator can freeze holder accounts and block selling
- On-chain (Solana RPC + CoinGecko token info): mint authority ACTIVE · freeze authority ACTIVE · top-10 holders 35% · GT score 52/100
- Verify: pool [DNbigxWkHfPoV3e2VXgdAFD1vNHu1tkhNB7qBxYAUFgc](https://www.geckoterminal.com/solana/pools/DNbigxWkHfPoV3e2VXgdAFD1vNHu1tkhNB7qBxYAUFgc) · mint [GVzhPxhxLNBvV7jQJBBa5RvzGexxm6PxcE2NGohLpump](https://www.geckoterminal.com/solana/tokens/GVzhPxhxLNBvV7jQJBBa5RvzGexxm6PxcE2NGohLpump)

### QI / SOL — score 40/100 — THIN_LIQUIDITY, MINT_AUTHORITY_ACTIVE, FREEZE_AUTHORITY_ACTIVE

Price $0.000551 · 24h -11.7% · volume $130K · liquidity $82K
- **THIN_LIQUIDITY:** only $82,463 of liquidity — even a modest sell can move the price violently or fail to exit
- **MINT_AUTHORITY_ACTIVE:** the mint authority is still active on-chain — the creator can mint new supply at will and dilute every holder
- **FREEZE_AUTHORITY_ACTIVE:** the freeze authority is still active on-chain — the creator can freeze holder accounts and block selling
- On-chain (Solana RPC + CoinGecko token info): mint authority ACTIVE · freeze authority ACTIVE · top-10 holders 27% · GT score 69/100
- Verify: pool [cb4GFRgEitfu5qtxfRMiqzsaVPwgbD3HEor4cs2jFpn](https://www.geckoterminal.com/solana/pools/cb4GFRgEitfu5qtxfRMiqzsaVPwgbD3HEor4cs2jFpn) · mint [8TiMkgvsrat9tM2esko8zVTt99LZLpefUM4SnZaziXaQ](https://www.geckoterminal.com/solana/tokens/8TiMkgvsrat9tM2esko8zVTt99LZLpefUM4SnZaziXaQ)

### CATE / SOL — score 38/100 — MINT_AUTHORITY_ACTIVE, FREEZE_AUTHORITY_ACTIVE

Price $0.021125 · 24h +11.8% · volume $538K · liquidity $1.3M
- **MINT_AUTHORITY_ACTIVE:** the mint authority is still active on-chain — the creator can mint new supply at will and dilute every holder
- **FREEZE_AUTHORITY_ACTIVE:** the freeze authority is still active on-chain — the creator can freeze holder accounts and block selling
- On-chain (Solana RPC + CoinGecko token info): mint authority ACTIVE · freeze authority ACTIVE · top-10 holders 17% · GT score 94/100
- Verify: pool [HMzvsEEmtzHhvZNw9uwbaG85HCTmFnkbhzUx16cy7ca3](https://www.geckoterminal.com/solana/pools/HMzvsEEmtzHhvZNw9uwbaG85HCTmFnkbhzUx16cy7ca3) · mint [Ai66LHZG9MCzg1WKdawwqduVAXpNDUuV8M3uyq5ppump](https://www.geckoterminal.com/solana/tokens/Ai66LHZG9MCzg1WKdawwqduVAXpNDUuV8M3uyq5ppump)

### RUMORS / SOL — score 36/100 — THIN_LIQUIDITY, HIGH_CHURN, BRAND_NEW, MINT_AUTHORITY_ACTIVE, FREEZE_AUTHORITY_ACTIVE

Price $0.000044 · 24h +81.7% · volume $3.0M · liquidity $16K
- **THIN_LIQUIDITY:** only $15,640 of liquidity — even a modest sell can move the price violently or fail to exit
- **HIGH_CHURN:** 24h volume is 191x the pool's liquidity — churn this extreme often means wash trading or a crowd rushing the exit
- **BRAND_NEW:** pool is only 15.1h old — no track record; new pools are where most rug pulls happen
- **MINT_AUTHORITY_ACTIVE:** the mint authority is still active on-chain — the creator can mint new supply at will and dilute every holder
- **FREEZE_AUTHORITY_ACTIVE:** the freeze authority is still active on-chain — the creator can freeze holder accounts and block selling
- On-chain (Solana RPC + CoinGecko token info): mint authority ACTIVE · freeze authority ACTIVE · top-10 holders 34% · GT score 72/100
- Verify: pool [FktzPPXejbQLNhbBQdqJyJbhmwMmcykzzMuLBpk5X7Gb](https://www.geckoterminal.com/solana/pools/FktzPPXejbQLNhbBQdqJyJbhmwMmcykzzMuLBpk5X7Gb) · mint [CV8u678L71xAv21rGRjnaxvXkHsXvsb99w8z1NCNpump](https://www.geckoterminal.com/solana/tokens/CV8u678L71xAv21rGRjnaxvXkHsXvsb99w8z1NCNpump)

### LIANG / SOL — score 35/100 — THIN_LIQUIDITY, HIGH_CHURN, MINT_AUTHORITY_ACTIVE, FREEZE_AUTHORITY_ACTIVE

Price $0.000224 · 24h -46.6% · volume $848K · liquidity $36K
- **THIN_LIQUIDITY:** only $36,471 of liquidity — even a modest sell can move the price violently or fail to exit
- **HIGH_CHURN:** 24h volume is 23x the pool's liquidity — churn this extreme often means wash trading or a crowd rushing the exit
- **MINT_AUTHORITY_ACTIVE:** the mint authority is still active on-chain — the creator can mint new supply at will and dilute every holder
- **FREEZE_AUTHORITY_ACTIVE:** the freeze authority is still active on-chain — the creator can freeze holder accounts and block selling
- On-chain (Solana RPC + CoinGecko token info): mint authority ACTIVE · freeze authority ACTIVE · top-10 holders 28% · GT score 75/100
- Verify: pool [J7SLUMCEDcFBZiXsJs2LzxNMhsW7Na4ywKEVLqyVhqvi](https://www.geckoterminal.com/solana/pools/J7SLUMCEDcFBZiXsJs2LzxNMhsW7Na4ywKEVLqyVhqvi) · mint [h649hRTwuLGWh68BzEq8EZqburVdLoiX8ckRcV3pump](https://www.geckoterminal.com/solana/tokens/h649hRTwuLGWh68BzEq8EZqburVdLoiX8ckRcV3pump)

### USELESS / SOL — score 35/100 — MINT_AUTHORITY_ACTIVE, FREEZE_AUTHORITY_ACTIVE

Price $0.083076 · 24h -2.9% · volume $476K · liquidity $2.4M
- **MINT_AUTHORITY_ACTIVE:** the mint authority is still active on-chain — the creator can mint new supply at will and dilute every holder
- **FREEZE_AUTHORITY_ACTIVE:** the freeze authority is still active on-chain — the creator can freeze holder accounts and block selling
- On-chain (Solana RPC + CoinGecko token info): mint authority ACTIVE · freeze authority ACTIVE · top-10 holders 39% · GT score 68/100
- Verify: pool [Q2sPHPdUWFMg7M7wwrQKLrn619cAucfRsmhVJffodSp](https://www.geckoterminal.com/solana/pools/Q2sPHPdUWFMg7M7wwrQKLrn619cAucfRsmhVJffodSp) · mint [Dz9mQ9NzkBcCsuGPFJ3r1bS4wgqKMHBPiVuniW8Mbonk](https://www.geckoterminal.com/solana/tokens/Dz9mQ9NzkBcCsuGPFJ3r1bS4wgqKMHBPiVuniW8Mbonk)

### BUCKY / SOL — score 34/100 — THIN_LIQUIDITY, BRAND_NEW

Price $0.000004 · 24h +132.2% · volume $85 · liquidity $3K
- **THIN_LIQUIDITY:** only $3,181 of liquidity — even a modest sell can move the price violently or fail to exit
- **BRAND_NEW:** pool is only 0.0h old — no track record; new pools are where most rug pulls happen
- Verify: pool [2LwsqDttVjQavFBU79giWm52x1VdwtmocTGdeY8H8ETx](https://www.geckoterminal.com/solana/pools/2LwsqDttVjQavFBU79giWm52x1VdwtmocTGdeY8H8ETx) · mint [GSbZQN9ouNfsbFmkMFY79V9R4KXZ51E6AbyZgzSspump](https://www.geckoterminal.com/solana/tokens/GSbZQN9ouNfsbFmkMFY79V9R4KXZ51E6AbyZgzSspump)

### JOSE / SOL — score 34/100 — THIN_LIQUIDITY, BRAND_NEW

Price $0.000051 · 24h +63.2% · volume $992 · liquidity $2K
- **THIN_LIQUIDITY:** only $1,798 of liquidity — even a modest sell can move the price violently or fail to exit
- **BRAND_NEW:** pool is only 0.0h old — no track record; new pools are where most rug pulls happen
- Verify: pool [8iaRyh2pSKu9N8vzEf5JXVAe9pP1nDmL8VuQoZN9Hgmn](https://www.geckoterminal.com/solana/pools/8iaRyh2pSKu9N8vzEf5JXVAe9pP1nDmL8VuQoZN9Hgmn) · mint [8sHRUCwD5Lc5mgSUrivsPjo7hmXTjJ9U9CNyGHAj4KRe](https://www.geckoterminal.com/solana/tokens/8sHRUCwD5Lc5mgSUrivsPjo7hmXTjJ9U9CNyGHAj4KRe)

### JOSE / SOL — score 33/100 — THIN_LIQUIDITY, BRAND_NEW

Price $0.000041 · 24h +49.9% · volume $1K · liquidity $2K
- **THIN_LIQUIDITY:** only $1,868 of liquidity — even a modest sell can move the price violently or fail to exit
- **BRAND_NEW:** pool is only 0.0h old — no track record; new pools are where most rug pulls happen
- Verify: pool [6VKq3jA8qp6R4evBisV8GwkejqQWCNEooLoVeY7Cmeny](https://www.geckoterminal.com/solana/pools/6VKq3jA8qp6R4evBisV8GwkejqQWCNEooLoVeY7Cmeny) · mint [3M7w4Pza5LreyAeQTtGq6rdDkt5vNvNwoSMw7CTdnikr](https://www.geckoterminal.com/solana/tokens/3M7w4Pza5LreyAeQTtGq6rdDkt5vNvNwoSMw7CTdnikr)

### Poppy / SOL — score 32/100 — THIN_LIQUIDITY, CRASH, HIGH_CHURN

Price $0.000065 · 24h -72.1% · volume $464K · liquidity $20K
- **THIN_LIQUIDITY:** only $19,632 of liquidity — even a modest sell can move the price violently or fail to exit
- **CRASH:** down -72% in 24h — falling-knife territory; something may be broken, exploited, or abandoned
- **HIGH_CHURN:** 24h volume is 24x the pool's liquidity — churn this extreme often means wash trading or a crowd rushing the exit
- Verify: pool [GR2Fb1RPzX6xqwFEx1TF3hNAuckDhxvG21Vqf2yNz5JL](https://www.geckoterminal.com/solana/pools/GR2Fb1RPzX6xqwFEx1TF3hNAuckDhxvG21Vqf2yNz5JL) · mint [6SjiDj8z9BrMdUCiYAYbJ4pqGM2ofpgWpKd8fuTG1qu8](https://www.geckoterminal.com/solana/tokens/6SjiDj8z9BrMdUCiYAYbJ4pqGM2ofpgWpKd8fuTG1qu8)

### LDR / SOL — score 32/100 — THIN_LIQUIDITY, OVERHEATED, HIGH_CHURN, MOMENTUM_DIVERGENCE, HOURLY_CHURN, BRAND_NEW

Price $0.000147 · 24h +544.5% · volume $639K · liquidity $26K
- **THIN_LIQUIDITY:** only $25,785 of liquidity — even a modest sell can move the price violently or fail to exit
- **OVERHEATED:** up +545% in 24h — parabolic moves like this usually retrace hard; late entries fund early exits
- **HIGH_CHURN:** 24h volume is 25x the pool's liquidity — churn this extreme often means wash trading or a crowd rushing the exit
- **MOMENTUM_DIVERGENCE:** down -36% in the last hour despite being up +545% over 24h — momentum is rolling over; the day's buyers are becoming the exit liquidity
- **HOURLY_CHURN:** the last hour alone traded 1.3x the pool's entire liquidity ($34,352 vs $25,785) — turnover this violent is bot/wash territory, and real exits get crushed
- **BRAND_NEW:** pool is only 7.1h old — no track record; new pools are where most rug pulls happen
- Verify: pool [BwmG7qfCbcLVMnJ2b2uNeUbYKkmbY4gXazSN4qRwL7LJ](https://www.geckoterminal.com/solana/pools/BwmG7qfCbcLVMnJ2b2uNeUbYKkmbY4gXazSN4qRwL7LJ) · mint [63SErNtBMa4oM2P2QFFu62YTzuNQCtxwBufH5rLHpump](https://www.geckoterminal.com/solana/tokens/63SErNtBMa4oM2P2QFFu62YTzuNQCtxwBufH5rLHpump)

### franksol / SOL — score 29/100 — THIN_LIQUIDITY, CRASH, HOURLY_CHURN, BRAND_NEW

Price $0.000000 · 24h -85.6% · volume $2K · liquidity $268
- **THIN_LIQUIDITY:** only $268 of liquidity — even a modest sell can move the price violently or fail to exit
- **CRASH:** down -86% in 24h — falling-knife territory; something may be broken, exploited, or abandoned
- **HOURLY_CHURN:** the last hour alone traded 6.1x the pool's entire liquidity ($1,622 vs $268) — turnover this violent is bot/wash territory, and real exits get crushed
- **BRAND_NEW:** pool is only 0.0h old — no track record; new pools are where most rug pulls happen
- Verify: pool [Hmfoqmb4xCKzTcwGCe1vSzSWdgZAAgG6ggAN2Vcjhzbm](https://www.geckoterminal.com/solana/pools/Hmfoqmb4xCKzTcwGCe1vSzSWdgZAAgG6ggAN2Vcjhzbm) · mint [3gm3qdAdNDwNQapqEXhhHxhdo3wbj9M9MrUQCbR6pump](https://www.geckoterminal.com/solana/tokens/3gm3qdAdNDwNQapqEXhhHxhdo3wbj9M9MrUQCbR6pump)

### BC / SOL — score 28/100 — THIN_LIQUIDITY, HOURLY_CHURN, BRAND_NEW

Price $0.000000 · 24h -49.3% · volume $2K · liquidity $817
- **THIN_LIQUIDITY:** only $817 of liquidity — even a modest sell can move the price violently or fail to exit
- **HOURLY_CHURN:** the last hour alone traded 1.9x the pool's entire liquidity ($1,589 vs $817) — turnover this violent is bot/wash territory, and real exits get crushed
- **BRAND_NEW:** pool is only 0.0h old — no track record; new pools are where most rug pulls happen
- Verify: pool [EBvLU2gq3sUz7SS569XwMaLWJQ8Trhczky5YoyX3AcYp](https://www.geckoterminal.com/solana/pools/EBvLU2gq3sUz7SS569XwMaLWJQ8Trhczky5YoyX3AcYp) · mint [5v3D7KiUVRzaEZmRoy48ycPK69mYqjufHWecDEe9pump](https://www.geckoterminal.com/solana/tokens/5v3D7KiUVRzaEZmRoy48ycPK69mYqjufHWecDEe9pump)

### TB / SOL — score 26/100 — THIN_LIQUIDITY, CRASH, HOURLY_CHURN, BRAND_NEW

Price $0.000000 · 24h -93.9% · volume $341 · liquidity $197
- **THIN_LIQUIDITY:** only $197 of liquidity — even a modest sell can move the price violently or fail to exit
- **CRASH:** down -94% in 24h — falling-knife territory; something may be broken, exploited, or abandoned
- **HOURLY_CHURN:** the last hour alone traded 1.7x the pool's entire liquidity ($341 vs $197) — turnover this violent is bot/wash territory, and real exits get crushed
- **BRAND_NEW:** pool is only 0.0h old — no track record; new pools are where most rug pulls happen
- Verify: pool [Gc8CGEMUfZk7VP9HX3b7pQodPCAtEutmiEtZd3P6srRs](https://www.geckoterminal.com/solana/pools/Gc8CGEMUfZk7VP9HX3b7pQodPCAtEutmiEtZd3P6srRs) · mint [DBA9q95YQv8QCnZu2i2knYPBkHdiL8pVXGmqckDrpump](https://www.geckoterminal.com/solana/tokens/DBA9q95YQv8QCnZu2i2knYPBkHdiL8pVXGmqckDrpump)

### Dog / TSLAx — score 18/100 — THIN_LIQUIDITY, HOURLY_CHURN, BRAND_NEW

Price $0.000003 · 24h -30.5% · volume $3K · liquidity $3K
- **THIN_LIQUIDITY:** only $2,672 of liquidity — even a modest sell can move the price violently or fail to exit
- **HOURLY_CHURN:** the last hour alone traded 1.1x the pool's entire liquidity ($2,934 vs $2,672) — turnover this violent is bot/wash territory, and real exits get crushed
- **BRAND_NEW:** pool is only 0.0h old — no track record; new pools are where most rug pulls happen
- Verify: pool [BeSs7DzeiBpstCUcRY6mgEeayL4RQqeqE5fx5zy7zduc](https://www.geckoterminal.com/solana/pools/BeSs7DzeiBpstCUcRY6mgEeayL4RQqeqE5fx5zy7zduc) · mint [FDLJPabDF5kqV8ApNYqaZ5odbV2mcmYPGFwsUXTiB4Zb](https://www.geckoterminal.com/solana/tokens/FDLJPabDF5kqV8ApNYqaZ5odbV2mcmYPGFwsUXTiB4Zb)

### GrenCAT / SOL — score 17/100 — THIN_LIQUIDITY, BRAND_NEW

Price $0.000002 · 24h +15.5% · volume $194 · liquidity $2K
- **THIN_LIQUIDITY:** only $1,615 of liquidity — even a modest sell can move the price violently or fail to exit
- **BRAND_NEW:** pool is only 0.0h old — no track record; new pools are where most rug pulls happen
- Verify: pool [5cD7p6iAAMyARxeYt6fM8nPoteLcvaUi3anQTRSnvm6T](https://www.geckoterminal.com/solana/pools/5cD7p6iAAMyARxeYt6fM8nPoteLcvaUi3anQTRSnvm6T) · mint [2nvfyXKG3HHm5CGqUwVcDk3jqBRWZWdBqj8SzK8fpump](https://www.geckoterminal.com/solana/tokens/2nvfyXKG3HHm5CGqUwVcDk3jqBRWZWdBqj8SzK8fpump)

### 67pigeon / SOL — score 17/100 — THIN_LIQUIDITY, HOURLY_CHURN, BRAND_NEW

Price $0.000002 · 24h -27.1% · volume $2K · liquidity $1K
- **THIN_LIQUIDITY:** only $1,474 of liquidity — even a modest sell can move the price violently or fail to exit
- **HOURLY_CHURN:** the last hour alone traded 1.1x the pool's entire liquidity ($1,577 vs $1,474) — turnover this violent is bot/wash territory, and real exits get crushed
- **BRAND_NEW:** pool is only 0.0h old — no track record; new pools are where most rug pulls happen
- Verify: pool [CrzS3PKg8mjwR5qYykCekJBpVv3ZT1SfeNNpFSgsFHEe](https://www.geckoterminal.com/solana/pools/CrzS3PKg8mjwR5qYykCekJBpVv3ZT1SfeNNpFSgsFHEe) · mint [743QaUTyvCZYgUmSp96Sgy2KJsHrV7cSEb3WyrMTpump](https://www.geckoterminal.com/solana/tokens/743QaUTyvCZYgUmSp96Sgy2KJsHrV7cSEb3WyrMTpump)

### math / SOL — score 15/100 — THIN_LIQUIDITY, BRAND_NEW

Price $0.000002 · 24h -22.7% · volume $1K · liquidity $1K
- **THIN_LIQUIDITY:** only $1,422 of liquidity — even a modest sell can move the price violently or fail to exit
- **BRAND_NEW:** pool is only 0.0h old — no track record; new pools are where most rug pulls happen
- Verify: pool [B4Px1e7yBRxd3DBJYBGQHtDh2nGRNd2CXnnrzkcasba4](https://www.geckoterminal.com/solana/pools/B4Px1e7yBRxd3DBJYBGQHtDh2nGRNd2CXnnrzkcasba4) · mint [S7RWtzvYjGRsEedtZr9nYvoQxqkpT1H6tMZzhsPP8aq](https://www.geckoterminal.com/solana/tokens/S7RWtzvYjGRsEedtZr9nYvoQxqkpT1H6tMZzhsPP8aq)

### att / SOL — score 13/100 — THIN_LIQUIDITY, CRASH, BRAND_NEW

Price $0.000001 · 24h -70.8% · volume $298 · liquidity $423
- **THIN_LIQUIDITY:** only $423 of liquidity — even a modest sell can move the price violently or fail to exit
- **CRASH:** down -71% in 24h — falling-knife territory; something may be broken, exploited, or abandoned
- **BRAND_NEW:** pool is only 0.0h old — no track record; new pools are where most rug pulls happen
- Verify: pool [7jWyCEZrcBjHrD9WqQC9HeQBaEREgMMgTnddfcuUFKRK](https://www.geckoterminal.com/solana/pools/7jWyCEZrcBjHrD9WqQC9HeQBaEREgMMgTnddfcuUFKRK) · mint [BtdgnZRiyuHHjSJRh9wxhjqree87eDnLdg6szct1pump](https://www.geckoterminal.com/solana/tokens/BtdgnZRiyuHHjSJRh9wxhjqree87eDnLdg6szct1pump)

### BITCAT / SOL — score 12/100 — THIN_LIQUIDITY, BRAND_NEW

Price $0.000025 · 24h +5.7% · volume $1K · liquidity $25K
- **THIN_LIQUIDITY:** only $24,991 of liquidity — even a modest sell can move the price violently or fail to exit
- **BRAND_NEW:** pool is only 0.0h old — no track record; new pools are where most rug pulls happen
- Verify: pool [FDeB8MCWJeqvDAK4Ve7PseBQpNxqJAKPBWnH4THB4tQY](https://www.geckoterminal.com/solana/pools/FDeB8MCWJeqvDAK4Ve7PseBQpNxqJAKPBWnH4THB4tQY) · mint [8bD65aH5FJB5ThqHi4s6Lypu8N6LZWW8GhPBHfp9D2Tt](https://www.geckoterminal.com/solana/tokens/8bD65aH5FJB5ThqHi4s6Lypu8N6LZWW8GhPBHfp9D2Tt)

### PUMPBALLS / Pumpball — score 11/100 — THIN_LIQUIDITY, BRAND_NEW

Price $0.000001 · 24h +6.1% · volume $303 · liquidity $1K
- **THIN_LIQUIDITY:** only $1,141 of liquidity — even a modest sell can move the price violently or fail to exit
- **BRAND_NEW:** pool is only 0.0h old — no track record; new pools are where most rug pulls happen
- Verify: pool [BEneH4CLg6rGC1ALhTECvPbiDwbFTW4vo66cmU96KzSX](https://www.geckoterminal.com/solana/pools/BEneH4CLg6rGC1ALhTECvPbiDwbFTW4vo66cmU96KzSX) · mint [74rxYbqNJq7DupX9FUL6Mtid7feMP36yujeVt7AKpump](https://www.geckoterminal.com/solana/tokens/74rxYbqNJq7DupX9FUL6Mtid7feMP36yujeVt7AKpump)

### Clownflare / NET — score 10/100 — THIN_LIQUIDITY, BRAND_NEW

Price $0.000002 · 24h +3.7% · volume $441 · liquidity $2K
- **THIN_LIQUIDITY:** only $2,016 of liquidity — even a modest sell can move the price violently or fail to exit
- **BRAND_NEW:** pool is only 0.0h old — no track record; new pools are where most rug pulls happen
- Verify: pool [81sMFJcyJ4E1NXcHLTRFcGrbmMaUybJYnjTvyqqsHRea](https://www.geckoterminal.com/solana/pools/81sMFJcyJ4E1NXcHLTRFcGrbmMaUybJYnjTvyqqsHRea) · mint [25TzjJXJitchFXSTxvBtpBC5K7VmfLMsEyKzWQjipurp](https://www.geckoterminal.com/solana/tokens/25TzjJXJitchFXSTxvBtpBC5K7VmfLMsEyKzWQjipurp)

### Fomoball / PUMP — score 9/100 — THIN_LIQUIDITY, BRAND_NEW

Price $0.000003 · 24h +4.2% · volume $385 · liquidity $3K
- **THIN_LIQUIDITY:** only $2,526 of liquidity — even a modest sell can move the price violently or fail to exit
- **BRAND_NEW:** pool is only 0.0h old — no track record; new pools are where most rug pulls happen
- Verify: pool [Hpv3rNh2XetHjbgwpXfB6eerKx3kvqknuEcZXV48Csro](https://www.geckoterminal.com/solana/pools/Hpv3rNh2XetHjbgwpXfB6eerKx3kvqknuEcZXV48Csro) · mint [BHhiPEsdFMP6Z4Kwpww5E82hHMYf4nsymoL64RQYsPhn](https://www.geckoterminal.com/solana/tokens/BHhiPEsdFMP6Z4Kwpww5E82hHMYf4nsymoL64RQYsPhn)

### SOLQUEEN / SOL — score 7/100 — THIN_LIQUIDITY, BRAND_NEW

Price $0.000001 · 24h -28.3% · volume $218 · liquidity $931
- **THIN_LIQUIDITY:** only $931 of liquidity — even a modest sell can move the price violently or fail to exit
- **BRAND_NEW:** pool is only 0.0h old — no track record; new pools are where most rug pulls happen
- Verify: pool [CwdPmbpPQZ4oY44ohYPuDK6qU26BTtu1w8sByxTsiMVR](https://www.geckoterminal.com/solana/pools/CwdPmbpPQZ4oY44ohYPuDK6qU26BTtu1w8sByxTsiMVR) · mint [24p9UzxiQwiTemq7kGiiB3snrd8myXSD7MZWZ1Capump](https://www.geckoterminal.com/solana/tokens/24p9UzxiQwiTemq7kGiiB3snrd8myXSD7MZWZ1Capump)

### $BWIZ / SOL — score 7/100 — THIN_LIQUIDITY, BRAND_NEW

Price $0.000001 · 24h -23.5% · volume $224 · liquidity $1K
- **THIN_LIQUIDITY:** only $1,070 of liquidity — even a modest sell can move the price violently or fail to exit
- **BRAND_NEW:** pool is only 0.0h old — no track record; new pools are where most rug pulls happen
- Verify: pool [CVxKZdSSeCGizXLpthrTgUidiYoXZ4cH5ZBgtJkCjcGB](https://www.geckoterminal.com/solana/pools/CVxKZdSSeCGizXLpthrTgUidiYoXZ4cH5ZBgtJkCjcGB) · mint [BEvLnFTmRBRoyfMTp8exDom75VQaBjEtiJJtu5Lrpump](https://www.geckoterminal.com/solana/tokens/BEvLnFTmRBRoyfMTp8exDom75VQaBjEtiJJtu5Lrpump)

### MATH / SOL — score 4/100 — THIN_LIQUIDITY, BRAND_NEW

Price $0.000002 · 24h +0.0% · volume $0 · liquidity $1K
- **THIN_LIQUIDITY:** only $1,377 of liquidity — even a modest sell can move the price violently or fail to exit
- **BRAND_NEW:** pool is only 0.0h old — no track record; new pools are where most rug pulls happen
- Verify: pool [DnhVDHu9qwTcSKPn3TCgjneoXnX3FFLjHuv5gTpZe6LU](https://www.geckoterminal.com/solana/pools/DnhVDHu9qwTcSKPn3TCgjneoXnX3FFLjHuv5gTpZe6LU) · mint [D22dx78hDJbehmgduGBJU27cHPMhnGkbykcXveWjpump](https://www.geckoterminal.com/solana/tokens/D22dx78hDJbehmgduGBJU27cHPMhnGkbykcXveWjpump)

### Oi / SOL — score 4/100 — THIN_LIQUIDITY, BRAND_NEW

Price $0.000002 · 24h -3.7% · volume $16 · liquidity $1K
- **THIN_LIQUIDITY:** only $1,326 of liquidity — even a modest sell can move the price violently or fail to exit
- **BRAND_NEW:** pool is only 0.0h old — no track record; new pools are where most rug pulls happen
- Verify: pool [HBQQutiuC5aY5XsNHd1d85fjzgtKCbQ3vZEoV8VvfDDT](https://www.geckoterminal.com/solana/pools/HBQQutiuC5aY5XsNHd1d85fjzgtKCbQ3vZEoV8VvfDDT) · mint [2yyTzjPfS2U2PySp8r826zxXWtiGreyHicuaQpqopump](https://www.geckoterminal.com/solana/tokens/2yyTzjPfS2U2PySp8r826zxXWtiGreyHicuaQpqopump)

## Full watchlist

| # | Token / Pool | Price | 24h | Volume 24h | Liquidity | Score | Flags | Links |
|---|---|---|---|---|---|---|---|---|
| 1 | Pumpball / SOL | $0.000007 | +214.8% | $20K | $4K | 59 | THIN_LIQUIDITY, HOURLY_CHURN, BRAND_NEW, MINT_AUTHORITY_ACTIVE, FREEZE_AUTHORITY_ACTIVE | [pool](https://www.geckoterminal.com/solana/pools/8WxZc8xy9xVkrzVpe38H3eyJukgQgoaFqFw3QcYMF6aG) |
| 2 | Portal (PORTAL) | $0.017877 | +36.7% | $56.5M | — | 58 | — | [CG](https://www.coingecko.com/en/coins/portal-2) |
| 3 | HumidiFi (WET) | $0.042713 | +36.6% | $17.0M | — | 56 | — | [CG](https://www.coingecko.com/en/coins/humidifi) |
| 4 | CLAUDIA / SOL | $0.015146 | +15.3% | $1.4M | $581K | 55 | MINT_AUTHORITY_ACTIVE, FREEZE_AUTHORITY_ACTIVE | [pool](https://www.geckoterminal.com/solana/pools/Fe7bpDYCs74GqiCUF14HwgUMToPKV1d9mDYVX5BTohFr) |
| 5 | ALM / SOL | $0.001067 | +1083.4% | $2.9M | $71K | 55 | THIN_LIQUIDITY, OVERHEATED, HIGH_CHURN, BRAND_NEW, MINT_AUTHORITY_ACTIVE, FREEZE_AUTHORITY_ACTIVE | [pool](https://www.geckoterminal.com/solana/pools/HCJQeigNKtXYAhtaTUnBQVdhePZcJ923xT1yijvhFVad) |
| 6 | SPCX / USDC | $133.29 | +2.0% | $4.0M | $2.4M | 54 | MINT_AUTHORITY_ACTIVE, FREEZE_AUTHORITY_ACTIVE | [pool](https://www.geckoterminal.com/solana/pools/FjuBy7jjf9DXj9d3R7cHpvcnoFW2iQxf7F7P3vqx4Jza) |
| 7 | LAURA / WBTC | $0.000307 | -2.8% | $503K | $51K | 52 | THIN_LIQUIDITY | [pool](https://www.geckoterminal.com/solana/pools/8XaK2NrSqHPvKPEAGb8emmzZn9iRQ2QPcxDcqT8picfW) |
| 8 | STONK / SOL | $0.061332 | +9.8% | $873K | $481K | 52 | MINT_AUTHORITY_ACTIVE, FREEZE_AUTHORITY_ACTIVE | [pool](https://www.geckoterminal.com/solana/pools/zxTpi4BtaWX3mgdAPoezkMD1hxx8CdeCfrqXMWvSCLX) |
| 9 | ApeCoin (APE) | $0.043717 | +1.6% | $40.7M | — | 52 | — | [CG](https://www.coingecko.com/en/coins/apecoin) |
| 10 | Bubblemaps (BMT) | $0.013324 | +4.5% | $13.9M | — | 51 | — | [CG](https://www.coingecko.com/en/coins/bubblemaps) |
| 11 | Vine (VINE) | $0.007314 | +8.2% | $13.0M | — | 51 | — | [CG](https://www.coingecko.com/en/coins/vine) |
| 12 | Coinbase xStock (COINX) | $102.40 | +3.6% | $11.3M | — | 51 | — | [CG](https://www.coingecko.com/en/coins/coinbase-xstock) |
| 13 | Solayer (LAYER) | $0.034402 | +3.2% | $11.5M | — | 50 | — | [CG](https://www.coingecko.com/en/coins/solayer) |
| 14 | BITCAT / SOL | $0.000488 | +76.5% | $1.7M | $49K | 49 | THIN_LIQUIDITY, HIGH_CHURN, HOURLY_CHURN, BRAND_NEW, MINT_AUTHORITY_ACTIVE, FREEZE_AUTHORITY_ACTIVE | [pool](https://www.geckoterminal.com/solana/pools/SwXRqtT7AwkwfVJSrHKcXXbeHY8GX9J89Ciqyb2aSp8) |
| 15 | Blip / WBTC | $0.000116 | -33.8% | $204K | $33K | 49 | THIN_LIQUIDITY | [pool](https://www.geckoterminal.com/solana/pools/2SsqUyn6b56CVFYPuntD7Yjz9XMZVVjEq6CFySjof46c) |
| 16 | Robinhood xStock (HOODX) | $70.72 | +0.6% | $10.3M | — | 49 | — | [CG](https://www.coingecko.com/en/coins/robinhood-xstock) |
| 17 | Coin98 (C98) | $0.007187 | -1.6% | $7.6M | — | 49 | — | [CG](https://www.coingecko.com/en/coins/coin98) |
| 18 | mihao / SOL | $0.002651 | -22.2% | $389K | $197K | 48 | MINT_AUTHORITY_ACTIVE, FREEZE_AUTHORITY_ACTIVE | [pool](https://www.geckoterminal.com/solana/pools/Ho1aSG6WGH1FfXdEHrK2f4Ggt1Hoxo9s5jcLMDqeyeBz) |
| 19 | STONK / SOL | $0.060456 | +10.9% | $1.2M | $1.0M | 48 | MINT_AUTHORITY_ACTIVE, FREEZE_AUTHORITY_ACTIVE | [pool](https://www.geckoterminal.com/solana/pools/AfrddTGYwCVEQB1gxCAhR8i48o6qtxYqksdVkeLudEhg) |
| 20 | Starknet (STRK) | $0.041992 | -20.7% | $186.9M | — | 48 | — | [CG](https://www.coingecko.com/en/coins/starknet) |
| 21 | FUNNY / SOL | $0.000472 | +34.9% | $46K | $45K | 46 | THIN_LIQUIDITY, MINT_AUTHORITY_ACTIVE, FREEZE_AUTHORITY_ACTIVE | [pool](https://www.geckoterminal.com/solana/pools/DNbigxWkHfPoV3e2VXgdAFD1vNHu1tkhNB7qBxYAUFgc) |
| 22 | FIGHT (FIGHT) | $0.024935 | +5.1% | $33.0M | — | 46 | — | [CG](https://www.coingecko.com/en/coins/fight-2) |
| 23 | iShares China Large-Cap ETF (Ondo Tokenized) (FXION) | $31.36 | -0.3% | $15.8M | — | 46 | — | [CG](https://www.coingecko.com/en/coins/ishares-china-large-cap-etf-ondo-tokenized) |
| 24 | ZAR Universal (ZARU) | $0.056664 | +1.0% | $3.5M | — | 46 | — | [CG](https://www.coingecko.com/en/coins/zar-universal) |
| 25 | Bonfida (FIDA) | $0.011379 | +6.2% | $8.7M | — | 45 | — | [CG](https://www.coingecko.com/en/coins/bonfida) |
| 26 | Act I The AI Prophecy (ACT) | $0.011680 | +1.0% | $8.6M | — | 44 | — | [CG](https://www.coingecko.com/en/coins/act-i-the-ai-prophecy) |
| 27 | Comedian (BAN) | $0.054871 | +41.4% | $13.0M | — | 43 | — | [CG](https://www.coingecko.com/en/coins/comedian) |
| 28 | FLOAT (FLOAT) | $0.001080 | -7.3% | $1.3M | — | 43 | — | [CG](https://www.coingecko.com/en/coins/float) |
| 29 | New XAI Gork (GORK) | $0.000345 | +9.8% | $1.8M | — | 42 | — | [CG](https://www.coingecko.com/en/coins/new-xai-gork) |
| 30 | OTC (OTC) | $0.001017 | -0.4% | $1.1M | — | 42 | — | [CG](https://www.coingecko.com/en/coins/otc) |
| 31 | CyberLeek (CYBERLEEK) | $0.000770 | +1.7% | $1.1M | — | 42 | — | [CG](https://www.coingecko.com/en/coins/cyberleek) |
| 32 | DacityCoin (DCTY) | $0.000600 | -12.5% | $837K | — | 42 | — | [CG](https://www.coingecko.com/en/coins/dacitycoin) |
| 33 | Trump Media & Technology Group Corp. Common Stock (Backpack Securities) (DJT) | $3.40 | -5.6% | $782K | — | 42 | — | [CG](https://www.coingecko.com/en/coins/trump-media-technology-group-corp-common-stock-backpack-securities) |
| 34 | Eli Lilly (Ondo Tokenized Stock) (LLYON) | $1,426.22 | +0.1% | $671K | — | 42 | — | [CG](https://www.coingecko.com/en/coins/eli-lilly-ondo-tokenized-stock) |
| 35 | SpaceX (Backpack Securities) (SPCX) | $133.34 | +2.8% | $8.6M | — | 41 | — | [CG](https://www.coingecko.com/en/coins/spacex-backpack-securities) |
| 36 | Direxion Daily Semi Bull 3X ETF (Ondo Tokenized) (SOXLON) | $32.13 | -9.2% | $1.3M | — | 41 | — | [CG](https://www.coingecko.com/en/coins/direxion-daily-semi-bull-3x-etf-ondo-tokenized) |
| 37 | Tesla (Backpack Securities) (TSLA) | $358.82 | -0.7% | $960K | — | 41 | — | [CG](https://www.coingecko.com/en/coins/tesla-backpack-securities) |
| 38 | AMC Entertainment (Backpack Securities) (AMC) | $3.26 | -0.4% | $718K | — | 41 | — | [CG](https://www.coingecko.com/en/coins/amc-entertainment-backpack-securities) |
| 39 | QI / SOL | $0.000551 | -11.7% | $130K | $82K | 40 | THIN_LIQUIDITY, MINT_AUTHORITY_ACTIVE, FREEZE_AUTHORITY_ACTIVE | [pool](https://www.geckoterminal.com/solana/pools/cb4GFRgEitfu5qtxfRMiqzsaVPwgbD3HEor4cs2jFpn) |
| 40 | Wormhole Bridged HYPE (HYPE) | $62.75 | +5.2% | $21.7M | — | 40 | — | [CG](https://www.coingecko.com/en/coins/wormhole-bridged-hype) |
| 41 | Official Trump (TRUMP) | $0.747080 | -1.6% | $58.8M | — | 39 | — | [CG](https://www.coingecko.com/en/coins/official-trump) |
| 42 | Starpower (STAR) | $0.033618 | +5.5% | $7.1M | — | 39 | — | [CG](https://www.coingecko.com/en/coins/starpower) |
| 43 | CATE / SOL | $0.021125 | +11.8% | $538K | $1.3M | 38 | MINT_AUTHORITY_ACTIVE, FREEZE_AUTHORITY_ACTIVE | [pool](https://www.geckoterminal.com/solana/pools/HMzvsEEmtzHhvZNw9uwbaG85HCTmFnkbhzUx16cy7ca3) |
| 44 | Pudgy Penguins (PENGU) | $0.003360 | -1.5% | $45.8M | — | 38 | — | [CG](https://www.coingecko.com/en/coins/pudgy-penguins) |
| 45 | WOO (WOO) | $0.009493 | +7.6% | $7.0M | — | 38 | — | [CG](https://www.coingecko.com/en/coins/woo-network) |
| 46 | Just a chill guy (CHILLGUY) | $0.007004 | -4.4% | $3.9M | — | 38 | — | [CG](https://www.coingecko.com/en/coins/chill-guy) |
| 47 | AMD (Ondo Tokenized Stock) (AMDON) | $416.78 | -5.2% | $1.6M | — | 38 | — | [CG](https://www.coingecko.com/en/coins/amd-ondo-tokenized-stock) |
| 48 | AI Frontier (FRONTIER) | $0.784210 | -0.4% | $1.6M | — | 38 | — | [CG](https://www.coingecko.com/en/coins/ai-frontier) |
| 49 | Bluzo (BLZ) | $0.002059 | +0.3% | $1.4M | — | 38 | — | [CG](https://www.coingecko.com/en/coins/bluzo) |
| 50 | dogwifhat (WIF) | $0.117513 | -5.4% | $28.3M | — | 37 | — | [CG](https://www.coingecko.com/en/coins/dogwifcoin) |
| 51 | World Liberty Financial (WLFI) | $0.007479 | +2.6% | $25.6M | — | 37 | — | [CG](https://www.coingecko.com/en/coins/world-liberty-financial) |
| 52 | Jito Staked SOL (JITOSOL) | $81.42 | +3.3% | $12.3M | — | 37 | — | [CG](https://www.coingecko.com/en/coins/jito-staked-sol) |
| 53 | Ethena Staked USDe (SUSDE) | $1.26 | +0.0% | $6.1M | — | 37 | — | [CG](https://www.coingecko.com/en/coins/ethena-staked-usde) |
| 54 | Tensor (TNSR) | $0.014503 | -0.7% | $5.1M | — | 37 | — | [CG](https://www.coingecko.com/en/coins/tensor) |
| 55 | Fluent (BLEND) | $0.037783 | +1.3% | $3.8M | — | 37 | — | [CG](https://www.coingecko.com/en/coins/fluent-network) |
| 56 | Swarms (SWARMS) | $0.006460 | +6.3% | $3.4M | — | 37 | — | [CG](https://www.coingecko.com/en/coins/swarms) |
| 57 | Zeus Network (ZEUS) | $0.003958 | -1.5% | $2.2M | — | 37 | — | [CG](https://www.coingecko.com/en/coins/zeus-network) |
| 58 | Corn (CORN) | $0.003799 | +1.2% | $1.3M | — | 37 | — | [CG](https://www.coingecko.com/en/coins/corn-3) |
| 59 | RUMORS / SOL | $0.000044 | +81.7% | $3.0M | $16K | 36 | THIN_LIQUIDITY, HIGH_CHURN, BRAND_NEW, MINT_AUTHORITY_ACTIVE, FREEZE_AUTHORITY_ACTIVE | [pool](https://www.geckoterminal.com/solana/pools/FktzPPXejbQLNhbBQdqJyJbhmwMmcykzzMuLBpk5X7Gb) |
| 60 | Re Protocol reUSD (REUSD) | $1.12 | -0.0% | $20.6M | — | 36 | — | [CG](https://www.coingecko.com/en/coins/re-protocol-reusd) |
| 61 | OmniBridge Bridged Zcash (Solana) (ZEC) | $787.74 | +4.2% | $17.9M | — | 36 | — | [CG](https://www.coingecko.com/en/coins/omnibridge-bridged-zcash-solana) |
| 62 | WalletConnect Token (WCT) | $0.024866 | -2.8% | $5.6M | — | 36 | — | [CG](https://www.coingecko.com/en/coins/connect-token-wct) |
| 63 | Jupiter Perpetuals Liquidity Provider Token (JLP) | $3.36 | +2.1% | $4.9M | — | 36 | — | [CG](https://www.coingecko.com/en/coins/jupiter-perpetuals-liquidity-provider-token) |
| 64 | syrupUSDC (SYRUPUSDC) | $1.20 | +0.1% | $4.4M | — | 36 | — | [CG](https://www.coingecko.com/en/coins/syrupusdc) |
| 65 | Binance Staked SOL (BNSOL) | $70.76 | +3.4% | $959K | — | 36 | — | [CG](https://www.coingecko.com/en/coins/binance-staked-sol) |
| 66 | OP_CAT (OPCAT) | $0.001197 | — | $779K | — | 36 | — | [CG](https://www.coingecko.com/en/coins/op_cat) |
| 67 | Jimothy The Raccoon (JIMOTHY) | $0.001070 | +0.3% | $766K | — | 36 | — | [CG](https://www.coingecko.com/en/coins/jimothy-the-raccoon) |
| 68 | LIANG / SOL | $0.000224 | -46.6% | $848K | $36K | 35 | THIN_LIQUIDITY, HIGH_CHURN, MINT_AUTHORITY_ACTIVE, FREEZE_AUTHORITY_ACTIVE | [pool](https://www.geckoterminal.com/solana/pools/J7SLUMCEDcFBZiXsJs2LzxNMhsW7Na4ywKEVLqyVhqvi) |
| 69 | USELESS / SOL | $0.083076 | -2.9% | $476K | $2.4M | 35 | MINT_AUTHORITY_ACTIVE, FREEZE_AUTHORITY_ACTIVE | [pool](https://www.geckoterminal.com/solana/pools/Q2sPHPdUWFMg7M7wwrQKLrn619cAucfRsmhVJffodSp) |
| 70 | Grass (GRASS) | $0.280660 | -2.0% | $12.8M | — | 35 | — | [CG](https://www.coingecko.com/en/coins/grass) |
| 71 | Raydium (RAY) | $1.19 | -1.7% | $12.5M | — | 35 | — | [CG](https://www.coingecko.com/en/coins/raydium) |
| 72 | Bybit Staked SOL (BBSOL) | $73.25 | +3.2% | $11.3M | — | 35 | — | [CG](https://www.coingecko.com/en/coins/bybit-staked-sol) |
| 73 | Pyth Network (PYTH) | $0.041785 | -1.5% | $11.1M | — | 35 | — | [CG](https://www.coingecko.com/en/coins/pyth-network) |
| 74 | Bless (BLESS) | $0.016962 | +0.4% | $8.5M | — | 35 | — | [CG](https://www.coingecko.com/en/coins/bless-2) |
| 75 | Rootstock Infrastructure Framework (RIF) | $0.036357 | +7.9% | $7.5M | — | 35 | — | [CG](https://www.coingecko.com/en/coins/rif-token) |
| 76 | Peanut the Squirrel (PNUT) | $0.023883 | -2.7% | $7.5M | — | 35 | — | [CG](https://www.coingecko.com/en/coins/peanut-the-squirrel) |
| 77 | Claudia (CLAUDIA) | $0.015275 | +14.7% | $3.8M | — | 35 | — | [CG](https://www.coingecko.com/en/coins/claudia-2) |
| 78 | Atletico Madrid Fan Token (ATM) | $0.700805 | +1.5% | $3.1M | — | 35 | — | [CG](https://www.coingecko.com/en/coins/atletico-madrid) |
| 79 | Drift Protocol (DRIFT) | $0.007522 | -5.8% | $2.7M | — | 35 | — | [CG](https://www.coingecko.com/en/coins/drift-protocol) |
| 80 | Gunz (GUN) | $0.001134 | -2.4% | $2.4M | — | 35 | — | [CG](https://www.coingecko.com/en/coins/gunz) |
| 81 | Foxsy AI (FOXSY) | $0.001882 | -4.5% | $1.4M | — | 35 | — | [CG](https://www.coingecko.com/en/coins/foxsy-ai) |
| 82 | XIIID (XIIID) | $0.002758 | +1.0% | $1.1M | — | 35 | — | [CG](https://www.coingecko.com/en/coins/xiiid) |
| 83 | Jupiter Staked SOL (JUPSOL) | $75.70 | +3.1% | $1.1M | — | 35 | — | [CG](https://www.coingecko.com/en/coins/jupiter-staked-sol) |
| 84 | TEH EPIK DUCK (EPIK) | $0.001304 | -0.1% | $699K | — | 35 | — | [CG](https://www.coingecko.com/en/coins/teh-epik-duck) |
| 85 | BUCKY / SOL | $0.000004 | +132.2% | $85 | $3K | 34 | THIN_LIQUIDITY, BRAND_NEW | [pool](https://www.geckoterminal.com/solana/pools/2LwsqDttVjQavFBU79giWm52x1VdwtmocTGdeY8H8ETx) |
| 86 | JOSE / SOL | $0.000051 | +63.2% | $992 | $2K | 34 | THIN_LIQUIDITY, BRAND_NEW | [pool](https://www.geckoterminal.com/solana/pools/8iaRyh2pSKu9N8vzEf5JXVAe9pP1nDmL8VuQoZN9Hgmn) |
| 87 | Bonk (BONK) | $0.000002 | -1.0% | $16.2M | — | 34 | — | [CG](https://www.coingecko.com/en/coins/bonk) |
| 88 | Virtuals Protocol (VIRTUAL) | $0.266414 | -1.0% | $11.6M | — | 34 | — | [CG](https://www.coingecko.com/en/coins/virtual-protocol) |
| 89 | Wormhole (W) | $0.007280 | -1.6% | $9.5M | — | 34 | — | [CG](https://www.coingecko.com/en/coins/wormhole) |
| 90 | Alphabet Class A (Ondo Tokenized Stock) (GOOGLON) | $283.43 | -2.6% | $6.0M | — | 34 | — | [CG](https://www.coingecko.com/en/coins/alphabet-class-a-ondo-tokenized-stock) |
| 91 | SOON (SOON) | $0.224853 | +2.6% | $4.9M | — | 34 | — | [CG](https://www.coingecko.com/en/coins/soon-2) |
| 92 | tBTC (TBTC) | $49,460.00 | +3.8% | $4.2M | — | 34 | — | [CG](https://www.coingecko.com/en/coins/tbtc) |
| 93 | HOME (HOME) | $0.003584 | +8.3% | $3.6M | — | 34 | — | [CG](https://www.coingecko.com/en/coins/home) |
| 94 | Lombard BTC (LBTC) | $49,552.00 | +3.8% | $3.5M | — | 34 | — | [CG](https://www.coingecko.com/en/coins/lombard-staked-btc) |
| 95 | Hastra PRIME (PRIME) | $1.07 | +0.0% | $1.3M | — | 34 | — | [CG](https://www.coingecko.com/en/coins/hastra-prime) |
| 96 | JOSE / SOL | $0.000041 | +49.9% | $1K | $2K | 33 | THIN_LIQUIDITY, BRAND_NEW | [pool](https://www.geckoterminal.com/solana/pools/6VKq3jA8qp6R4evBisV8GwkejqQWCNEooLoVeY7Cmeny) |
| 97 | Chiliz (CHZ) | $0.007160 | -2.1% | $10.3M | — | 33 | — | [CG](https://www.coingecko.com/en/coins/chiliz) |
| 98 | NVIDIA xStock (NVDAX) | $132.00 | -0.8% | $10.1M | — | 33 | — | [CG](https://www.coingecko.com/en/coins/nvidia-xstock) |
| 99 | Jito (JTO) | $0.154444 | -3.5% | $9.8M | — | 33 | — | [CG](https://www.coingecko.com/en/coins/jito-governance-token) |
| 100 | GALA (GALA) | $0.001167 | -4.3% | $9.5M | — | 33 | — | [CG](https://www.coingecko.com/en/coins/gala) |
| 101 | Fartcoin (FARTCOIN) | $0.057844 | -4.0% | $8.9M | — | 33 | — | [CG](https://www.coingecko.com/en/coins/fartcoin) |
| 102 | Zebec Network (ZBCN) | $0.001342 | -0.4% | $7.5M | — | 33 | — | [CG](https://www.coingecko.com/en/coins/zebec-network) |
| 103 | BOOK OF MEME (BOME) | $0.000419 | -3.9% | $7.5M | — | 33 | — | [CG](https://www.coingecko.com/en/coins/book-of-meme) |
| 104 | Invesco QQQ ETF (Ondo Tokenized ETF) (QQQON) | $648.25 | -0.1% | $6.7M | — | 33 | — | [CG](https://www.coingecko.com/en/coins/invesco-qqq-etf-ondo-tokenized-etf) |
| 105 | Meteora (MET) | $0.165608 | +1.6% | $6.2M | — | 33 | — | [CG](https://www.coingecko.com/en/coins/meteora) |
| 106 | Circle xStock (CRCLX) | $48.15 | +4.4% | $5.9M | — | 33 | — | [CG](https://www.coingecko.com/en/coins/circle-xstock) |
| 107 | Zerebro (ZEREBRO) | $0.023101 | -0.0% | $5.3M | — | 33 | — | [CG](https://www.coingecko.com/en/coins/zerebro) |
| 108 | Popcat (POPCAT) | $0.025111 | +2.8% | $4.6M | — | 33 | — | [CG](https://www.coingecko.com/en/coins/popcat) |
| 109 | Apple xStock (AAPLX) | $353.84 | +1.3% | $4.3M | — | 33 | — | [CG](https://www.coingecko.com/en/coins/apple-xstock) |
| 110 | Solstice (SLX) | $0.023255 | +0.4% | $4.1M | — | 33 | — | [CG](https://www.coingecko.com/en/coins/solstice) |
| 111 | STONK (STONK) | $0.060880 | +8.8% | $3.6M | — | 33 | — | [CG](https://www.coingecko.com/en/coins/stonk-3) |
| 112 | OnRe Tokenized Reinsurance (ONYC) | $1.17 | -0.1% | $3.6M | — | 33 | — | [CG](https://www.coingecko.com/en/coins/onyc) |
| 113 | Collector Crypt (CARDS) | $0.136576 | +2.6% | $3.2M | — | 33 | — | [CG](https://www.coingecko.com/en/coins/collector-crypt) |
| 114 | SPX6900 (SPX) | $0.258184 | -1.1% | $3.2M | — | 33 | — | [CG](https://www.coingecko.com/en/coins/spx6900) |
| 115 | Doodles (DOOD) | $0.001059 | -6.3% | $3.0M | — | 33 | — | [CG](https://www.coingecko.com/en/coins/doodles) |
| 116 | Ava AI (AVA) | $0.007986 | -4.1% | $3.0M | — | 33 | — | [CG](https://www.coingecko.com/en/coins/ava-ai) |
| 117 | AS Roma Fan Token (ASR) | $0.592734 | +0.6% | $2.1M | — | 33 | — | [CG](https://www.coingecko.com/en/coins/as-roma-fan-token) |
| 118 | Palantir Technologies (Ondo Tokenized Stock) (PLTRON) | $182.15 | +1.5% | $1.5M | — | 33 | — | [CG](https://www.coingecko.com/en/coins/palantir-technologies-ondo-tokenized-stock) |
| 119 | Fwog (FWOG) | $0.002671 | +4.0% | $1.2M | — | 33 | — | [CG](https://www.coingecko.com/en/coins/fwog) |
| 120 | Marinade Staked SOL (MSOL) | $87.86 | +3.2% | $1.1M | — | 33 | — | [CG](https://www.coingecko.com/en/coins/msol) |
| 121 | Jotchua (JOTCHUA) | $0.001258 | -8.4% | $692K | — | 33 | — | [CG](https://www.coingecko.com/en/coins/jotchua) |
| 122 | Poppy / SOL | $0.000065 | -72.1% | $464K | $20K | 32 | THIN_LIQUIDITY, CRASH, HIGH_CHURN | [pool](https://www.geckoterminal.com/solana/pools/GR2Fb1RPzX6xqwFEx1TF3hNAuckDhxvG21Vqf2yNz5JL) |
| 123 | LDR / SOL | $0.000147 | +544.5% | $639K | $26K | 32 | THIN_LIQUIDITY, OVERHEATED, HIGH_CHURN, MOMENTUM_DIVERGENCE, HOURLY_CHURN, BRAND_NEW | [pool](https://www.geckoterminal.com/solana/pools/BwmG7qfCbcLVMnJ2b2uNeUbYKkmbY4gXazSN4qRwL7LJ) |
| 124 | ACT / SOL | $0.011655 | +1.4% | $288K | $1.2M | 32 | — | [pool](https://www.geckoterminal.com/solana/pools/B4PHSkL6CeZbxVqm1aUPQuVpc5ERFcaZj7u9dhtphmVX) |
| 125 | Useless Coin (USELESS) | $0.083213 | -3.2% | $8.0M | — | 32 | — | [CG](https://www.coingecko.com/en/coins/useless-3) |
| 126 | Basic Attention (BAT) | $0.057616 | -3.3% | $7.9M | — | 32 | — | [CG](https://www.coingecko.com/en/coins/basic-attention-token) |
| 127 | Tesla xStock (TSLAX) | $359.71 | -0.8% | $7.1M | — | 32 | — | [CG](https://www.coingecko.com/en/coins/tesla-xstock) |
| 128 | Orca (ORCA) | $1.04 | -2.5% | $6.3M | — | 32 | — | [CG](https://www.coingecko.com/en/coins/orca) |
| 129 | USD.AI (CHIP) | $0.019740 | -5.5% | $5.6M | — | 32 | — | [CG](https://www.coingecko.com/en/coins/chip-2) |
| 130 | Bio Protocol (BIO) | $0.012258 | -1.5% | $5.5M | — | 32 | — | [CG](https://www.coingecko.com/en/coins/bio-protocol) |
| 131 | ORDI (ORDI) | $2.26 | -0.6% | $5.1M | — | 32 | — | [CG](https://www.coingecko.com/en/coins/ordinals) |
| 132 | SpaceX xStock (SPCXX) | $133.22 | +2.3% | $4.9M | — | 32 | — | [CG](https://www.coingecko.com/en/coins/spacex-xstocks) |
| 133 | Alphabet xStock (GOOGLX) | $284.08 | -2.5% | $4.5M | — | 32 | — | [CG](https://www.coingecko.com/en/coins/alphabet-xstock) |
| 134 | Melania Meme (MELANIA) | $0.043751 | -1.6% | $4.5M | — | 32 | — | [CG](https://www.coingecko.com/en/coins/melania-meme) |
| 135 | AVA (Travala) (AVA) | $0.198966 | -0.6% | $4.2M | — | 32 | — | [CG](https://www.coingecko.com/en/coins/concierge-io) |
| 136 | Arcium (ARX) | $0.176977 | +4.6% | $3.8M | — | 32 | — | [CG](https://www.coingecko.com/en/coins/arcium) |
| 137 | Kamino (KMNO) | $0.018869 | -2.5% | $3.7M | — | 32 | — | [CG](https://www.coingecko.com/en/coins/kamino) |
| 138 | Zama (ZAMA) | $0.042357 | -6.7% | $3.3M | — | 32 | — | [CG](https://www.coingecko.com/en/coins/zama) |
| 139 | Billions Network (BILL) | $0.003976 | +0.6% | $3.1M | — | 32 | — | [CG](https://www.coingecko.com/en/coins/billions-network) |
| 140 | ChainGPT (CGPT) | $0.009918 | -6.5% | $2.9M | — | 32 | — | [CG](https://www.coingecko.com/en/coins/chaingpt) |
| 141 | GRIFFAIN (GRIFFAIN) | $0.008423 | -1.6% | $2.8M | — | 32 | — | [CG](https://www.coingecko.com/en/coins/griffain) |
| 142 | DoubleZero (2Z) | $0.013693 | +4.1% | $2.4M | — | 32 | — | [CG](https://www.coingecko.com/en/coins/doublezero) |
| 143 | Backpack (BP) | $0.645336 | +1.1% | $2.4M | — | 32 | — | [CG](https://www.coingecko.com/en/coins/backpack) |
| 144 | MicroStrategy xStock (MSTRX) | $67.63 | +3.7% | $2.3M | — | 32 | — | [CG](https://www.coingecko.com/en/coins/microstrategy-xstock) |
| 145 | Circle Internet Group (Ondo Tokenized Stock) (CRCLON) | $48.05 | +3.8% | $1.5M | — | 32 | — | [CG](https://www.coingecko.com/en/coins/circle-internet-group-ondo-tokenized-stock) |
| 146 | Alibaba (Ondo Tokenized Stock) (BABAON) | $87.58 | +0.1% | $973K | — | 32 | — | [CG](https://www.coingecko.com/en/coins/alibaba-ondo-tokenized-stock) |
| 147 | Sport.fun (FUN) | $0.010056 | +4.6% | $822K | — | 32 | — | [CG](https://www.coingecko.com/en/coins/football-fun) |
| 148 | Kled AI (KLED) | $0.014003 | +28.0% | $797K | — | 32 | — | [CG](https://www.coingecko.com/en/coins/kled-ai) |
| 149 | SI / NVDAx | $0.015765 | +1.0% | $146K | $482K | 31 | — | [pool](https://www.geckoterminal.com/solana/pools/B4VFURUHHzyt8YzBGBV9jiarBvjh1EbMAbRNBnNqaxUD) |
| 150 | SP500 xStock (SPYX) | $721.93 | -0.3% | $4.8M | — | 31 | — | [CG](https://www.coingecko.com/en/coins/sp500-xstock) |
| 151 | Aethir (ATH) | $0.002839 | -2.6% | $4.5M | — | 31 | — | [CG](https://www.coingecko.com/en/coins/aethir) |
| 152 | io.net (IO) | $0.069473 | -0.9% | $4.1M | — | 31 | — | [CG](https://www.coingecko.com/en/coins/io) |
| 153 | GMT (GMT) | $0.004369 | -3.1% | $3.3M | — | 31 | — | [CG](https://www.coingecko.com/en/coins/stepn) |
| 154 | OKX Wrapped BTC (XBTC) | $49,415.00 | +3.8% | $3.2M | — | 31 | — | [CG](https://www.coingecko.com/en/coins/okx-wrapped-btc) |
| 155 | SPDR Gold Shares (Ondo Tokenized) (GLDON) | $346.50 | +2.6% | $2.1M | — | 31 | — | [CG](https://www.coingecko.com/en/coins/spdr-gold-shares-ondo-tokenized) |
| 156 | Seeker (SKR) | $0.008803 | +0.5% | $1.8M | — | 31 | — | [CG](https://www.coingecko.com/en/coins/seeker) |
| 157 | Tether Gold Tokens (XAUT0) | $3,759.03 | +0.3% | $1.5M | — | 31 | — | [CG](https://www.coingecko.com/en/coins/tether-gold-tokens) |
| 158 | McDonald's xStock (MCDX) | $288.91 | +1.2% | $823K | — | 31 | — | [CG](https://www.coingecko.com/en/coins/mcdonald-s-xstock) |
| 159 | Atlantis Coin (ATC) | $3,906.36 | +0.2% | $7.9M | — | 30 | — | [CG](https://www.coingecko.com/en/coins/atlantis-coin-2) |
| 160 | Sushi (SUSHI) | $0.121466 | -2.7% | $3.4M | — | 30 | — | [CG](https://www.coingecko.com/en/coins/sushi) |
| 161 | Tesla (Ondo Tokenized Stock) (TSLAON) | $359.43 | -0.8% | $3.1M | — | 30 | — | [CG](https://www.coingecko.com/en/coins/tesla-ondo-tokenized-stock) |
| 162 | Anthropic xStock (ANTX) | $116.14 | -0.1% | $3.0M | — | 30 | — | [CG](https://www.coingecko.com/en/coins/anthropic-xstock) |
| 163 | NVIDIA (Ondo Tokenized Stock) (NVDAON) | $131.78 | -1.5% | $2.9M | — | 30 | — | [CG](https://www.coingecko.com/en/coins/nvidia-ondo-tokenized-stock) |
| 164 | Moonbirds (BIRB) | $0.058810 | -0.8% | $2.8M | — | 30 | — | [CG](https://www.coingecko.com/en/coins/moonbirds) |
| 165 | Jelly-My-Jelly (JELLYJELLY) | $0.041824 | -4.4% | $2.5M | — | 30 | — | [CG](https://www.coingecko.com/en/coins/jelly-my-jelly) |
| 166 | Amazon xStock (AMZNX) | $258.32 | +0.6% | $2.5M | — | 30 | — | [CG](https://www.coingecko.com/en/coins/amazon-xstock) |
| 167 | Meta xStock (METAX) | $658.83 | -1.3% | $2.1M | — | 30 | — | [CG](https://www.coingecko.com/en/coins/meta-xstock) |
| 168 | deBridge (DBR) | $0.012878 | -3.4% | $1.4M | — | 30 | — | [CG](https://www.coingecko.com/en/coins/debridge) |
| 169 | AITECH Cloud Network (ACN) | $0.002294 | +0.9% | $1.3M | — | 30 | — | [CG](https://www.coingecko.com/en/coins/solidus-aitech) |
| 170 | Non-Playable Coin (NPC) | $0.008814 | +1.9% | $1.2M | — | 30 | — | [CG](https://www.coingecko.com/en/coins/non-playable-coin) |
| 171 | Nasdaq xStock (QQQX) | $646.85 | -0.3% | $1.2M | — | 30 | — | [CG](https://www.coingecko.com/en/coins/nasdaq-xstock) |
| 172 | Fluid (FLUID) | $1.08 | +1.4% | $1.2M | — | 30 | — | [CG](https://www.coingecko.com/en/coins/instadapp) |
| 173 | Etchy (ETCHY) | $0.003364 | — | $1.1M | — | 30 | — | [CG](https://www.coingecko.com/en/coins/etchy) |
| 174 | SPDR S&P 500 ETF (Ondo Tokenized ETF) (SPYON) | $723.67 | -0.4% | $1.1M | — | 30 | — | [CG](https://www.coingecko.com/en/coins/spdr-s-p-500-etf-ondo-tokenized-etf) |
| 175 | Macropod (AUDM) | $0.658176 | +0.3% | $815K | — | 30 | — | [CG](https://www.coingecko.com/en/coins/macropod) |
| 176 | Gamestop xStock (GMEX) | $24.03 | -6.1% | $810K | — | 30 | — | [CG](https://www.coingecko.com/en/coins/gamestop-xstock) |
| 177 | QuStream (QST) | $0.002005 | -16.8% | $803K | — | 30 | — | [CG](https://www.coingecko.com/en/coins/qustream) |
| 178 | Buttcoin (BUTTCOIN) | $0.004666 | +19.5% | $767K | — | 30 | — | [CG](https://www.coingecko.com/en/coins/buttcoin-7) |
| 179 | franksol / SOL | $0.000000 | -85.6% | $2K | $268 | 29 | THIN_LIQUIDITY, CRASH, HOURLY_CHURN, BRAND_NEW | [pool](https://www.geckoterminal.com/solana/pools/Hmfoqmb4xCKzTcwGCe1vSzSWdgZAAgG6ggAN2Vcjhzbm) |
| 180 | Moo Deng (MOODENG) | $0.026470 | -2.1% | $2.5M | — | 29 | — | [CG](https://www.coingecko.com/en/coins/moo-deng) |
| 181 | Magic Eden (ME) | $0.028002 | -5.0% | $2.0M | — | 29 | — | [CG](https://www.coingecko.com/en/coins/magic-eden) |
| 182 | AI Rig Complex (ARC) | $0.028816 | -7.4% | $2.0M | — | 29 | — | [CG](https://www.coingecko.com/en/coins/ai-rig-complex) |
| 183 | Threshold Network (T) | $0.003195 | +1.9% | $1.9M | — | 29 | — | [CG](https://www.coingecko.com/en/coins/threshold-network-token) |
| 184 | Perle (PRL) | $0.054773 | -4.1% | $1.8M | — | 29 | — | [CG](https://www.coingecko.com/en/coins/perle) |
| 185 | Huma Finance (HUMA) | $0.005153 | -3.5% | $1.8M | — | 29 | — | [CG](https://www.coingecko.com/en/coins/huma-finance) |
| 186 | aixbt (AIXBT) | $0.010321 | -2.1% | $1.7M | — | 29 | — | [CG](https://www.coingecko.com/en/coins/aixbt) |
| 187 | Helium (HNT) | $0.185031 | -1.9% | $1.6M | — | 29 | — | [CG](https://www.coingecko.com/en/coins/helium) |
| 188 | Super Inu (SI) | $0.015852 | -0.7% | $1.6M | — | 29 | — | [CG](https://www.coingecko.com/en/coins/super-inu-2) |
| 189 | PONKE (PONKE) | $0.010759 | -4.3% | $1.5M | — | 29 | — | [CG](https://www.coingecko.com/en/coins/ponke) |
| 190 | Unitas (UP) | $0.127636 | -20.6% | $1.5M | — | 29 | — | [CG](https://www.coingecko.com/en/coins/unitas) |
| 191 | Alchemist AI (ALCH) | $0.021618 | -0.2% | $1.5M | — | 29 | — | [CG](https://www.coingecko.com/en/coins/alchemist-ai) |
| 192 | Microsoft (Ondo Tokenized Stock) (MSFTON) | $464.02 | +0.6% | $1.3M | — | 29 | — | [CG](https://www.coingecko.com/en/coins/microsoft-ondo-tokenized-stock) |
| 193 | Baby Doge Coin (BABYDOGE) | $0.000000 | +1.0% | $1.3M | — | 29 | — | [CG](https://www.coingecko.com/en/coins/baby-doge-coin) |
| 194 | Broadcom (Ondo Tokenized Stock) (AVGOON) | $309.92 | -1.2% | $1.3M | — | 29 | — | [CG](https://www.coingecko.com/en/coins/broadcom-ondo-tokenized-stock) |
| 195 | Micron Technology (Backpack Securities) (MU) | $663.19 | -4.2% | $1.2M | — | 29 | — | [CG](https://www.coingecko.com/en/coins/micron-technology-backpack-securities) |
| 196 | MicroStrategy (Ondo Tokenized Stock) (MSTRON) | $67.54 | +3.7% | $1.2M | — | 29 | — | [CG](https://www.coingecko.com/en/coins/microstrategy-ondo-tokenized-stock) |
| 197 | FC Barcelona Fan Token (BAR) | $0.163681 | -1.3% | $1.2M | — | 29 | — | [CG](https://www.coingecko.com/en/coins/fc-barcelona-fan-token) |
| 198 | OpenAI (Republic Pre-IPO) (PREOPAI) | $736.04 | +4.6% | $1.1M | — | 29 | — | [CG](https://www.coingecko.com/en/coins/openai-republic-pre-ipo) |
| 199 | ZIG Finance (ZIG) | $0.028450 | -5.7% | $1.0M | — | 29 | — | [CG](https://www.coingecko.com/en/coins/zignaly) |
| 200 | peaq (PEAQ) | $0.020735 | -4.8% | $979K | — | 29 | — | [CG](https://www.coingecko.com/en/coins/peaq-2) |
| 201 | baton (BATON) | $0.003573 | -1.3% | $933K | — | 29 | — | [CG](https://www.coingecko.com/en/coins/baton-3) |
| 202 | DogWifJob (JOB) | $0.003478 | -1.5% | $932K | — | 29 | — | [CG](https://www.coingecko.com/en/coins/dogwifjob) |
| 203 | baton / PUMP | $0.003566 | -1.2% | $36K | $281K | 28 | — | [pool](https://www.geckoterminal.com/solana/pools/Cb7ZRgPLhji3Th7htXyKEqbXvNjPpeTvckXuWakBUhXu) |
| 204 | BC / SOL | $0.000000 | -49.3% | $2K | $817 | 28 | THIN_LIQUIDITY, HOURLY_CHURN, BRAND_NEW | [pool](https://www.geckoterminal.com/solana/pools/EBvLU2gq3sUz7SS569XwMaLWJQ8Trhczky5YoyX3AcYp) |
| 205 | c8ntinuum (CTM) | $0.197262 | +0.3% | $3.1M | — | 28 | — | [CG](https://www.coingecko.com/en/coins/c8ntinuum) |
| 206 | Metaplex (MPLX) | $0.039919 | -1.2% | $1.8M | — | 28 | — | [CG](https://www.coingecko.com/en/coins/metaplex) |
| 207 | Holoworld (HOLO) | $0.033528 | -1.7% | $1.6M | — | 28 | — | [CG](https://www.coingecko.com/en/coins/holoworld) |
| 208 | Gigachad (GIGA) | $0.001214 | +0.4% | $1.6M | — | 28 | — | [CG](https://www.coingecko.com/en/coins/gigachad-2) |
| 209 | Anthropic (Ondo Tokenized Stock) (ANTON) | $116.07 | -0.1% | $1.5M | — | 28 | — | [CG](https://www.coingecko.com/en/coins/anthropic-ondo-tokenized-stock) |
| 210 | Quantus (QTC) | $32.74 | +0.1% | $1.4M | — | 28 | — | [CG](https://www.coingecko.com/en/coins/quantus) |
| 211 | Dogelon Mars (ELON) | $0.000000 | -5.7% | $1.4M | — | 28 | — | [CG](https://www.coingecko.com/en/coins/dogelon-mars) |
| 212 | Audius (AUDIO) | $0.008427 | -0.5% | $1.4M | — | 28 | — | [CG](https://www.coingecko.com/en/coins/audius) |
| 213 | cat in a dogs world (MEW) | $0.000262 | +0.5% | $1.3M | — | 28 | — | [CG](https://www.coingecko.com/en/coins/cat-in-a-dogs-world) |
| 214 | pippin (PIPPIN) | $0.010080 | -3.0% | $1.3M | — | 28 | — | [CG](https://www.coingecko.com/en/coins/pippin) |
| 215 | SpaceX (Ondo Tokenized Stock) (SPCXON) | $133.56 | +2.4% | $1.3M | — | 28 | — | [CG](https://www.coingecko.com/en/coins/spacex-ondo-tokenized-stock) |
| 216 | Apple (Ondo Tokenized Stock) (AAPLON) | $353.08 | +1.2% | $1.2M | — | 28 | — | [CG](https://www.coingecko.com/en/coins/apple-ondo-tokenized-stock) |
| 217 | Sanctum (SANC) | $0.050500 | +1.7% | $1.1M | — | 28 | — | [CG](https://www.coingecko.com/en/coins/sanctum-2) |
| 218 | Goatseus Maximus (GOAT) | $0.010202 | -1.7% | $1.1M | — | 28 | — | [CG](https://www.coingecko.com/en/coins/goatseus-maximus) |
| 219 | AntFun (ANTFUN) | $0.005975 | +3.7% | $987K | — | 28 | — | [CG](https://www.coingecko.com/en/coins/antfun) |
| 220 | Nvidia (Backpack Securities) (NVDA) | $131.84 | -0.5% | $768K | — | 28 | — | [CG](https://www.coingecko.com/en/coins/nvidia-backpack-securities) |
| 221 | Not in Employment, Education, or Training (NEET) | $0.020416 | +3.8% | $710K | — | 28 | — | [CG](https://www.coingecko.com/en/coins/neet) |
| 222 | iShares Silver Trust (Ondo Tokenized Stock) (SLVON) | $40.91 | +0.2% | $685K | — | 28 | — | [CG](https://www.coingecko.com/en/coins/ishares-silver-trust-ondo-tokenized-stock) |
| 223 | The9bit (9BIT) | $0.042354 | -6.7% | $2.7M | — | 27 | — | [CG](https://www.coingecko.com/en/coins/the9bit) |
| 224 | Meta Platforms (Ondo Tokenized Stock) (METAON) | $656.19 | -1.4% | $1.2M | — | 27 | — | [CG](https://www.coingecko.com/en/coins/meta-platforms-ondo-tokenized-stock) |
| 225 | Infinex (INX) | $0.003330 | -7.5% | $1.1M | — | 27 | — | [CG](https://www.coingecko.com/en/coins/infinex-2) |
| 226 | FLOCK (FLOCK) | $0.025002 | +2.2% | $1.1M | — | 27 | — | [CG](https://www.coingecko.com/en/coins/flock-2) |
| 227 | Gold xStock (GLDX) | $346.11 | +0.3% | $1.1M | — | 27 | — | [CG](https://www.coingecko.com/en/coins/gold-xstock) |
| 228 | Amazon (Ondo Tokenized Stock) (AMZNON) | $258.53 | +0.5% | $1.1M | — | 27 | — | [CG](https://www.coingecko.com/en/coins/amazon-ondo-tokenized-stock) |
| 229 | The Black Bull (ANSEM) | $0.020874 | -1.9% | $1.1M | — | 27 | — | [CG](https://www.coingecko.com/en/coins/the-black-bull) |
| 230 | Orderly (ORDER) | $0.022534 | +0.8% | $1.0M | — | 27 | — | [CG](https://www.coingecko.com/en/coins/orderly-network) |
| 231 | Hims & Hers Health (Ondo Tokenized Stock) (HIMSON) | $14.16 | -3.2% | $969K | — | 27 | — | [CG](https://www.coingecko.com/en/coins/hims-hers-health-ondo-tokenized-stock) |
| 232 | TROLL (TROLL) | $0.020477 | +1.8% | $929K | — | 27 | — | [CG](https://www.coingecko.com/en/coins/troll-2) |
| 233 | Coinbase (Ondo Tokenized Stock) (COINON) | $102.39 | +3.5% | $803K | — | 27 | — | [CG](https://www.coingecko.com/en/coins/coinbase-ondo-tokenized-stock) |
| 234 | Take-Two Interactive Software (Backpack Securities) (TTWO) | $236.16 | +1.8% | $725K | — | 27 | — | [CG](https://www.coingecko.com/en/coins/take-two-interactive-software-backpack-securities) |
| 235 | ni hao cat (MIHAO) | $0.002839 | -17.4% | $670K | — | 27 | — | [CG](https://www.coingecko.com/en/coins/ni-hao-cat-2) |
| 236 | TB / SOL | $0.000000 | -93.9% | $341 | $197 | 26 | THIN_LIQUIDITY, CRASH, HOURLY_CHURN, BRAND_NEW | [pool](https://www.geckoterminal.com/solana/pools/Gc8CGEMUfZk7VP9HX3b7pQodPCAtEutmiEtZd3P6srRs) |
| 237 | TOMATOK (TOTT) | $0.010902 | +0.1% | $1.9M | — | 26 | — | [CG](https://www.coingecko.com/en/coins/tomatok) |
| 238 | Galatasaray Fan Token (GAL) | $0.922446 | +0.3% | $821K | — | 26 | — | [CG](https://www.coingecko.com/en/coins/galatasaray-fan-token) |
| 239 | Paris Saint-Germain Fan Token (PSG) | $0.248911 | -3.5% | $796K | — | 26 | — | [CG](https://www.coingecko.com/en/coins/paris-saint-germain-fan-token) |
| 240 | TheTrumpToken (GREAT) | $16.64 | +0.2% | $802K | — | 24 | — | [CG](https://www.coingecko.com/en/coins/thetrumptoken) |
| 241 | FTX (FTT) | $0.145019 | -1.3% | $697K | — | 24 | — | [CG](https://www.coingecko.com/en/coins/ftx-token) |
| 242 | Dog / TSLAx | $0.000003 | -30.5% | $3K | $3K | 18 | THIN_LIQUIDITY, HOURLY_CHURN, BRAND_NEW | [pool](https://www.geckoterminal.com/solana/pools/BeSs7DzeiBpstCUcRY6mgEeayL4RQqeqE5fx5zy7zduc) |
| 243 | GrenCAT / SOL | $0.000002 | +15.5% | $194 | $2K | 17 | THIN_LIQUIDITY, BRAND_NEW | [pool](https://www.geckoterminal.com/solana/pools/5cD7p6iAAMyARxeYt6fM8nPoteLcvaUi3anQTRSnvm6T) |
| 244 | 67pigeon / SOL | $0.000002 | -27.1% | $2K | $1K | 17 | THIN_LIQUIDITY, HOURLY_CHURN, BRAND_NEW | [pool](https://www.geckoterminal.com/solana/pools/CrzS3PKg8mjwR5qYykCekJBpVv3ZT1SfeNNpFSgsFHEe) |
| 245 | math / SOL | $0.000002 | -22.7% | $1K | $1K | 15 | THIN_LIQUIDITY, BRAND_NEW | [pool](https://www.geckoterminal.com/solana/pools/B4Px1e7yBRxd3DBJYBGQHtDh2nGRNd2CXnnrzkcasba4) |
| 246 | att / SOL | $0.000001 | -70.8% | $298 | $423 | 13 | THIN_LIQUIDITY, CRASH, BRAND_NEW | [pool](https://www.geckoterminal.com/solana/pools/7jWyCEZrcBjHrD9WqQC9HeQBaEREgMMgTnddfcuUFKRK) |
| 247 | BITCAT / SOL | $0.000025 | +5.7% | $1K | $25K | 12 | THIN_LIQUIDITY, BRAND_NEW | [pool](https://www.geckoterminal.com/solana/pools/FDeB8MCWJeqvDAK4Ve7PseBQpNxqJAKPBWnH4THB4tQY) |
| 248 | PUMPBALLS / Pumpball | $0.000001 | +6.1% | $303 | $1K | 11 | THIN_LIQUIDITY, BRAND_NEW | [pool](https://www.geckoterminal.com/solana/pools/BEneH4CLg6rGC1ALhTECvPbiDwbFTW4vo66cmU96KzSX) |
| 249 | Clownflare / NET | $0.000002 | +3.7% | $441 | $2K | 10 | THIN_LIQUIDITY, BRAND_NEW | [pool](https://www.geckoterminal.com/solana/pools/81sMFJcyJ4E1NXcHLTRFcGrbmMaUybJYnjTvyqqsHRea) |
| 250 | Fomoball / PUMP | $0.000003 | +4.2% | $385 | $3K | 9 | THIN_LIQUIDITY, BRAND_NEW | [pool](https://www.geckoterminal.com/solana/pools/Hpv3rNh2XetHjbgwpXfB6eerKx3kvqknuEcZXV48Csro) |
| 251 | SOLQUEEN / SOL | $0.000001 | -28.3% | $218 | $931 | 7 | THIN_LIQUIDITY, BRAND_NEW | [pool](https://www.geckoterminal.com/solana/pools/CwdPmbpPQZ4oY44ohYPuDK6qU26BTtu1w8sByxTsiMVR) |
| 252 | $BWIZ / SOL | $0.000001 | -23.5% | $224 | $1K | 7 | THIN_LIQUIDITY, BRAND_NEW | [pool](https://www.geckoterminal.com/solana/pools/CVxKZdSSeCGizXLpthrTgUidiYoXZ4cH5ZBgtJkCjcGB) |
| 253 | MATH / SOL | $0.000002 | +0.0% | $0 | $1K | 4 | THIN_LIQUIDITY, BRAND_NEW | [pool](https://www.geckoterminal.com/solana/pools/DnhVDHu9qwTcSKPn3TCgjneoXnX3FFLjHuv5gTpZe6LU) |
| 254 | Oi / SOL | $0.000002 | -3.7% | $16 | $1K | 4 | THIN_LIQUIDITY, BRAND_NEW | [pool](https://www.geckoterminal.com/solana/pools/HBQQutiuC5aY5XsNHd1d85fjzgtKCbQ3vZEoV8VvfDDT) |

---
_Data: [CoinGecko](https://www.coingecko.com) API · pool data via [GeckoTerminal](https://www.geckoterminal.com) · on-chain checks via the public Solana JSON-RPC. **Scores and flags are TailScout's own model output — they are not CoinGecko fields or ratings.** TailScout is a research aid built for the Long Tail hackathon; nothing here is financial advice. Long-tail tokens can go to zero; verify contracts and liquidity yourself before any decision._

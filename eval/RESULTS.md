# Evaluation results

Run 2026-12-03 19:43. Answer keys: `eval/ground_truth.json`.

**Overall: 152/152 checks passed (100%)**

## Project Alpha: 480 V switchgear, 5 bids + RFQ (dev set)

Model: gemini-3.5-flash-lite · 17 calls · 31,141 in / 24,189 out tokens · est. $0.0698 per run · 84.4 s

| Check | Score |
|---|---|
| Base bid exact | 5/5 (100%) |
| Leveled total exact | 5/5 (100%) |
| Scope gaps and conditions found | 10/10 (100%) |
| Coverage matrix cells correct | 60/60 (100%) |
| Risk flags raised | 10/10 (100%) |
| Bids with no false critical alarm | 3/3 (100%) |
| Recommended the right vendor | 1/1 (100%) |
| Human review flag as expected | 1/1 (100%) |
| Citations verified in source | 175/175 (100%) |
| Extracted numbers verified in source | 72/75 (96%) |

## Project Vega: 11 kV HT panels, 3 INR offers, no RFQ (held-out set)

Model: gemini-3.5-flash-lite · 11 calls · 15,533 in / 9,355 out tokens · est. $0.0280 per run · 65.8 s

| Check | Score |
|---|---|
| Base bid exact | 3/3 (100%) |
| Scope gaps and conditions found | 3/3 (100%) |
| Risk flags raised | 2/2 (100%) |
| Bids with no false critical alarm | 1/1 (100%) |
| Recommended the right vendor | 1/1 (100%) |
| Citations verified in source | 68/68 (100%) |
| Extracted numbers verified in source | 23/23 (100%) |

## Spec 26 23 00 vs Summit Ridge SYN-SRX (8 deviations)

Model: gemini-3.5-flash-lite · 2 calls · 3,559 in / 7,790 out tokens · est. $0.0205 per run · 24.5 s

| Check | Score |
|---|---|
| Requirement verdicts correct | 17/17 (100%) |
| Review action correct | 1/1 (100%) |
| Citations verified in source | 49/49 (100%) |

## Spec 26 23 00 vs Northgate SYN-NG4000 (1 deviation)

Model: gemini-3.5-flash-lite · 2 calls · 3,495 in / 7,615 out tokens · est. $0.0201 per run · 12.6 s

| Check | Score |
|---|---|
| Requirement verdicts correct | 11/11 (100%) |
| Review action correct | 1/1 (100%) |
| Citations verified in source | 49/49 (100%) |

## Project Alpha: schedule + 7 POs + 4 vendor updates

Model: gemini-3.5-flash-lite · 6 calls · 5,468 in / 1,266 out tokens · est. $0.0048 per run · 18.0 s

| Check | Score |
|---|---|
| Risk level correct | 7/7 (100%) |
| Linked to the right activity | 7/7 (100%) |
| Project delay (days) exact | 2/2 (100%) |
| Projected completion exact | 1/1 (100%) |
| Vendor-update citations verified | 6/6 (100%) |

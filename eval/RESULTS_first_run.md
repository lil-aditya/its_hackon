# Evaluation results: first real-model run (before fixes)

Kept for transparency: this is the first scored run against the real model, before we fixed the misses listed below. The held-out Vega set had not been seen by the prompts before this run. See RESULTS.md for the current scores.

Run 2026-12-03 19:31. Answer keys: `eval/ground_truth.json`.

**Overall: 148/152 checks passed (97%)**

## Project Alpha: 480 V switchgear, 5 bids + RFQ (dev set)

Model: gemini-3.5-flash-lite · 17 calls · 30,036 in / 23,297 out tokens · est. $0.0673 per run · 5.4 s (cached)

| Check | Score |
|---|---|
| Base bid exact | 5/5 (100%) |
| Leveled total exact | 5/5 (100%) |
| Scope gaps and conditions found | 10/10 (100%) |
| Coverage matrix cells correct | 57/60 (95%) |
| Risk flags raised | 10/10 (100%) |
| Bids with no false critical alarm | 3/3 (100%) |
| Recommended the right vendor | 1/1 (100%) |
| Human review flag as expected | 1/1 (100%) |
| Citations verified in source | 173/173 (100%) |
| Extracted numbers verified in source | 72/72 (100%) |

Misses:
- Brightwater S-02: not_addressed (want ['included', 'included_with_conditions'])
- Brightwater S-03: not_addressed (want ['included', 'included_with_conditions'])
- Brightwater S-04: not_addressed (want ['included', 'included_with_conditions'])

## Project Vega: 11 kV HT panels, 3 INR offers, no RFQ (held-out set)

Model: gemini-3.5-flash-lite · 11 calls · 15,297 in / 9,674 out tokens · est. $0.0288 per run · 28.1 s

| Check | Score |
|---|---|
| Base bid exact | 3/3 (100%) |
| Scope gaps and conditions found | 3/3 (100%) |
| Risk flags raised | 1/2 (50%) |
| Bids with no false critical alarm | 1/1 (100%) |
| Recommended the right vendor | 1/1 (100%) |
| Citations verified in source | 73/73 (100%) |
| Extracted numbers verified in source | 24/25 (96%) |

Misses:
- Vayu: flag '30% advance' not raised

## Spec 26 23 00 vs Summit Ridge SYN-SRX (8 deviations)

Model: gemini-3.5-flash-lite · 2 calls · 3,599 in / 7,808 out tokens · est. $0.0206 per run · 0.2 s (cached)

| Check | Score |
|---|---|
| Requirement verdicts correct | 17/17 (100%) |
| Review action correct | 1/1 (100%) |
| Citations verified in source | 49/49 (100%) |

## Spec 26 23 00 vs Northgate SYN-NG4000 (1 deviation)

Model: gemini-3.5-flash-lite · 2 calls · 3,535 in / 7,753 out tokens · est. $0.0204 per run · 0.2 s (cached)

| Check | Score |
|---|---|
| Requirement verdicts correct | 11/11 (100%) |
| Review action correct | 1/1 (100%) |
| Citations verified in source | 49/49 (100%) |

## Project Alpha: schedule + 7 POs + 4 vendor updates

Model: gemini-3.5-flash-lite · 6 calls · 5,468 in / 1,535 out tokens · est. $0.0055 per run · 0.2 s (cached)

| Check | Score |
|---|---|
| Risk level correct | 7/7 (100%) |
| Linked to the right activity | 7/7 (100%) |
| Project delay (days) exact | 2/2 (100%) |
| Projected completion exact | 1/1 (100%) |
| Vendor-update citations verified | 6/6 (100%) |

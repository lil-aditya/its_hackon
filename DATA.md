# Test data

Every document in `samples/` is **synthetic**. The companies, people, products, model numbers and prices are fictional and were written by the Plumbline team for testing. Every page or sheet carries a "SYNTHETIC SAMPLE DOCUMENT" footer. Standards cited in the spec (UL 1558, IEEE C37.20.7, NFPA 70 and so on) are real standards, referenced the way a real spec section would reference them.

We used synthetic data for two reasons. Real bid packages are confidential. And we wanted to plant specific, realistic problems so the answer key is known exactly.

All documents can be regenerated from code:

```bash
uv sync --extra dev
uv run python samples/build_bid_samples.py
uv run python samples/build_compliance_samples.py
uv run python samples/build_delivery_samples.py
uv run python samples/build_vega_samples.py
```

The answer keys are in `eval/ground_truth.json`. We wrote them by hand from the documents, before running the agents, and did not tune them afterwards. Where more than one answer is defensible (for example "excluded" vs "not addressed" for a silent bid), the key accepts either.

## Project Alpha: 480 V switchgear bid package (dev set)

`samples/project_alpha/switchgear_bids/`. One RFQ and five bids, each in a different layout and format, so the agent has to read like an estimator rather than match one template.

| File | Format | Planted problems |
|---|---|---|
| RFQ-ALPHA-262300 | PDF | 12 scope items (S-01 to S-12). Required on site 2027-10-04, award 2027-01-11, 2-week drawing review, 90-day validity, no escalation, no deposits, 24/30-month warranty |
| Bid A Northgate | Itemized PDF | Arc flash study offered only as a priced alternate ($18,500). Otherwise clean |
| Bid B Ridgeline | Terms-heavy PDF | Lowest base bid, but excludes factory testing, freight and start-up. Silent on spares. **Uncapped metals escalation buried on page 2.** 30-day validity. 36 to 40 weeks lead time misses the on-site date |
| Bid C Castellan | Narrative letter (PDF) | **Stated total $4,780,000 but line items add up to $4,812,000.** Arc flash "by others". Training cut to 4 hours. 60-day validity. Lead time runs from *approved drawings*, which arrive 4 weeks after order |
| Bid D Brightwater | Excel bid form | Complete scope, but 44 to 48 weeks lead time misses the on-site date |
| Bid E Summit Ridge | Word quote | Modbus RTU instead of TCP. Spares excluded. 25% deposit. 12-month warranty |

The correct answer is Summit Ridge, at a leveled total of $4,769,000 against $4,831,000 for the next bid, a 1.3% margin. The margin is thin and Summit has open conditions, so a human should review it before award.

## Project Vega: 11 kV HT panel offers (held-out set)

`samples/project_vega/ht_panel_bids/`. Three Indian techno-commercial offers in INR, with **no RFQ**, so the agent has to derive a common scope from the bids alone. This set was written *after* the agents were built and was not used to tune prompts. Its job is to check that the agents generalize to unfamiliar formats, currencies (Rs, lakh/crore grouping) and commercial customs (ex-works vs F.O.R. site, GST extra, IEEMA price variation, advance payments).

| File | Format | Planted problems |
|---|---|---|
| Offer 1 Vayu | PDF | Ex-works price with freight extra. **IEEMA price variation without a ceiling.** 30% advance. 30-day validity |
| Offer 2 Tarang | Excel | Mandatory spares "Not included". Firm price |
| Offer 3 Meghdoot | Word | Cable termination kits excluded. Highest price |

## Spec compliance: section 26 23 00 vs two submittals

`samples/project_alpha/spec_compliance/`. A 3-part spec section for low-voltage switchgear and two product-data submittals.

- **Summit Ridge SYN-SRX** has eight deviations: tin-plated bus where silver is required, 80 in depth over the limit, manually operated mains, metering class 0.5 where 0.2 is required, Modbus RTU only, a 160 kA SPD where 200 kA is required, seismic certification to IBC 2018, and a 12-month warranty. It also does not offer arc-resistant construction. Expected action: revise and resubmit.
- **Northgate SYN-NG4000** complies except that infrared windows are "optional, not included". Expected action: make corrections noted.

Several requirements are numeric with different units on each side (kA vs A, inches vs mm), which the code checks deterministically.

## Delivery risk: schedule, purchase orders and vendor updates

`samples/project_alpha/delivery_risk/`.

- **Schedule export (CSV).** 19 activities with finish-to-start logic, from notice to proceed (2027-01-11) to a baseline finish of 2028-01-10. Dates were produced by a forward pass, so the file is internally consistent the way a real scheduler's export is.
- **Open POs (Excel).** Seven purchase-order lines (PO-2301 to PO-2307), with equipment tags on most lines and promised dates.
- **Four vendor update emails (.txt), dated 9 to 14 June 2027.**
  - The generator vendor moves delivery to 2027-11-19 after an engine allocation cut. The generators sit on the critical path, so completion slips 7 days.
  - The transformer vendor reports that one unit failed its lightning impulse test, and gives a re-test estimate. That leaves 7 days of float, so this is a high risk.
  - The chiller vendor reports a partial shipment. That leaves 21 days of float, so this is a medium risk.
  - The UPS vendor confirms it is on schedule.

As of 2027-06-15, the expected projected completion is 2028-01-17, seven days late, driven by the generators.

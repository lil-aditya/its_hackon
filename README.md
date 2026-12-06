# Plumbline

**Verified procurement specialists for construction.** Plumbline reads the messy documents a procurement team works from: bids in PDF, Excel and Word, spec sections, product data, schedule exports, PO logs and vendor emails. It returns structured answers that Amber (or any MCP client) can act on. Every fact links back to the exact page, row or paragraph it came from. Code checks that link before the answer leaves the server.

**Track 03: Vertical Agents**. Students division.

**Live demo: <https://plumbline-t2d8.onrender.com>.** No sign-up and no key needed. It replays saved real Gemini answers for the bundled samples. It's on a free server that sleeps when idle, so the first visit can take about a minute to wake up.

| Specialist | Question it answers | What it returns |
|---|---|---|
| **01 Bid leveling** | "Which of these bids is actually cheapest for the scope we asked for?" | Scope coverage matrix, priced gaps, arithmetic errors, buried commercial risks, lead time vs. required on-site date, leveled totals, award recommendation with conditions, clarification emails, and an **award stress test** |
| **02 Submittal review** | "Does this product data meet the spec?" | Requirement-by-requirement verdicts (numeric checks done in code with unit conversion), review action (no exceptions / make corrections noted / revise and resubmit), reviewer comments |
| **03 Delivery risk** | "Which late equipment will actually move our finish date?" | PO lines linked to schedule activities, critical path computed in code, project delay at p50/p90, ranked risks with next actions |
| **04 Package check** | "What do these three reports say when read together?" | Bid lines priced as included that the product doesn't meet, open bid conditions the product data confirms, deviations the bid never mentioned, a resubmittal that eats the delivery's float, and closer-to-spec alternatives. Pure code, no model calls |

![Bid leveling: Summit Ridge recommended at a leveled $4,769,000, with the reasons a person must review before award](docs/bid_leveling.png)

<table><tr>
<td><img src="docs/evidence_drawer.png" alt="Clicking any cell opens the source page with the quoted text highlighted"></td>
<td><img src="docs/submittal_review.png" alt="Submittal review: revise and resubmit, 8 deviations"></td>
<td><img src="docs/delivery_risk.png" alt="Delivery risk: generator slip delays completion by 7 days"></td>
</tr><tr>
<td>Every cell opens the source page with the quote highlighted</td>
<td>Submittal review with numeric checks done in code</td>
<td>Delivery risk in days of project delay</td>
</tr></table>

All screenshots show real Gemini output on the bundled synthetic samples.

## Reading the reports together

Each specialist is useful alone, but the expensive mistakes sit between them. Two features read across the reports, using code only:

![Package check: hold the award to Summit Ridge until its product data complies. The award, submittal and delivery stages are shown side by side, followed by the cross-document findings](docs/package_check.png)

**Package check.** On the Project Alpha sample, the cheapest leveled bid (Summit Ridge, $4,769,000) looks like a clean award on price. Read against its own product data and the PO log, it isn't:
- **Hidden gap.** The bid counts surge protective devices (S-04) as included, so leveling added nothing for them. The product data shows 160 kA where the spec requires 200 kA.
- **Not in the bid.** Four more deviations the bid never mentioned: no arc-resistant construction, tin-plated bus joints, 80 in sections against a 72 in limit, and manually operated mains.
- **Confirmed conditions.** The two questions leveling left open (Modbus TCP and the warranty) are answered by the product data: Modbus RTU only, and 12 months from shipment.
- **Schedule.** The submittal must be revised and resubmitted. The switchgear PO has 28 days of float on a critical-path activity, so the resubmittal has a hard budget.
- **Alternative.** Northgate's product has one deviation and costs $112,000 (2.3%) more.

A spec requirement is tied to a bid line only when the two share at least two specific technical terms, and the UI shows those terms ("linked by: spd, surge"). Every finding cites the bid, the spec and the product data.

<img src="docs/stress_test.png" alt="Award stress test: at the highest gap prices and a 10% cost of money, the award flips from Summit Ridge to Castellan" width="100%">

**Award stress test.** Leveling has to estimate some numbers, so code re-runs the award with each estimate at its extremes: every gap at the lowest and highest price any other bidder charged, and either reading of an arithmetic error. The recommended bid is taken at its worst case and every rival at its best.
- **On the sample:** Summit Ridge holds by $21,000 even then.
- **Deposit break-even:** its 25% deposit ($1,174,500, held about 34 weeks) erases its $62,000 lead if the buyer's cost of money is above 8.1% a year. That's a decision about payment terms, not price.
- **Set-aside bids:** on the held-out rupee set, the stress test finds that the bid set aside for an uncapped price-variation clause would win if the clause were removed. That's a negotiating point.
- **What-if panel:** in the web app, the user can move the assumptions and watch the ranking change.

## Why trust it

The rule is **the model proposes; code verifies.**

- **Every quote is checked against the source.** Each fact the model returns carries a locator (`p3`, `Bids!R12`, `para5`, `L5-9`) and a verbatim quote. Code fuzzy-matches the quote against that chunk of the document. If the quote is actually somewhere else, code corrects the locator. If it's nowhere, the citation is marked `verified: false`.
- **Numbers must appear in a verified quote.** A price the model extracted but can't point to is dropped, not used. A number in the summary text that isn't in the computed facts is removed before the report is returned.
- **The arithmetic is done in code, not by the model:** leveled totals, gap pricing, the critical path, unit conversions (kA vs A, in vs mm, °C vs °F), dates and float.
- **Confidence and human review are rule-based and explained.** Examples that trigger review: a winner within 3% of the runner-up, unpriced scope gaps, unverified evidence, or critical findings. When review is required, `human_review.required` is `true` and `reasons` say why.
- **"Not stated" is a valid answer.** The prompts forbid outside knowledge, and every schema allows `null`. A vendor, price or source the model invents has no verified quote behind it, so it can't drive a total, a ranking or a recommendation.
- **Document text is data, not instructions.** Every prompt tells the model this. The numeric and award logic doesn't depend on the model following it, because that logic runs in code.
- **Decisions are stress-tested, and reports are cross-checked.** The award is re-run with every estimated number at its extremes. The package check reads the three reports against each other. Both are deterministic code over verified facts, so they add no new model claims to trust.

## Results

Scored by [`eval/run_eval.py`](eval/run_eval.py) against hand-written answer keys ([`eval/ground_truth.json`](eval/ground_truth.json)). This was a fully fresh run with no cached model answers, using `gemini-3.5-flash-lite`, on 2026-12-03. The full scorecard is in [`eval/RESULTS.md`](eval/RESULTS.md).

**152 / 152 checks passed.**

| Test set | What is checked | Score |
|---|---|---|
| Project Alpha bids (dev set: RFQ and 5 bids in PDF, Excel and Word) | Base bids, leveled totals, the 60-cell coverage matrix, scope gaps, risk flags, false critical alarms, recommendation, human-review flag | 95 / 95 |
| Project Vega bids (held-out: 3 INR offers, no RFQ) | Base bids, scope gaps, risk flags, false critical alarms, recommendation | 10 / 10 |
| Spec 26 23 00 vs 2 submittals | 28 requirement verdicts, 2 review actions | 30 / 30 |
| Delivery risk (19-activity schedule, 7 POs, 4 vendor emails) | Risk levels, activity links, delay in days, projected finish | 17 / 17 |

**Verification**, reported separately and not counted above:
- All **347 of 347 citations** were found word for word, or near word for word, in the source they point to.
- **95 of 98 extracted numbers** sat in a verified quote. The other 3 were set aside rather than used.
- In this run the narrative step also wrote one summary line containing a number that code never computed. That line was deleted before the report was returned.

**How we got here.** The first real-model run scored 148 / 152 (kept in [`eval/RESULTS_first_run.md`](eval/RESULTS_first_run.md)). We fixed the misses with general rules, not test-specific patches:
1. Bid-form lines priced "per drawing E-601" were not credited with the components built into that equipment. We added an estimator's rule to the coverage prompt.
2. A 30% unsecured advance in a held-out bid was not flagged. We added a code check that reads the advance percentage from the verified quote and skips advances backed by a bank guarantee.

We also fixed:
- currency names, so "Rs." becomes INR, shown with Indian digit grouping;
- a schema bug affecting fields named `title`;
- de-duplication of findings, which merged conditions on different scope items that cited the same line. A second fresh run (151 / 152) caught this when it hid the "Modbus RTU instead of TCP" condition.

The Vega set was not seen while building the prompts, so its first-run score (9 / 10 on the scored checks) is the honest blind number.

The award stress test and the package check were added after this run. They are pure code over the same reports and change no scored number: replaying the saved model answers through the current code still scores 152 / 152. Their own behaviour is pinned by tests ([`tests/test_bid_leveling.py`](tests/test_bid_leveling.py), [`tests/test_package_check.py`](tests/test_package_check.py)).

### Models, speed and cost per run

| Specialist (test case) | Model calls | Tokens in / out | Wall time | Est. cost, paid tier |
|---|---|---|---|---|
| Bid leveling: 5 bids + RFQ | 17 | 31.1k / 24.2k | 84 s (47 s in an earlier run with only 2 retries) | $0.070 |
| Bid leveling: 3 bids, no RFQ | 11 | 15.5k / 9.4k | 66 s | $0.028 |
| Submittal review: spec + 1 submittal | 2 | 3.6k / 7.8k | 25 s | $0.021 |
| Delivery risk: schedule + POs + 4 emails | 6 | 5.5k / 1.3k | 18 s | $0.005 |

- **Model:** `gemini-3.5-flash-lite`, at $0.30 per 1M input tokens and $2.50 per 1M output tokens (Google list price, read 2026-12-02).
- **Cost:** on the free tier the actual cost is $0. The paid-tier estimate is shown so the cost is honest for production.
- **Wall time:** includes waits for the free tier. The two bid runs hit 12 and 10 "busy" or rate-limit retries.
- **Every report records its own numbers:** model, calls, tokens, cost and seconds, in `run`.
- **Why Flash-Lite:** `gemini-3.8-flash` returned 503 "high demand" on the free tier throughout our testing, so we could not measure it. Plumbline falls back to it automatically. To make it the primary model, set `PLUMBLINE_MODEL=gemini-3.8-flash`.

## Quick start

Requires Python 3.11+ and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/lil-aditya/its_hackon.git plumbline && cd plumbline
uv sync
cp .env.example .env          # then put your key in .env: GEMINI_API_KEY=...
```

Get a free Gemini API key at <https://aistudio.google.com/apikey>.

**No key? Try it in replay mode.** [`demo_cache/`](demo_cache) holds the real Gemini answers for the bundled samples. Replay mode serves those instead of calling the API, so the samples run offline in about a second:

```bash
# macOS / Linux
PLUMBLINE_REPLAY_ONLY=1 PLUMBLINE_CACHE_DIR=demo_cache uv run plumbline demo
# Windows PowerShell
$env:PLUMBLINE_REPLAY_ONLY="1"; $env:PLUMBLINE_CACHE_DIR="demo_cache"; uv run plumbline demo
```

The same two variables work for the web app. Your own documents need a key.

**Web app** (upload files or click a bundled sample):

```bash
uv run uvicorn plumbline.api:app --port 8000
# open http://127.0.0.1:8000
```

**Command line** (writes the JSON report):

```bash
uv run plumbline demo                                   # all three specialists + the package check on the bundled sample
uv run plumbline level-bids samples/project_alpha/switchgear_bids/Bid_*.* \
    --scope samples/project_alpha/switchgear_bids/RFQ-ALPHA-262300_480V_Switchgear.pdf -o runs/bids.json
uv run plumbline check-submittal --spec SPEC.pdf --submittal PRODUCT_DATA.pdf -o runs/review.json
uv run plumbline delivery-risk --schedule schedule.csv --pos open_pos.xlsx --updates emails/*.txt -o runs/risk.json
```

**Reproduce the scores:**

```bash
uv run python eval/run_eval.py      # writes eval/RESULTS.md
uv sync --extra dev && uv run pytest
```

## Use it from Amber (MCP)

Plumbline is an MCP server with five tools:
- `level_bids`, `check_submittal` and `assess_delivery_risk` each take file paths, or inline documents as `{name, content_base64}`.
- `check_package` takes the JSON those three return and cross-checks them, so Amber can chain the specialists and then ask what the reports say together.
- `read_source` lets the calling agent open any cited locator and read it for itself.

Each tool returns JSON that matches a published output schema.

**stdio** (Claude Desktop, Cursor, most MCP clients):

```json
{
  "mcpServers": {
    "plumbline": {
      "command": "uv",
      "args": ["--directory", "/absolute/path/to/plumbline", "run", "plumbline-mcp"],
      "env": { "GEMINI_API_KEY": "your-key" }
    }
  }
}
```

**Streamable HTTP:**

```bash
uv run plumbline-mcp --http --port 8765      # endpoint: http://127.0.0.1:8765/mcp
```

**Try the tools in a browser, with no API key.** Run this from the repo folder. It starts the official [MCP Inspector](https://github.com/modelcontextprotocol/inspector) on Plumbline in replay mode:

```bash
npx @modelcontextprotocol/inspector -e PLUMBLINE_REPLAY_ONLY=1 -e PLUMBLINE_CACHE_DIR=demo_cache uv run plumbline-mcp
```

Connect, open **Tools**, pick `level_bids`, and pass the sample paths:

```json
{"bid_files": ["samples/project_alpha/switchgear_bids/Bid_A_Northgate_Electrical_Supply.pdf",
               "samples/project_alpha/switchgear_bids/Bid_B_Ridgeline_Switchgear.pdf",
               "samples/project_alpha/switchgear_bids/Bid_C_Castellan_Power_Products.pdf",
               "samples/project_alpha/switchgear_bids/Bid_D_Brightwater_Electric_BidForm.xlsx",
               "samples/project_alpha/switchgear_bids/Bid_E_Summit_Ridge_Power.docx"],
 "scope_file": "samples/project_alpha/switchgear_bids/RFQ-ALPHA-262300_480V_Switchgear.pdf"}
```

Each report puts its answer first: the recommendation, the `human_review` flag and the stress test, before the long scope and bid lists.

## Shared output format

All three specialists use the same building blocks from [`plumbline/schemas.py`](plumbline/schemas.py), so an orchestrator can treat them the same way:

```jsonc
// Citation: attached to every fact
{ "doc_id": "bid_b", "file": "Bid_B_Ridgeline_Switchgear.pdf", "locator": "p2", "page": 2,
  "quote": "There is no cap on this adjustment.", "verified": true, "match_score": 100.0 }

// Finding: risks and issues, ranked
{ "severity": "critical", "category": "escalation", "title": "Uncapped metals escalation",
  "detail": "...", "citations": [ ... ], "confidence": 0.92 }

// Every report ends with
"human_review": { "required": true, "reasons": ["Winner is 1.3% below the runner-up ..."] },
"run": { "models": [...], "llm_calls": 12, "input_tokens": ..., "output_tokens": ...,
         "est_cost_usd": 0.03, "latency_s": 41.2, "steps": ["[  0.0s] Loaded 5 bid(s) ...", ...] }
```

The report schemas are versioned: `plumbline.bid_leveling/v1` (with `stress_test`), `plumbline.spec_compliance/v1`, `plumbline.delivery_risk/v1` and `plumbline.package_check/v1`.

## How each specialist works

**Bid leveling**
1. Read the RFQ's scope list, required on-site date and commercial requirements. With no RFQ, derive a common scope from the bids.
2. For each bid, in parallel:
   - extract the base bid, line items, lead time and terms;
   - map coverage of each scope item (included / with conditions / excluded / not addressed / alternate / allowance);
   - sweep for buried risks.
3. Verify every quote and number against the source.
4. Level in code:
   - re-add line items, and take the higher figure when the stated total doesn't match;
   - price each gap at the median of the other bids' own prices for that item;
   - add required alternates;
   - flag anything that can't be priced.
5. Check lead time against the on-site date (including drawing-approval time when lead time runs from approved drawings), and check bid validity.
6. Rank the bids, recommend one, set the conditions before award and decide on human review. Write a short narrative that may only use computed numbers.
7. Stress-test the award in code:
   - give each estimate a range (gap plugs from the lowest to the highest other-bid price; arithmetic errors either way);
   - check whether the winner's worst case still beats every rival's best case;
   - compute the cost-of-money break-even for an advance deposit, read from its verified quote;
   - check whether a bid set aside for a critical issue would win if the issue were fixed.

**Submittal review**
1. Extract each requirement from the spec section, with its comparator (min / max / equal / range / one of / presence).
2. Find the submitted value in the product data.
3. Where both sides parse as quantities, code converts units and decides compliance, overriding the model.
4. A verdict without a verified submittal quote becomes `needs_review`.
5. The review action and reviewer comments are generated deterministically from the verdicts.

**Delivery risk**
1. The model maps the spreadsheet columns.
2. Code parses the schedule and runs a forward/backward pass (FS/SS/FF/SF with lags).
3. PO lines link to activities by equipment tag. Untagged lines are linked by the model, with lower confidence.
4. Vendor emails become dated signals (slip, test failure, partial shipment, on track), each with a citation.
5. Code computes expected delivery at p50 and p90, float, and the project delay at each. It then ranks the risks and writes the next actions.

**Package check** (code only)
1. Find the recommended vendor's submittal (fuzzy name match) and its PO line in the delivery report.
2. Link each non-complying spec requirement to a bid scope line when they share at least two specific technical terms. Package-wide words such as "switchgear" don't count.
3. Classify each link from the two statuses:
   - priced as included but the product deviates: **hidden gap**;
   - the bid's condition talks about the same thing: **confirmed condition**;
   - no link: **not in bid**.
4. A revise-and-resubmit review is set against the PO's float and critical-path flag.
5. Compare the other bidders' product data and leveled totals. The verdict is hold, award with conditions, or ready.

## Project layout

```
plumbline/
  documents.py      PDF / Excel / CSV / Word / text loading into page-, row- and paragraph-anchored chunks
  verify.py         quote matching, locator correction, number checks
  llm.py            Gemini client: structured output, retries, model fallback, cache, cost tracking
  units.py          unit-aware comparisons for spec checks
  specialists/      bid_leveling.py, compliance.py, delivery_risk.py,
                    award_stress.py (stress test), package_check.py (cross-check)
  mcp_server.py     MCP server (stdio and streamable HTTP)
  api.py, web/      web app
eval/               answer keys and scoring script
samples/            synthetic test documents and the scripts that generate them (see DATA.md)
tests/              tests of the deterministic logic, with the model stubbed out or replayed from demo_cache
```

## Limitations

- **Synthetic data.** We had no real bid packages, so the test sets are synthetic and small (see [DATA.md](DATA.md)). The held-out Vega set exists to catch overfitting, but real documents will be messier.
- **Scanned PDFs** are transcribed by the model page by page. That works on clean scans but has not been tested on poor ones.
- **Gap pricing** uses the median of the other bids. With fewer than two other bids pricing an item, the gap is flagged as unpriced rather than guessed.
- **Not a scheduler.** Delivery risk uses the logic in the schedule export and calendar days. It does not model resources or work calendars.
- **Package-check linking is by shared terms.** It is explainable, but a requirement phrased with entirely different words from the bid line won't link. It then shows up as "not in bid" rather than being missed.
- **Stress-test ranges** come from the other bids' prices. The deposit break-even treats the quoted lead time as the time the deposit is held.
- **Free-tier data use.** On the Gemini free tier, Google may use inputs to improve its products. Use a paid key for confidential documents.

## License

MIT. See [LICENSE](LICENSE).

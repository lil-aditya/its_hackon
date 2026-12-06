"""Shared data formats used by every Plumbline specialist.

Every specialist returns JSON built from these models, so one specialist's output can be
fed straight into another (for example, the leveled bids feed the delivery-risk check).
"""

from __future__ import annotations

from datetime import date, datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field

# --------------------------------------------------------------------------- provenance


class Citation(BaseModel):
    """Where a fact came from. `verified` is set by code, never by the model: it means the
    quoted text was found in the source document at `locator`."""

    doc_id: str
    file: str
    locator: str = Field(description='Human-readable location, e.g. "p3", "Bids!R12", "para 14", "L5-9"')
    page: int | None = None
    sheet: str | None = None
    row: int | None = None
    quote: str = Field(description="Verbatim text from the source that supports the claim")
    verified: bool = False
    match_score: float = Field(0.0, description="0-100 similarity between the quote and the source text")
    note: str | None = None


class HumanReview(BaseModel):
    required: bool
    reasons: list[str] = Field(default_factory=list)


class VerificationStats(BaseModel):
    quotes_total: int = 0
    quotes_verified: int = 0
    numbers_total: int = 0
    numbers_verified: int = 0

    @property
    def rate(self) -> float:
        total = self.quotes_total + self.numbers_total
        return 1.0 if total == 0 else (self.quotes_verified + self.numbers_verified) / total


class DocumentInfo(BaseModel):
    doc_id: str
    file: str
    kind: str
    sha256: str
    units: int = Field(description="Pages, rows or paragraphs read")
    warnings: list[str] = Field(default_factory=list)


class ModelUsage(BaseModel):
    model: str
    calls: int = 0
    cache_hits: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    thinking_tokens: int = 0
    est_cost_usd: float = 0.0


class RunInfo(BaseModel):
    specialist: str
    plumbline_version: str
    run_id: str
    started_at: datetime
    latency_s: float
    llm_calls: int
    cache_hits: int
    input_tokens: int
    output_tokens: int
    est_cost_usd: float
    cost_note: str
    models: list[ModelUsage]
    inputs: list[DocumentInfo]
    steps: list[str] = Field(default_factory=list, description="Ordered log of what the specialist did")


Severity = Literal["critical", "major", "minor", "info"]


class Finding(BaseModel):
    severity: Severity
    category: str
    title: str
    detail: str
    citations: list[Citation] = Field(default_factory=list)
    confidence: float = Field(ge=0, le=1)


# --------------------------------------------------------------------------- bid leveling


class ScopeItem(BaseModel):
    scope_id: str
    description: str
    category: str
    quantity: str | None = None
    required: bool = True
    citation: Citation | None = None


class CoverageStatus(str, Enum):
    included = "included"
    included_with_conditions = "included_with_conditions"
    excluded = "excluded"
    not_addressed = "not_addressed"
    alternate = "alternate"
    allowance = "allowance"


class ScopeCoverage(BaseModel):
    scope_id: str
    status: CoverageStatus
    price: float | None = Field(None, description="Separately itemized price for this scope item, if the bid gives one")
    note: str = ""
    confidence: float = Field(ge=0, le=1)
    citations: list[Citation] = Field(default_factory=list)


class LineItem(BaseModel):
    description: str
    quantity: float | None = None
    unit: str | None = None
    unit_price: float | None = None
    amount: float | None = None
    citation: Citation | None = None
    amount_verified: bool = False


class CommercialTerm(BaseModel):
    category: str
    text: str
    days: int | None = None
    citation: Citation | None = None


class LevelingAdjustment(BaseModel):
    scope_id: str | None
    kind: Literal["plug_missing_scope", "add_alternate", "arithmetic_correction", "allowance_true_up"]
    amount: float | None = Field(description="None means it cannot be priced from the evidence: an estimator must supply it")
    basis: str
    citations: list[Citation] = Field(default_factory=list)


class LeveledBid(BaseModel):
    bid_id: str
    vendor: str
    file: str
    currency: str
    base_bid: float | None
    base_bid_citation: Citation | None = None
    base_bid_verified: bool = False
    line_items: list[LineItem] = Field(default_factory=list)
    line_items_sum: float | None = None
    coverage: list[ScopeCoverage] = Field(default_factory=list)
    adjustments: list[LevelingAdjustment] = Field(default_factory=list)
    leveled_total: float | None = None
    leveled_total_complete: bool = True
    unpriced_scope_ids: list[str] = Field(default_factory=list)
    lead_time_weeks_min: float | None = None
    lead_time_weeks_max: float | None = None
    lead_time_citation: Citation | None = None
    terms: list[CommercialTerm] = Field(default_factory=list)
    exclusions: list[CommercialTerm] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)
    clarification_questions: list[str] = Field(default_factory=list)
    verification: VerificationStats = Field(default_factory=VerificationStats)
    rank: int | None = None
    confidence: float = Field(0.0, ge=0, le=1)


class Recommendation(BaseModel):
    recommended_bid_id: str | None
    recommended_vendor: str | None
    runner_up_bid_id: str | None = None
    margin_to_runner_up_pct: float | None = None
    rationale: list[str] = Field(default_factory=list)
    conditions_before_award: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0, le=1)
    human_review: HumanReview


class ScenarioComponent(BaseModel):
    """One leveling adjustment with the range of values it could reasonably take."""
    label: str
    scope_id: str | None = None
    kind: str
    low: float
    mid: float = Field(description="The value used in the leveled total")
    high: float


class BidScenario(BaseModel):
    bid_id: str
    vendor: str
    eligible: bool = Field(description="False when the bid has a critical issue or no verifiable price")
    base_bid: float | None
    low: float | None = Field(None, description="Leveled total with every gap at the lowest other-bid price and the vendor-favourable reading of arithmetic errors")
    mid: float | None = Field(None, description="The leveled total as reported")
    high: float | None = Field(None, description="Leveled total at the highest prices; None when a gap cannot be priced (no upper bound)")
    components: list[ScenarioComponent] = Field(default_factory=list)
    advance_pct: float | None = Field(None, description="Percent of the order paid before delivery, read from a verified quote")
    advance_amount: float | None = None
    advance_weeks: float | None = Field(None, description="Weeks the advance is held before delivery (the quoted lead time)")
    critical_issues: list[str] = Field(default_factory=list)


class StressCheck(BaseModel):
    kind: Literal["gap_prices", "deposit_cost", "critical_resolved", "unpriced_gap"]
    holds: bool | None = Field(description="True: the award survives this check. None: it depends on a number only the buyer knows")
    text: str
    value: float | None = None


class AwardStressTest(BaseModel):
    """Does the award survive reasonable changes to the numbers we had to estimate? Computed by code only."""
    recommended_bid_id: str | None
    holds_across_gap_prices: bool | None
    verdict: str
    checks: list[StressCheck] = Field(default_factory=list)
    bids: list[BidScenario] = Field(default_factory=list)


class BidLevelingReport(BaseModel):
    schema_version: Literal["plumbline.bid_leveling/v1"] = "plumbline.bid_leveling/v1"
    package: str
    currency: str
    required_on_site: date | None = None
    scope_source: Literal["rfq", "derived_from_bids"]
    # the answer first, so a person or an agent reading the JSON sees it before the long scope and bid lists
    recommendation: Recommendation
    stress_test: AwardStressTest | None = None
    scope: list[ScopeItem]
    bids: list[LeveledBid]
    run: RunInfo


# --------------------------------------------------------------------------- spec compliance


class ComplianceStatus(str, Enum):
    complies = "complies"
    deviates = "deviates"
    missing = "missing"
    needs_review = "needs_review"
    not_applicable = "not_applicable"


class RequirementResult(BaseModel):
    req_id: str
    spec_ref: str
    parameter: str
    requirement: str
    required_value: str | None = None
    mandatory: bool = True
    status: ComplianceStatus
    submitted_value: str | None = None
    method: Literal["numeric_check", "model_judgment", "not_found"]
    explanation: str
    confidence: float = Field(ge=0, le=1)
    spec_citation: Citation | None = None
    submittal_citations: list[Citation] = Field(default_factory=list)


ReviewAction = Literal[
    "no_exceptions_taken",
    "make_corrections_noted",
    "revise_and_resubmit",
    "rejected",
]


class ComplianceReport(BaseModel):
    schema_version: Literal["plumbline.spec_compliance/v1"] = "plumbline.spec_compliance/v1"
    package: str
    spec_section: str
    product: str
    manufacturer: str | None = None
    product_citation: Citation | None = None
    counts: dict[str, int]
    review_action: ReviewAction
    confidence: float = Field(ge=0, le=1)
    human_review: HumanReview
    reviewer_comments: list[str] = Field(default_factory=list)
    results: list[RequirementResult]
    run: RunInfo


# --------------------------------------------------------------------------- delivery risk


class RiskSignal(BaseModel):
    kind: str
    text: str
    new_date: date | None = None
    slip_days: int | None = None
    citation: Citation | None = None


class DeliveryRiskItem(BaseModel):
    item_id: str
    description: str
    vendor: str | None = None
    po_ref: str | None = None
    po_citation: Citation | None = None
    linked_activities: list[str] = Field(default_factory=list)
    link_method: Literal["tag_match", "model_match", "none"]
    link_confidence: float = Field(ge=0, le=1)
    required_on_site: date | None = None
    promised_delivery: date | None = None
    expected_delivery_p50: date | None = None
    expected_delivery_p90: date | None = None
    float_days: int | None = Field(None, description="Days between expected (p50) delivery and need date; negative = late")
    on_critical_path: bool = False
    project_delay_days_p50: int = 0
    project_delay_days_p90: int = 0
    risk_level: Literal["critical", "high", "medium", "low", "unknown"]
    signals: list[RiskSignal] = Field(default_factory=list)
    recommended_actions: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0, le=1)


class DeliveryRiskReport(BaseModel):
    schema_version: Literal["plumbline.delivery_risk/v1"] = "plumbline.delivery_risk/v1"
    project: str
    as_of: date
    baseline_finish: date | None
    projected_finish_p50: date | None
    projected_finish_p90: date | None
    human_review: HumanReview
    items: list[DeliveryRiskItem]
    unlinked_po_lines: list[str] = Field(default_factory=list)
    run: RunInfo


# --------------------------------------------------------------------------- package check (cross-specialist)


class CrossFinding(BaseModel):
    """A conflict found only by reading two specialists' outputs together."""
    severity: Severity
    kind: Literal["hidden_gap", "condition_confirmed", "unflagged_deviation", "resubmittal_float", "alternative", "consistent"]
    title: str
    detail: str
    scope_id: str | None = None
    req_ids: list[str] = Field(default_factory=list)
    linked_by: list[str] = Field(default_factory=list, description="Technical terms shared by the bid line and the spec requirement")
    citations: list[Citation] = Field(default_factory=list)


class StageSummary(BaseModel):
    stage: Literal["award", "submittal", "delivery"]
    status: Literal["good", "warn", "serious", "crit", "neutral"]
    headline: str
    detail: str
    citations: list[Citation] = Field(default_factory=list)


class AlternativeOption(BaseModel):
    vendor: str
    leveled_total: float | None
    delta_vs_recommended: float | None
    delta_pct: float | None
    eligible: bool
    review_action: str | None = None
    deviations: int | None = None


class PackageCheckReport(BaseModel):
    schema_version: Literal["plumbline.package_check/v1"] = "plumbline.package_check/v1"
    package: str
    vendor: str | None
    currency: str
    verdict: str
    verdict_level: Literal["ready", "conditions", "hold"]
    stages: list[StageSummary]
    findings: list[CrossFinding]
    alternatives: list[AlternativeOption] = Field(default_factory=list)
    consistent_links: int = Field(0, description="Bid lines whose product data agrees with the bid")
    stress_test: AwardStressTest | None = None
    human_review: HumanReview
    run: RunInfo | None = None

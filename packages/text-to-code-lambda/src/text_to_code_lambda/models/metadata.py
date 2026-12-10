import os
from datetime import UTC, datetime

from pydantic import Field

from lambda_handler.models import OpenSearchResult
from shared_models import Code, DataField, FrozenBaseModel, PassthroughReason
from text_to_code.models.eicr import Candidate
from text_to_code.models.eicr import Metadata as EICRMetadata
from text_to_code.models.model_info import TTCModelInfo
from text_to_code.services.reranker import ScoredResult, SelectionCase


class TTCSchematronIssueDetail(FrozenBaseModel):
    """The data describing the TTC response to a relevant Schematron issue.

    This is part of the TTC metadata.
    """

    candidate: Candidate | None
    field_type: DataField
    issue_context: str
    issue_id: str | None
    issue_message: str
    issue_test: str | None
    new_translation: Code | None
    opensearch_retrieved_scores: OpenSearchResult | None
    reranker_processed_results: list[ScoredResult] | None
    unmatched_reason: str | None
    auto_mapped_value: str | None = None
    selection_case: SelectionCase | None = None
    """Which selection case chose `new_translation`.

    Derived from the retriever scores with the current case thresholds, so for a
    result cache hit it describes how the cached hits would be selected today.
    """
    selected_reranker_score: float | None = None
    """The reranker's score for `new_translation`, if the reranker scored it."""
    result_cache_hit: bool | None = None
    """Whether the result came from the result cache. None when there was no candidate."""


class Metadata(FrozenBaseModel):
    """Model to hold metadata about the TTC process."""

    persistence_id: str
    eicr_metadata: EICRMetadata | None = None
    ttc_schematron_issues: list[TTCSchematronIssueDetail] | None = None
    processed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    passthrough_reason: PassthroughReason | None = None
    error: str | None = None
    model_info: TTCModelInfo | None = None
    ttc_version: str | None = Field(default_factory=lambda: os.getenv("TTC_VERSION"))
    """The TTC release the Lambda image was built from."""
    git_sha: str | None = Field(default_factory=lambda: os.getenv("GIT_SHA"))
    """The commit the Lambda image was built from."""

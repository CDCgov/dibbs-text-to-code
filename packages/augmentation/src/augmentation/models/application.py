import os

from pydantic import Field

from shared_models import (
    CdaInstanceIdentifier,
    FrozenBaseModel,
    NonstandardCodeInstance,
    PassthroughReason,
)


class NonstandardCodeInstanceMetadata(NonstandardCodeInstance):
    """Model for the metadata for each instance of a nonstandard code.

    This is the same as the `NonstandardCodeInstance` model, but includes the path to the new translation.
    """

    new_translation_xpath: str
    """XPath to the translation added to the augmented eICR with the standard code."""


class Metadata(FrozenBaseModel):
    """Model to hold augmentation metadata."""

    original_eicr_id: CdaInstanceIdentifier
    augmented_eicr_id: CdaInstanceIdentifier
    nonstandard_codes: list[NonstandardCodeInstanceMetadata]
    """List of the nonstandard codes TTC attempted to resolve."""
    error: str | None = None
    passthrough_reason: PassthroughReason | None = None
    original_set_id: CdaInstanceIdentifier | None = None
    """The `setId` of the original eICR, shared by every version of the same eICR."""
    original_version_number: int | None = None
    original_effective_time: str | None = None
    """The raw `effectiveTime` value of the original eICR."""
    augmented_set_id: CdaInstanceIdentifier | None = None
    """The `setId` of the eICR written by augmentation.

    Augmentation assigns a new `setId`, so this differs from `original_set_id` unless
    the original eICR was passed through.
    """
    augmented_version_number: int | None = None
    augmented_effective_time: str | None = None
    """The raw `effectiveTime` value of the eICR written by augmentation."""
    ttc_version: str | None = Field(default_factory=lambda: os.getenv("TTC_VERSION"))
    """The TTC release the Lambda image was built from."""
    git_sha: str | None = Field(default_factory=lambda: os.getenv("GIT_SHA"))
    """The commit the Lambda image was built from."""


class TTCAugmenterOutput(FrozenBaseModel):
    """Output of the augmentation service."""

    persistence_id: str
    augmented_eicr: str
    metadata: Metadata

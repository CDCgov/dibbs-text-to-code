from dataclasses import dataclass

from lxml import etree
from lxml.etree import Element

from shared_models import CdaInstanceIdentifier

CDA_NS = "urn:hl7-org:v3"
CDA_NSMAP = {"cda": CDA_NS}


@dataclass(frozen=True)
class DocumentVersionMetadata:
    """The header values that place an eICR within its set of versions."""

    set_id: CdaInstanceIdentifier | None = None
    version_number: int | None = None
    effective_time: str | None = None


def get_document_version_metadata(root: Element) -> DocumentVersionMetadata:
    """Read the `setId`, `versionNumber`, and `effectiveTime` of an eICR.

    Every value is optional. A missing element, a `setId` with a nullFlavor, or a
    `versionNumber` that is not an integer is returned as None.

    :param root: The `ClinicalDocument` root element, with its namespaces intact.
    :returns: The document version header values.
    """
    set_id = _first(root, "/ClinicalDocument/setId")
    version_number = _first(root, "/ClinicalDocument/versionNumber")
    effective_time = _first(root, "/ClinicalDocument/effectiveTime")

    return DocumentVersionMetadata(
        set_id=(
            CdaInstanceIdentifier(root=set_id.get("root"), extension=set_id.get("extension"))
            if set_id is not None and set_id.get("nullFlavor") is None
            else None
        ),
        version_number=to_version_number(
            version_number.get("value") if version_number is not None else None
        ),
        effective_time=effective_time.get("value") if effective_time is not None else None,
    )


def to_version_number(value: str | None) -> int | None:
    """Convert a `versionNumber` value to an integer, or None if it is not one."""
    if value is None:
        return None
    try:
        return int(value)
    except ValueError:
        return None


def _first(root: Element, xpath: str) -> Element | None:
    results = root.xpath(cda_xpath(xpath), namespaces=CDA_NSMAP)
    return results[0] if results else None


def _parse_eicr_xml(doc_data: str) -> Element:
    """Parse an eICR XML document, preserving all namespace declarations."""
    return etree.fromstring(doc_data.encode("utf-8"))


def cda_xpath(xpath: str) -> str:
    """Prefix unprefixed element steps in an eICR XPath with the 'cda' prefix.

    The augmenter accepts XPaths written against the eICR without namespace
    prefixes (e.g. '/ClinicalDocument/id'). Once the tree carries its real
    namespaces, those XPaths must be rewritten to '/cda:ClinicalDocument/cda:id'
    and evaluated with namespaces={'cda': 'urn:hl7-org:v3'}.

    Leading/trailing whitespace is stripped because schematron `<context>`
    elements emitted upstream often carry surrounding indentation.
    """
    parts = xpath.strip().split("/")
    rewritten = []
    for part in parts:
        if not part or part.startswith("@") or part == "*" or ":" in part or "(" in part:
            rewritten.append(part)
        else:
            rewritten.append(f"cda:{part}")
    return "/".join(rewritten)


def cda_element(tag: str, parent: Element | None = None) -> Element:
    """Create an element in the CDA default namespace (urn:hl7-org:v3)."""
    full_tag = f"{{{CDA_NS}}}{tag}"
    if parent is not None:
        return etree.SubElement(parent, full_tag)
    return etree.Element(full_tag)


def parse_document(xml: str) -> Element:
    """Parse and validate an eICR XML document, raising if empty."""
    if not xml or not xml.strip():
        raise ValueError("Document payload must be a non-empty string!")
    return _parse_eicr_xml(xml)

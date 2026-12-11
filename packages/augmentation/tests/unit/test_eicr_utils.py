from pathlib import Path

from augmentation.services import eicr_utils
from shared_models import CdaInstanceIdentifier

EXAMPLE_EICRS_DIRECTORY = Path(__file__).parent.parent / "assets"
eicr_path = EXAMPLE_EICRS_DIRECTORY / "basic_test_eicr.xml"
with eicr_path.open() as f:
    EICR_OUTPUT = f.read()

covid_ecr_path = EXAMPLE_EICRS_DIRECTORY / "test_eicr_covid.xml"
with covid_ecr_path.open() as f:
    COVID_ECR = f.read()

related_doc_ecr_path = EXAMPLE_EICRS_DIRECTORY / "basic_test_eicr_related_doc.xml"
with related_doc_ecr_path.open() as f:
    RELATED_DOC_ECR = f.read()


class TestEicrUtils:
    def test_parse_eicr_xml_preserves_default_namespace(self):
        result = eicr_utils._parse_eicr_xml(EICR_OUTPUT)
        assert result.tag == f"{{{eicr_utils.CDA_NS}}}ClinicalDocument"
        assert result.nsmap.get(None) == eicr_utils.CDA_NS

    def test_parse_eicr_xml_preserves_sdtc_namespace(self):
        result = eicr_utils._parse_eicr_xml(COVID_ECR)
        assert result.nsmap.get("sdtc") == "urn:hl7-org:sdtc"

    def test_cda_xpath_prefixes_unprefixed_elements(self):
        assert eicr_utils.cda_xpath("/ClinicalDocument/id") == "/cda:ClinicalDocument/cda:id"

    def test_cda_xpath_leaves_attributes_unchanged(self):
        assert (
            eicr_utils.cda_xpath("/ClinicalDocument/id/@root")
            == "/cda:ClinicalDocument/cda:id/@root"
        )

    def test_cda_xpath_strips_surrounding_whitespace(self):
        # Schematron <context> elements often emit XPath surrounded by indentation
        # whitespace; lxml's xpath() is lenient about it but our rewriter must
        # tolerate it too.
        assert (
            eicr_utils.cda_xpath("\n    /ClinicalDocument/component[1]/observation[1]  ")
            == "/cda:ClinicalDocument/cda:component[1]/cda:observation[1]"
        )


class TestGetDocumentVersionMetadata:
    def test_reads_set_id_version_number_and_effective_time(self):
        root = eicr_utils.parse_document(EICR_OUTPUT)

        assert eicr_utils.get_document_version_metadata(root) == eicr_utils.DocumentVersionMetadata(
            set_id=CdaInstanceIdentifier(
                root="1.2.840.114350.1.13.380.3.7.1.1",
                extension="71b21273-c39e-40f9-a932-11e27ba9126d",
            ),
            version_number=1,
            effective_time="20200505150045-0400",
        )

    def test_ignores_parent_document_values(self):
        root = eicr_utils.parse_document(RELATED_DOC_ECR)

        version_metadata = eicr_utils.get_document_version_metadata(root)

        assert version_metadata.set_id == CdaInstanceIdentifier(
            root="1.2.840.114350.1.13.380.3.7.1.1",
            extension="71b21273-c39e-40f9-a932-11e27ba9126d",
        )
        assert version_metadata.version_number == 2  # noqa: PLR2004

    def test_returns_empty_values_when_header_is_missing(self):
        root = eicr_utils.parse_document('<ClinicalDocument xmlns="urn:hl7-org:v3" />')

        assert (
            eicr_utils.get_document_version_metadata(root) == eicr_utils.DocumentVersionMetadata()
        )

    def test_treats_null_flavor_set_id_and_non_integer_version_as_missing(self):
        root = eicr_utils.parse_document(
            """
            <ClinicalDocument xmlns="urn:hl7-org:v3">
                <setId nullFlavor="NI" />
                <versionNumber value="one" />
            </ClinicalDocument>
            """
        )

        assert (
            eicr_utils.get_document_version_metadata(root) == eicr_utils.DocumentVersionMetadata()
        )

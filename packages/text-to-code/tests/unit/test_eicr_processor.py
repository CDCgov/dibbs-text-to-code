from collections.abc import Callable
from pathlib import Path
from unittest.mock import patch

import pytest
from lxml import etree
from lxml.etree import XMLSyntaxError

from shared_models import CdaInstanceIdentifier, DataField
from text_to_code.models import Candidate, LabXPaths
from text_to_code.models.eicr import Metadata
from text_to_code.services.eicr_processor import EicrProcessor
from text_to_code.services.utils import get_config_for_data_field

EXAMPLE_EICRS_DIRECTORY = Path(__file__).parent.parent / "assets"

BASE_XPATH = (
    "/ClinicalDocument/component/structuredBody/component/section/entry/component/observation"
)

NO_MATCH_FOUND_ERROR_MESSAGE = "No ID element found in eICR XML."


class TestEmptyEicrProcessor:
    def test_init(self):
        """Test initialization of an eICR processor.

        This feels like a silly unit test as an eICR processor does not have any public attributes,
        but IDK initialization may become more complicated.
        """
        assert EicrProcessor("<tag />")

    def test_get_text_candidates_empty_xpath(self):
        result = EicrProcessor("<tag />").get_text_candidates("", DataField.LAB_TEST_NAME_RESULTED)
        assert len(result) == 0

    def test_get_text_candidates_logs_when_xpath_lookup_fails(self):
        processor = EicrProcessor("<tag />")
        expected_sub_xpaths = get_config_for_data_field(DataField.LAB_TEST_NAME_RESULTED).xpaths

        with (
            patch.object(processor, "_get_by_xpath", side_effect=etree.XPathError("boom")),
            patch("text_to_code.services.eicr_processor.logger.exception") as mock_exception,
        ):
            result = processor.get_text_candidates(BASE_XPATH, DataField.LAB_TEST_NAME_RESULTED)

        assert result == []
        mock_exception.assert_called_once_with(
            "Failed to extract text candidates from eICR",
            extra={
                "base_xpath": BASE_XPATH,
                "data_field": str(DataField.LAB_TEST_NAME_RESULTED),
                "sub_xpaths": expected_sub_xpaths,
                "sub_xpath": None,
                "full_xpath": None,
                "status": "error",
                "metric_name": "eicr_text_candidates_extraction_raised",
                "extraction_error_count": 1,
            },
        )

    def test_get_text_candidates_logs_when_no_candidates_are_found(self):
        processor = EicrProcessor("<tag />")
        expected_sub_xpaths = get_config_for_data_field(DataField.LAB_TEST_NAME_RESULTED).xpaths

        with patch("text_to_code.services.eicr_processor.logger.info") as mock_info:
            result = processor.get_text_candidates(BASE_XPATH, DataField.LAB_TEST_NAME_RESULTED)

        assert result == []
        mock_info.assert_called_once_with(
            "No text candidates found in eICR",
            extra={
                "base_xpath": BASE_XPATH,
                "data_field": str(DataField.LAB_TEST_NAME_RESULTED),
                "sub_xpaths": expected_sub_xpaths,
                "status": "no_candidates",
                "metric_name": "eicr_text_candidates_no_candidates",
                "no_candidate_count": 0,
            },
        )

    def test_get_text_candidates_continues_when_sub_xpath_lookup_fails(self):
        processor = EicrProcessor("<ClinicalDocument />")
        expected_sub_xpaths = get_config_for_data_field(DataField.LAB_TEST_NAME_RESULTED).xpaths
        failed_sub_xpath = expected_sub_xpaths[0]
        successful_sub_xpath = expected_sub_xpaths[1]

        def sub_xpath_evaluator(sub_xpath: LabXPaths) -> Callable:
            def evaluate(node: etree._Element) -> list[str | etree._Element]:
                if sub_xpath == failed_sub_xpath:
                    raise etree.XPathError("boom")
                if sub_xpath == successful_sub_xpath:
                    return ["successful candidate"]
                return []

            return evaluate

        with (
            patch.object(processor, "_get_by_xpath", return_value=[processor._xml_root]),
            patch(
                "text_to_code.services.eicr_processor._sub_xpath_evaluator",
                side_effect=sub_xpath_evaluator,
            ),
            patch("text_to_code.services.eicr_processor.logger.exception") as mock_exception,
            patch("text_to_code.services.eicr_processor.logger.warning") as mock_warning,
        ):
            result = processor.get_text_candidates(BASE_XPATH, DataField.LAB_TEST_NAME_RESULTED)

        assert result == [Candidate(value="successful candidate", xpath=successful_sub_xpath)]
        mock_exception.assert_called_once_with(
            "Failed to extract text candidates from eICR",
            extra={
                "base_xpath": BASE_XPATH,
                "data_field": str(DataField.LAB_TEST_NAME_RESULTED),
                "sub_xpaths": expected_sub_xpaths,
                "sub_xpath": failed_sub_xpath,
                "full_xpath": f"{BASE_XPATH}/{failed_sub_xpath}",
                "status": "error",
                "metric_name": "eicr_text_candidates_extraction_raised",
                "extraction_error_count": 1,
            },
        )
        mock_warning.assert_called_once_with(
            "Completed eICR text candidate extraction with errors",
            extra={
                "base_xpath": BASE_XPATH,
                "data_field": str(DataField.LAB_TEST_NAME_RESULTED),
                "sub_xpaths": expected_sub_xpaths,
                "status": "error",
                "metric_name": "eicr_text_candidates_extraction_raised",
                "extraction_error_count": 1,
                "candidate_count": 1,
            },
        )

    def test_get_text_candidates_continues_when_sub_node_extraction_fails(self):
        processor = EicrProcessor("<ClinicalDocument />")
        expected_sub_xpaths = get_config_for_data_field(DataField.LAB_TEST_NAME_RESULTED).xpaths
        failed_sub_xpath = expected_sub_xpaths[0]

        def sub_xpath_evaluator(sub_xpath: LabXPaths) -> Callable:
            def evaluate(node: etree._Element) -> list[str | etree._Element]:
                if sub_xpath == failed_sub_xpath:
                    return ["first candidate", processor._xml_root, "second candidate"]
                return []

            return evaluate

        with (
            patch.object(processor, "_get_by_xpath", return_value=[processor._xml_root]),
            patch(
                "text_to_code.services.eicr_processor._sub_xpath_evaluator",
                side_effect=sub_xpath_evaluator,
            ),
            patch.object(
                processor,
                "_extract_text_candidates_from_element",
                side_effect=ValueError("boom"),
            ),
            patch("text_to_code.services.eicr_processor.logger.exception") as mock_exception,
            patch("text_to_code.services.eicr_processor.logger.warning") as mock_warning,
        ):
            result = processor.get_text_candidates(BASE_XPATH, DataField.LAB_TEST_NAME_RESULTED)

        assert result == [
            Candidate(value="first candidate", xpath=failed_sub_xpath),
            Candidate(value="second candidate", xpath=failed_sub_xpath),
        ]
        mock_exception.assert_called_once_with(
            "Failed to extract text candidates from eICR",
            extra={
                "base_xpath": BASE_XPATH,
                "data_field": str(DataField.LAB_TEST_NAME_RESULTED),
                "sub_xpaths": expected_sub_xpaths,
                "sub_xpath": failed_sub_xpath,
                "full_xpath": f"{BASE_XPATH}/{failed_sub_xpath}",
                "status": "error",
                "metric_name": "eicr_text_candidates_extraction_raised",
                "extraction_error_count": 1,
            },
        )
        mock_warning.assert_called_once_with(
            "Completed eICR text candidate extraction with errors",
            extra={
                "base_xpath": BASE_XPATH,
                "data_field": str(DataField.LAB_TEST_NAME_RESULTED),
                "sub_xpaths": expected_sub_xpaths,
                "status": "error",
                "metric_name": "eicr_text_candidates_extraction_raised",
                "extraction_error_count": 1,
                "candidate_count": 2,
            },
        )

    def test_get_text_candidates_logs_no_candidates_when_sub_node_is_empty_text(self):
        processor = EicrProcessor("<ClinicalDocument />")
        expected_sub_xpaths = get_config_for_data_field(DataField.LAB_TEST_NAME_RESULTED).xpaths
        empty_sub_xpath = expected_sub_xpaths[0]

        def sub_xpath_evaluator(sub_xpath: LabXPaths) -> Callable:
            def evaluate(node: etree._Element) -> list[str | etree._Element]:
                if sub_xpath == empty_sub_xpath:
                    return ["   "]
                return []

            return evaluate

        with (
            patch.object(processor, "_get_by_xpath", return_value=[processor._xml_root]),
            patch(
                "text_to_code.services.eicr_processor._sub_xpath_evaluator",
                side_effect=sub_xpath_evaluator,
            ),
            patch("text_to_code.services.eicr_processor.logger.info") as mock_info,
        ):
            result = processor.get_text_candidates(BASE_XPATH, DataField.LAB_TEST_NAME_RESULTED)

        assert result == []
        mock_info.assert_called_once_with(
            "No text candidates found in eICR",
            extra={
                "base_xpath": BASE_XPATH,
                "data_field": str(DataField.LAB_TEST_NAME_RESULTED),
                "sub_xpaths": expected_sub_xpaths,
                "status": "no_candidates",
                "metric_name": "eicr_text_candidates_no_candidates",
                "no_candidate_count": len(expected_sub_xpaths),
            },
        )

    def test_get_text_candidates_extracts_per_node_without_duplicates(self):
        """A base xpath matching multiple nodes yields each node's candidates exactly once."""
        processor = EicrProcessor(
            """
            <ClinicalDocument>
                <component>
                    <structuredBody>
                        <component>
                            <section>
                                <entry>
                                    <component>
                                        <observation>
                                            <code displayName="First lab name." />
                                        </observation>
                                    </component>
                                </entry>
                                <entry>
                                    <component>
                                        <observation>
                                            <code displayName="Second lab name." />
                                        </observation>
                                    </component>
                                </entry>
                            </section>
                        </component>
                    </structuredBody>
                </component>
            </ClinicalDocument>
            """
        )

        result = processor.get_text_candidates(BASE_XPATH, DataField.LAB_TEST_NAME_RESULTED)

        assert result == [
            Candidate(value="First lab name.", xpath=LabXPaths.CODE_DISPLAY_NAME),
            Candidate(value="Second lab name.", xpath=LabXPaths.CODE_DISPLAY_NAME),
        ]

    def test_get_text_candidates_skips_non_element_base_nodes(self):
        """A base xpath selecting attribute nodes yields no candidates instead of crashing.

        Relative sub-xpath evaluation raises TypeError (not XPathError) on lxml
        smart strings; the old absolute-path evaluation just found no matches.
        """
        processor = EicrProcessor(
            '<ClinicalDocument><observation><code code="12345" displayName="Lab name." />'
            "</observation></ClinicalDocument>"
        )

        result = processor.get_text_candidates(
            "/ClinicalDocument/observation/code/@code", DataField.LAB_TEST_NAME_RESULTED
        )

        assert result == []

    def test_resolve_reference_returns_none_for_empty_reference_value(self):
        processor = EicrProcessor("<ClinicalDocument />")

        assert processor.resolve_reference(None) is None
        assert processor.resolve_reference("") is None
        assert processor.resolve_reference("   ") is None

    def test_resolve_reference_returns_none_when_reference_is_missing(self):
        processor = EicrProcessor(
            "<ClinicalDocument><section><text>ID exists</text></section></ClinicalDocument>"
        )

        assert processor.resolve_reference("#missing-id") is None

    def test_get_text_candidates_continues_when_reference_xpath_is_malformed(self):
        processor = EicrProcessor(
            """
            <ClinicalDocument>
                <component>
                    <structuredBody>
                        <component>
                            <section>
                                <entry>
                                    <component>
                                        <observation>
                                            <text>
                                                <reference value="#foo&quot;" />
                                            </text>
                                        </observation>
                                    </component>
                                </entry>
                            </section>
                        </component>
                    </structuredBody>
                </component>
            </ClinicalDocument>
            """
        )
        expected_sub_xpaths = get_config_for_data_field(DataField.LAB_TEST_NAME_RESULTED).xpaths

        with (
            patch("text_to_code.services.eicr_processor.logger.exception") as mock_exception,
            patch("text_to_code.services.eicr_processor.logger.warning") as mock_warning,
        ):
            result = processor.get_text_candidates(BASE_XPATH, DataField.LAB_TEST_NAME_RESULTED)

        assert result == []
        mock_exception.assert_called_once_with(
            "Failed to extract text candidates from eICR",
            extra={
                "base_xpath": BASE_XPATH,
                "data_field": str(DataField.LAB_TEST_NAME_RESULTED),
                "sub_xpaths": expected_sub_xpaths,
                "sub_xpath": LabXPaths.OBSERVATION_TEXT,
                "full_xpath": f"{BASE_XPATH}/{LabXPaths.OBSERVATION_TEXT}",
                "status": "error",
                "metric_name": "eicr_text_candidates_extraction_raised",
                "extraction_error_count": 1,
            },
        )
        mock_warning.assert_called_once_with(
            "Completed eICR text candidate extraction with errors",
            extra={
                "base_xpath": BASE_XPATH,
                "data_field": str(DataField.LAB_TEST_NAME_RESULTED),
                "sub_xpaths": expected_sub_xpaths,
                "status": "error",
                "metric_name": "eicr_text_candidates_extraction_raised",
                "extraction_error_count": 1,
                "candidate_count": 0,
            },
        )

    def test_extract_text_candidates_from_element_includes_child_tail_text(self):
        processor = EicrProcessor(
            """
            <ClinicalDocument>
                <section>
                    <text>
                        <target>first<inner>second</inner>third</target>
                    </text>
                </section>
            </ClinicalDocument>
            """
        )

        element = processor._xml_root.find(".//target")
        assert element is not None

        result = processor._extract_text_candidates_from_element(element)

        assert result == ["first second third third"]


class TestEicrProcessorPreprocessing:
    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            (".AGE", "AGE"),
            (".     AGE", "AGE"),
            (":rbc", "rbc"),
            ("...:::AGE", "AGE"),
            ("WBC  #", "WBC #"),
            ("WBC\t\t#", "WBC #"),
            ("WBC\n\n#", "WBC #"),
            ("WBC  #\u00a0", "WBC #"),
            ("  leuks  ", "leuks"),
            ("=>input<=", "input"),
            ("=> input <=", "input"),
            ("=> .AGE <=", "AGE"),
            ("<=input=>", "input"),
            ("<= input =>", "input"),
            ("<= .AGE =>", "AGE"),
            ("input.", "input."),
            ("input:", "input:"),
            ("WBC >= 10", "WBC >= 10"),
            (">=input<=", ">=input<="),
            ("=>input", "=>input"),
            ("input<=", "input<="),
            ("input=>value<=other", "input=>value<=other"),
            ("<=input=>value<=other", "<=input=>value<=other"),
            ("", ""),
            ("   ", ""),
            (".:", ""),
        ],
    )
    def test_preprocess_text_candidate(self, value: str, expected: str):
        processor = EicrProcessor("<ClinicalDocument />")

        result = processor._preprocess_text_candidate(value)

        assert result == expected

    def test_get_text_candidates_returns_preprocessed_string_candidate(self):
        processor = EicrProcessor("<ClinicalDocument />")
        candidates: list[Candidate] = []

        result = processor._append_text_candidates_from_sub_node(
            candidates=candidates,
            sub_node="  => .WBC   # <=  ",
            xpath=LabXPaths.CODE_DISPLAY_NAME,
        )

        assert result is True
        assert candidates == [
            Candidate(
                value="WBC #",
                xpath=LabXPaths.CODE_DISPLAY_NAME,
            )
        ]

    def test_get_text_candidates_does_not_append_candidate_that_becomes_empty(self):
        processor = EicrProcessor("<ClinicalDocument />")
        candidates: list[Candidate] = []

        result = processor._append_text_candidates_from_sub_node(
            candidates=candidates,
            sub_node=" .: ",
            xpath=LabXPaths.CODE_DISPLAY_NAME,
        )

        assert result is False
        assert candidates == []

    def test_get_text_candidates_preprocesses_element_candidate(self):
        processor = EicrProcessor(
            """
            <ClinicalDocument>
                <text>  =&gt; :rbc   result &lt;=  </text>
            </ClinicalDocument>
            """
        )
        element = processor._xml_root.find(".//text")
        assert element is not None
        candidates: list[Candidate] = []

        result = processor._append_text_candidates_from_sub_node(
            candidates=candidates,
            sub_node=element,
            xpath=LabXPaths.OBSERVATION_TEXT,
        )

        assert result is True
        assert candidates == [
            Candidate(
                value="rbc result",
                xpath=LabXPaths.OBSERVATION_TEXT,
            )
        ]


class TestBadEicr:
    def test_bad_eicr(self):
        eicr_path = EXAMPLE_EICRS_DIRECTORY / "bad_test_eicr.xml"
        with eicr_path.open() as f:
            eicr_output = f.read()

        with pytest.raises(XMLSyntaxError):
            EicrProcessor(eicr_output)


class TestEicrWithInlineComments:
    def test_eicr_with_inline_comments_does_not_crash(self):
        eicr_path = EXAMPLE_EICRS_DIRECTORY / "test_eicr_covid.xml"
        with eicr_path.open() as f:
            eicr_output = f.read()

        processor = EicrProcessor(eicr_output)
        assert processor.eicr_metadata.eicr_id is not None


class TestBasicEicrProcessor:
    @pytest.fixture(scope="class")
    @classmethod
    def eicr_processor(cls) -> EicrProcessor:
        eicr_path = EXAMPLE_EICRS_DIRECTORY / "basic_test_eicr.xml"
        with eicr_path.open() as f:
            eicr_output = f.read()

        return EicrProcessor(eicr_output)

    @pytest.fixture(scope="class")
    @classmethod
    def eicr_metadata(cls, eicr_processor: EicrProcessor) -> Metadata:
        return eicr_processor.eicr_metadata

    @pytest.fixture(scope="class")
    @classmethod
    def candidates(cls, eicr_processor: EicrProcessor) -> list[Candidate]:
        return eicr_processor.get_text_candidates(BASE_XPATH, DataField.LAB_TEST_NAME_RESULTED)

    def test_attribute_candidate(self, candidates: list[Candidate]):
        assert candidates[0] == Candidate(
            value="A custom code in display name.", xpath=LabXPaths.CODE_DISPLAY_NAME
        )

    def test_text_candidate(self, candidates: list[Candidate]):
        assert candidates[1] == Candidate(
            value="A custom code in original text.", xpath=LabXPaths.CODE_ORIGINAL_TEXT
        )

    def test_candidate_count(self, candidates: list[Candidate]):
        expected = 2
        assert len(candidates) == expected

    def test_metadata(self, eicr_metadata: Metadata):
        assert eicr_metadata == Metadata(
            eicr_id=CdaInstanceIdentifier(root="c8516bdc-8bb2-40aa-8dae-20a77546488f"),
            eicr_vendor="Test eCR Vendor Name",
        )

    def test_metadata_when_id_is_missing(self):
        processor = EicrProcessor(
            """
            <ClinicalDocument>
                <author>
                    <assignedAuthor>
                        <assignedAuthoringDevice>
                            <softwareName>Test eCR Vendor Name</softwareName>
                        </assignedAuthoringDevice>
                    </assignedAuthor>
                </author>
            </ClinicalDocument>
            """
        )

        expected = Metadata(eicr_id=None, eicr_vendor="Test eCR Vendor Name")
        assert processor.eicr_metadata == expected

    def test_metadata_when_id_has_null_flavor(self):
        processor = EicrProcessor(
            """
            <ClinicalDocument>
                <id nullFlavor="UNK" />
                <author>
                    <assignedAuthor>
                        <assignedAuthoringDevice>
                            <softwareName>Test eCR Vendor Name</softwareName>
                        </assignedAuthoringDevice>
                    </assignedAuthor>
                </author>
            </ClinicalDocument>
            """
        )

        expected = Metadata(eicr_id=None, eicr_vendor="Test eCR Vendor Name")
        assert processor.eicr_metadata == expected

    def test_metadata_reads_document_version_header(self):
        processor = EicrProcessor(
            """
            <ClinicalDocument xmlns="urn:hl7-org:v3">
                <id root="test-root" />
                <effectiveTime value="20260101010100-0000" />
                <setId root="1.2.840.114350.1.13.380.3.7.1.1" extension="test-set-extension" />
                <versionNumber value="3" />
                <relatedDocument typeCode="RPLC">
                    <parentDocument>
                        <id root="parent-root" />
                        <setId root="parent-set-root" extension="parent-set-extension" />
                        <versionNumber value="2" />
                    </parentDocument>
                </relatedDocument>
            </ClinicalDocument>
            """
        )

        assert processor.eicr_metadata == Metadata(
            eicr_id=CdaInstanceIdentifier(root="test-root"),
            set_id=CdaInstanceIdentifier(
                root="1.2.840.114350.1.13.380.3.7.1.1", extension="test-set-extension"
            ),
            version_number=3,
            effective_time="20260101010100-0000",
        )

    def test_metadata_when_document_version_header_is_missing(self):
        processor = EicrProcessor(
            """
            <ClinicalDocument>
                <id root="test-root" />
            </ClinicalDocument>
            """
        )

        metadata = processor.eicr_metadata
        assert metadata.set_id is None
        assert metadata.version_number is None
        assert metadata.effective_time is None

    def test_metadata_when_set_id_has_null_flavor(self):
        processor = EicrProcessor(
            """
            <ClinicalDocument>
                <id root="test-root" />
                <setId nullFlavor="NI" />
            </ClinicalDocument>
            """
        )

        assert processor.eicr_metadata.set_id is None

    def test_metadata_when_version_number_is_not_an_integer(self):
        processor = EicrProcessor(
            """
            <ClinicalDocument>
                <id root="test-root" />
                <versionNumber value="one" />
            </ClinicalDocument>
            """
        )

        assert processor.eicr_metadata.version_number is None

    def test_metadata_parses_false_displayable(self):
        processor = EicrProcessor(
            """
            <ClinicalDocument>
                <id
                    root="test-root"
                    extension="test-extension"
                    assigningAuthorityName="test-authority"
                    displayable="false"
                />
                <author>
                    <assignedAuthor>
                        <assignedAuthoringDevice>
                            <softwareName>Test eCR Vendor Name</softwareName>
                        </assignedAuthoringDevice>
                    </assignedAuthor>
                </author>
            </ClinicalDocument>
            """
        )

        assert processor.eicr_metadata == Metadata(
            eicr_id=CdaInstanceIdentifier(
                root="test-root",
                extension="test-extension",
                assigning_authority_name="test-authority",
                displayable=False,
                null_flavor=None,
            ),
            eicr_vendor="Test eCR Vendor Name",
        )

    def test_metadata_parses_unknown_displayable_as_none(self):
        processor = EicrProcessor(
            """
            <ClinicalDocument>
                <id
                    root="test-root"
                    extension="test-extension"
                    assigningAuthorityName="test-authority"
                    displayable="not-a-bool"
                />
                <author>
                    <assignedAuthor>
                        <assignedAuthoringDevice>
                            <softwareName>Test eCR Vendor Name</softwareName>
                        </assignedAuthoringDevice>
                    </assignedAuthor>
                </author>
            </ClinicalDocument>
            """
        )

        assert processor.eicr_metadata == Metadata(
            eicr_id=CdaInstanceIdentifier(
                root="test-root",
                extension="test-extension",
                assigning_authority_name="test-authority",
                displayable=None,
                null_flavor=None,
            ),
            eicr_vendor="Test eCR Vendor Name",
        )

    def test_metadata_parses_true_displayable(self):
        processor = EicrProcessor(
            """
            <ClinicalDocument>
                <id
                    root="test-root"
                    extension="test-extension"
                    assigningAuthorityName="test-authority"
                    displayable="true"
                />
                <author>
                    <assignedAuthor>
                        <assignedAuthoringDevice>
                            <softwareName>Test eCR Vendor Name</softwareName>
                        </assignedAuthoringDevice>
                    </assignedAuthor>
                </author>
            </ClinicalDocument>
            """
        )

        assert processor.eicr_metadata == Metadata(
            eicr_id=CdaInstanceIdentifier(
                root="test-root",
                extension="test-extension",
                assigning_authority_name="test-authority",
                displayable=True,
                null_flavor=None,
            ),
            eicr_vendor="Test eCR Vendor Name",
        )


class TestReferences:
    @pytest.fixture(scope="class")
    @classmethod
    def results(cls) -> list[Candidate]:
        eicr_path = EXAMPLE_EICRS_DIRECTORY / "reference_test_eicr.xml"
        with eicr_path.open() as f:
            eicr_output = f.read()

        eicr_processor = EicrProcessor(eicr_output)

        return eicr_processor.get_text_candidates(BASE_XPATH, DataField.LAB_TEST_NAME_RESULTED)

    def test_simple_reference(self, results: list[Candidate]):
        expected = "My reference"
        assert Candidate(value=expected, xpath=LabXPaths.CODE_ORIGINAL_TEXT) in results

    def test_additional_text_in_original(self, results: list[Candidate]):
        expected = "This original text has additional text Even more stuff here"
        assert Candidate(value=expected, xpath=LabXPaths.CODE_TRANSLATION_ORIGINAL_TEXT) in results

    def test_additional_text_reference(self, results: list[Candidate]):
        expected = "My reference"
        assert Candidate(value=expected, xpath=LabXPaths.CODE_TRANSLATION_ORIGINAL_TEXT) in results

    def test_complicated_reference(self, results: list[Candidate]):
        expected = "A more complicated reference With extra nodes"
        assert Candidate(value=expected, xpath=LabXPaths.CODE_TRANSLATION_ORIGINAL_TEXT) in results

    def test_row_reference(self, results: list[Candidate]):
        expected = "My reference A more complicated reference With extra nodes"
        assert Candidate(value=expected, xpath=LabXPaths.OBSERVATION_TEXT) in results

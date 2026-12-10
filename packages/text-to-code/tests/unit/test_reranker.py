import pytest

from text_to_code.models.registry import (
    HIGH_RANK_THRESHOLD,
    HIGH_SCORE,
    LEADER_MARGIN,
    LOW_SCORE,
    MAX_MARGIN,
)
from text_to_code.services.reranker import (
    ScoredResult,
    SelectionCase,
    classify_selection_case,
    rerank,
)


class TestReranker:
    def test_reranker_empty_hits(self) -> None:
        ranks = rerank("Influenza virus A and B and SARS-CoV-2 (COVID-19)", [], [])
        assert len(ranks) == 0

    def test_reranker_single_search_result(self) -> None:
        ranks = rerank(
            "Influenza virus A and B and SARS-CoV-2 (COVID-19)",
            [HIGH_SCORE],
            ["Influenza virus A and B and SARS-CoV-2 (COVID-19)"],
        )
        ranks: list[ScoredResult] = [
            {"code_string": r["code_string"], "score": r["score"]} for r in ranks
        ]
        assert ranks == [
            {
                "code_string": "Influenza virus A and B and SARS-CoV-2 (COVID-19)",
                "score": pytest.approx(0.2510499656200409, abs=1e-6),
            }
        ]

    def test_reranker_multiple_hits(self) -> None:
        nonstandard_in = "albumin/creatinine ratio (acr)"
        search_hits = [
            "Albumin/Creatinine [Ratio] in Urine",
            "Albumin/Creatinine (U) [Mass ratio]",
            "Albumin/Creatinine [Ratio] in 24 hour Urine",
            "Albumin/Creatinine (U) [Molar ratio]",
        ]
        scores = [HIGH_SCORE] * len(search_hits)
        ranks = rerank(nonstandard_in, scores, search_hits)
        ranks: list[ScoredResult] = [
            {"code_string": r["code_string"], "score": r["score"]} for r in ranks
        ]
        assert ranks == [
            {
                "code_string": "Albumin/Creatinine [Ratio] in Urine",
                "score": pytest.approx(0.00029876516782678664, abs=1e-6),
            },
            {
                "code_string": "Albumin/Creatinine [Ratio] in 24 hour Urine",
                "score": pytest.approx(0.00025727905449457467, abs=1e-6),
            },
            {
                "code_string": "Albumin/Creatinine (U) [Mass ratio]",
                "score": pytest.approx(0.00025398150319233537, abs=1e-6),
            },
            {
                "code_string": "Albumin/Creatinine (U) [Molar ratio]",
                "score": pytest.approx(0.00023938287631608546, abs=1e-6),
            },
        ]

    def test_reranker_prunes_hits_outside_margin(self) -> None:
        nonstandard_in = "Influenza virus A and B and SARS-CoV-2 (COVID-19)"
        scores = [
            LOW_SCORE,
            LOW_SCORE - (MAX_MARGIN / 3.0),
            LOW_SCORE - (MAX_MARGIN / 2.0),
            LOW_SCORE - (MAX_MARGIN * 2),
        ]
        search_hits = [
            "Influenza virus A and B and SARS-CoV-2 (COVID-19)",
            "Result Inside Margin",
            "Result Inside Margin",
            "Result Outside Margin",
        ]

        ranks = rerank(nonstandard_in, scores, search_hits)
        ranks: list[ScoredResult] = [
            {"code_string": r["code_string"], "score": r["score"]} for r in ranks
        ]

        assert ranks == [
            {
                "code_string": "Influenza virus A and B and SARS-CoV-2 (COVID-19)",
                "score": pytest.approx(0.2510499656200409, abs=2e-6),
            },
            {
                "code_string": "Result Inside Margin",
                "score": pytest.approx(0.0002987489278893918, abs=2e-6),
            },
            {
                "code_string": "Result Inside Margin",
                "score": pytest.approx(0.0002987489278893918, abs=2e-6),
            },
        ]

    def test_reranker_adds_hit_if_margin_prunes_too_many(self) -> None:
        nonstandard_in = "Influenza virus A and B and SARS-CoV-2 (COVID-19)"
        scores = [
            LOW_SCORE,
            LOW_SCORE - (MAX_MARGIN * 2),
            LOW_SCORE - (MAX_MARGIN * 3),
        ]
        search_hits = [
            "Influenza virus A and B and SARS-CoV-2 (COVID-19)",
            "Result outside margin that will be added back in",
            "Result Outside Margin",
        ]

        ranks = rerank(nonstandard_in, scores, search_hits)
        ranks: list[ScoredResult] = [
            {"code_string": r["code_string"], "score": r["score"]} for r in ranks
        ]

        assert ranks == [
            {
                "code_string": "Influenza virus A and B and SARS-CoV-2 (COVID-19)",
                "score": pytest.approx(0.2510499656200409, abs=1e-6),
            },
            {
                "code_string": "Result Outside Margin",
                "score": pytest.approx(0.0002717081515584141, abs=2e-6),
            },
            {
                "code_string": "Result outside margin that will be added back in",
                "score": pytest.approx(0.00023571359633933753, abs=2e-6),
            },
        ]


class TestClassifySelectionCase:
    def test_perfect_top_score_is_a_perfect_match(self) -> None:
        assert classify_selection_case([1.0, 0.99, 0.98]) == SelectionCase.PERFECT_MATCH

    def test_single_perfect_hit_is_a_perfect_match(self) -> None:
        assert classify_selection_case([1.0]) == SelectionCase.PERFECT_MATCH

    def test_top_score_far_ahead_of_runner_up_is_a_leader(self) -> None:
        top = 0.97
        runner_up = 2.0 * top - LEADER_MARGIN - 0.01

        assert classify_selection_case([top, runner_up]) == SelectionCase.LEADER_MARGIN

    def test_several_high_scores_without_a_leader_are_high_rank(self) -> None:
        scores = [HIGH_RANK_THRESHOLD + 0.02, HIGH_RANK_THRESHOLD + 0.01, 0.5]

        assert classify_selection_case(scores) == SelectionCase.HIGH_RANK_RERANK

    def test_low_scores_fall_through_to_pruned_rerank(self) -> None:
        scores = [HIGH_RANK_THRESHOLD - 0.1, HIGH_RANK_THRESHOLD - 0.11]

        assert classify_selection_case(scores) == SelectionCase.PRUNED_RERANK

    def test_single_imperfect_hit_falls_through_to_pruned_rerank(self) -> None:
        assert classify_selection_case([0.99]) == SelectionCase.PRUNED_RERANK

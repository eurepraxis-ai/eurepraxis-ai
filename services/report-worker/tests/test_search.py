"""Provider responses become the same paper shape. A query body is pure data."""

from __future__ import annotations

from eurepraxis_report.search import (
    elsevier_entries,
    openalex_works,
    opensearch_body,
    semantic_scholar_papers,
)


def test_openalex_drops_a_work_with_no_title():
    works = openalex_works(
        {
            "results": [
                {
                    "display_name": "Hydroxyurea in sickle cell disease",
                    "publication_year": 2020,
                    "ids": {"doi": "https://doi.org/10.1/hu"},
                    "id": "https://openalex.org/W1",
                },
                {"display_name": "", "id": "https://openalex.org/W2"},
            ]
        }
    )

    assert works == [
        {
            "title": "Hydroxyurea in sickle cell disease",
            "doi": "10.1/hu",
            "year": 2020,
            "source": "openalex",
            "id": "https://openalex.org/W1",
        }
    ]


def test_semantic_scholar_reads_the_doi_from_external_ids():
    papers = semantic_scholar_papers(
        {
            "data": [
                {
                    "paperId": "abc",
                    "title": "A paper",
                    "year": 2019,
                    "externalIds": {"DOI": "10.1/a"},
                }
            ]
        }
    )

    assert papers[0]["doi"] == "10.1/a"
    assert papers[0]["source"] == "semantic_scholar"


def test_elsevier_reads_the_dublin_core_fields():
    entries = elsevier_entries(
        {
            "search-results": {
                "entry": [
                    {"dc:title": "A trial", "prism:doi": "10.1/t", "prism:coverDate": "2021-04-01"}
                ]
            }
        }
    )

    assert entries[0]["title"] == "A trial"
    assert entries[0]["year"] == "2021"
    assert entries[0]["source"] == "sciencedirect"


def test_opensearch_queries_passage_text():
    body = opensearch_body("fetal hemoglobin", 10)

    assert body["size"] == 10
    assert body["query"]["match"]["text"]["query"] == "fetal hemoglobin"

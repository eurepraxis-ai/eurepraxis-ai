"""Recognising entities in prose is a precision problem, not a recall one. A
corpus sampled for gene-shaped tokens returns SCD, PTSD, COPD and BERT; a
module that reports those as genes is worse than one that reports nothing."""

from __future__ import annotations

from eurepraxis_research.biology import entities, genes, measures, variants


def keys(text: str) -> set[str]:
    return {e.key for e in entities(text)}


def test_genes_variants_and_measures_are_told_apart():
    found = keys("BCL11A and HBS1L-MYB polymorphisms, with rs1427407, modulate HbF levels.")

    assert "gene:BCL11A" in found
    assert "gene:HBS1L" in found
    assert "gene:MYB" in found
    assert "variant:rs1427407" in found
    # HbF is a protein a paper measures, not a locus it studies.
    assert "measure:HBF" in found


def test_a_disease_abbreviation_is_never_reported_as_a_gene():
    # SCD is the single most common gene-shaped token in this corpus and is
    # not a gene. Reporting it would be wrong on nearly every occurrence.
    assert genes("Patients with SCD were enrolled.") == []


def test_unrelated_uppercase_tokens_are_ignored():
    # Sampling found BERT, a language model, among the gene-shaped tokens.
    assert entities("We fine-tuned BERT on PTSD and COPD abstracts.") == []


def test_measures_carry_what_the_abbreviation_means():
    found = measures("LDH and MCV were recorded.")
    labels = {e.symbol: e.label for e in found}

    assert labels["LDH"] == "lactate dehydrogenase"
    assert labels["MCV"] == "mean corpuscular volume"


def test_variants_are_matched_by_pattern_because_nothing_collides():
    found = {e.symbol for e in variants("Carriers of rs4671393 and rs7557939.")}

    assert found == {"rs4671393", "rs7557939"}


def test_variant_matching_is_case_insensitive_and_normalised():
    assert variants("RS1427407")[0].symbol == "rs1427407"


def test_a_number_that_merely_follows_rs_is_not_a_variant():
    assert variants("rs 1427407") == []
    assert variants("errs12345") == []


def test_hgvs_changes_are_recognised():
    assert "change:p.Glu6Val" in keys("The p.Glu6Val substitution defines HbS.")


def test_an_ambiguous_symbol_can_be_requested_explicitly():
    # Withheld by default, available when a caller knows its corpus.
    assert genes("EGFR amplification", allow_ambiguous=False) == []
    assert genes("EGFR amplification", allow_ambiguous=True)[0].symbol == "EGFR"


def test_entities_are_deduplicated():
    found = entities("BCL11A again and BCL11A once more, rs1427407 and rs1427407.")

    assert len(found) == len({e.key for e in found})


def test_prose_with_no_entities_yields_none():
    assert entities("The study was retrospective and single-centre.") == []

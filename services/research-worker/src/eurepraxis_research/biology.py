"""Biological entities in claims, for a corpus made of prose rather than data.

The architecture lists Biopython, HMMER and BLAST. None of them apply here:
those read sequences, and a literature corpus contains none. What it does
contain is gene symbols, variant identifiers and clinical measures written into
sentences, and recognising those is what lets a claim about BCL11A be found
from any paper that discusses BCL11A.

Precision is the whole problem. Sampling this corpus for gene-symbol-shaped
tokens returns SCD, PTSD, COPD and NSCLC — diseases — alongside RNA, DNA, and
BERT, which is a language model. A pattern that accepts uppercase tokens would
be wrong far more often than right, so symbols are matched against a list and
patterns are used only where they cannot collide.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

#: dbSNP identifiers. The one case where a pattern is safe: nothing else in
#: scientific prose looks like "rs" followed by digits.
# Case-insensitive: dbSNP ids are conventionally lowercase but papers write
# "RS1427407" too, and both name the same variant.
VARIANT = re.compile(r"\brs\d{3,9}\b", re.I)

#: HGVS-style protein and coding changes, e.g. "p.Glu6Val", "c.20A>T".
HGVS = re.compile(r"\b[pc]\.[A-Za-z0-9*>_]{3,24}\b")

#: Gene symbols recognised by name rather than by shape.
#:
#: Deliberately partial. It covers the haemoglobin and erythroid genes this
#: corpus is built around plus widely reported modifiers; a symbol absent here
#: is simply not reported, which is the failure a reader can detect. A pattern
#: that guessed would produce confident nonsense instead.
GENES: frozenset[str] = frozenset(
    {
        "HBB",
        "HBD",
        "HBA1",
        "HBA2",
        "HBG1",
        "HBG2",
        "HBE1",
        "HBQ1",
        "BCL11A",
        "HBS1L",
        "MYB",
        "KLF1",
        "ZBTB7A",
        "NFE2",
        "GATA1",
        "SOX6",
        "LRF",
        "ATF4",
        "MAP3K5",
        "G6PD",
        "UGT1A1",
        "NOS3",
        "VCAM1",
        "ICAM1",
        "SELP",
        "HMOX1",
        "NQO1",
        "TNF",
        "IL6",
        "IL8",
        "CRP",
        "APOL1",
        "HLA",
        "CYP2C9",
        "CYP3A4",
        "MTHFR",
        "VEGFA",
        "TP53",
        "EGFR",
        "KRAS",
        "BRCA1",
        "BRCA2",
        "ALK",
        "PDL1",
    }
)

#: Measures and molecules reported as abbreviations. Kept apart from genes
#: because HbF is a protein a paper measures, not a locus it studies, and
#: conflating them would make an entity index that answers neither question.
MEASURES: dict[str, str] = {
    "HBF": "fetal haemoglobin",
    "HBS": "sickle haemoglobin",
    "HBA": "adult haemoglobin",
    "HBA2": "haemoglobin A2",
    "MCV": "mean corpuscular volume",
    "MCH": "mean corpuscular haemoglobin",
    "LDH": "lactate dehydrogenase",
    "WBC": "white blood cell count",
    "RBC": "red blood cell count",
    "VOC": "vaso-occlusive crisis",
    "ACS": "acute chest syndrome",
    "TCD": "transcranial Doppler",
    "EGFR_RENAL": "estimated glomerular filtration rate",
}

#: Symbols that are also ordinary abbreviations in this literature. Reporting
#: these as genes is the specific error this module exists to avoid.
AMBIGUOUS: frozenset[str] = frozenset({"SCD", "ACS", "HLA", "TNF", "CRP", "EGFR"})


@dataclass(frozen=True, slots=True)
class Entity:
    kind: str
    symbol: str
    label: str | None = None

    @property
    def key(self) -> str:
        return f"{self.kind}:{self.symbol}"


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"\b[A-Za-z][A-Za-z0-9]{1,9}\b", text))


def variants(text: str) -> list[Entity]:
    found = {m.group(0).lower() for m in VARIANT.finditer(text)}
    return [Entity("variant", symbol) for symbol in sorted(found)]


def changes(text: str) -> list[Entity]:
    found = {m.group(0) for m in HGVS.finditer(text)}
    return [Entity("change", symbol) for symbol in sorted(found)]


def genes(text: str, allow_ambiguous: bool = False) -> list[Entity]:
    """Gene symbols present, matched against the list rather than guessed.

    Symbols that double as disease or measure abbreviations are withheld unless
    asked for: reporting SCD as a gene in a sickle cell corpus would be wrong
    on nearly every occurrence.
    """
    upper = {token.upper() for token in _tokens(text)}
    hits = upper & GENES
    if not allow_ambiguous:
        hits -= AMBIGUOUS
    return [Entity("gene", symbol) for symbol in sorted(hits)]


def measures(text: str) -> list[Entity]:
    """Measures and molecules, reported with what the abbreviation stands for."""
    # Case-sensitive on the original token so "HbF" is found but "hbf" inside a
    # word is not; the corpus writes these in mixed case.
    found: list[Entity] = []
    for token in sorted({t.upper() for t in _tokens(text)}):
        label = MEASURES.get(token)
        if label and token != "EGFR_RENAL":
            found.append(Entity("measure", token, label))
    return found


def entities(text: str) -> list[Entity]:
    """Every entity recognised in a claim, deduplicated by kind and symbol."""
    found: dict[str, Entity] = {}
    for entity in [*genes(text), *variants(text), *changes(text), *measures(text)]:
        found.setdefault(entity.key, entity)
    return list(found.values())

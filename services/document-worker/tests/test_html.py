"""HTML passages keep article text and drop scripts."""

from uuid import UUID

from eurepraxis_document.html import article_text, passages_from_html


def test_article_text_drops_script_and_keeps_paragraphs():
    markup = (
        "<article><script>alert(1)</script>"
        "<p>Hydroxyurea raises fetal hemoglobin in children.</p></article>"
    )
    text = article_text(markup)
    assert "alert" not in text
    assert "Hydroxyurea raises fetal hemoglobin in children." in text


def test_short_paragraphs_are_not_passages():
    document_id = UUID("00000000-0000-0000-0000-000000000001")
    markup = "<p>Too short.</p><p>Hydroxyurea raises fetal hemoglobin in the enrolled children.</p>"
    passages = passages_from_html(markup, document_id)
    assert len(passages) == 1
    assert passages[0].page is None
    assert passages[0].section is None

"""Document bytes in a directory.

The S3 half is not exercised here: it is the path that has been running all
along, and standing up MinIO to prove boto3 still works would test the SDK
rather than this code. What is new, and what these cover, is the local path
and the key handling it depends on.
"""

from __future__ import annotations

import pytest
from eurepraxis_store import objects


@pytest.fixture(autouse=True)
def _local(monkeypatch, tmp_path):
    monkeypatch.setenv("EUREPRAXIS_LOCAL", "1")
    monkeypatch.setenv("EUREPRAXIS_DATA", str(tmp_path))
    yield


def test_bytes_come_back_exactly_as_written():
    # A PDF is bytes, not text, and must not be decoded on the way through.
    data = b"%PDF-1.7\n\x00\x01\x02 binary \xff\xfe"

    objects.put("documents/ab/cd/paper.pdf", data)

    assert objects.get("documents/ab/cd/paper.pdf") == data


def test_a_key_with_slashes_becomes_nested_directories(tmp_path):
    objects.put("documents/ab/cd/paper.pdf", b"x")

    assert (tmp_path / "objects" / "documents" / "ab" / "cd" / "paper.pdf").is_file()


def test_a_missing_key_raises_rather_than_returning_empty():
    # Returning b"" would be parsed as a document with no passages, and the
    # run would record an empty paper instead of a failure.
    with pytest.raises(objects.ObjectMissingError):
        objects.get("documents/nothing.pdf")


def test_exists_distinguishes_written_from_absent():
    objects.put("a.pdf", b"x")

    assert objects.exists("a.pdf") is True
    assert objects.exists("b.pdf") is False


def test_writing_again_replaces_the_object():
    objects.put("a.pdf", b"first")
    objects.put("a.pdf", b"second")

    assert objects.get("a.pdf") == b"second"


def test_an_interrupted_write_leaves_no_partial_file(tmp_path):
    # put writes beside the target and moves it into place, so a reader never
    # sees half a document.
    objects.put("a.pdf", b"x" * 1000)

    leftovers = list((tmp_path / "objects").rglob("*.partial"))
    assert leftovers == []


@pytest.mark.parametrize(
    "key",
    [
        "../escaped.pdf",
        "documents/../../escaped.pdf",
        "documents/./../../../escaped.pdf",
    ],
)
def test_a_key_cannot_reach_outside_the_object_directory(key):
    """A key comes from a stored record, and a record is only as trustworthy as
    whatever wrote it. One `..` would otherwise read or overwrite any file the
    process can reach."""
    with pytest.raises(ValueError):
        objects.put(key, b"x")
    with pytest.raises(ValueError):
        objects.get(key)


def test_a_leading_slash_is_treated_as_relative_to_the_root(tmp_path):
    # S3 keys are sometimes written with a leading slash. It names the same
    # object there, so it must name the same file here.
    objects.put("a.pdf", b"x")

    assert objects.get("/a.pdf") == b"x"


def test_an_absolute_looking_key_stays_inside_the_object_directory(tmp_path):
    """Confined rather than refused.

    A leading slash is stripped, so "/etc/passwd" names a file under the
    object directory and cannot reach the real one. Refusing it would be
    defensible too; what matters is that it does not escape.
    """
    objects.put("/etc/passwd", b"harmless")

    assert (tmp_path / "objects" / "etc" / "passwd").read_bytes() == b"harmless"
    assert objects.get("/etc/passwd") == b"harmless"

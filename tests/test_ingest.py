"""Pinned download: the file is refused when its SHA-256 does not match (no network: urlretrieve is faked)."""
import hashlib

import pytest

from rag import config, ingest


def fake_urlretrieve(content: bytes):
    def _get(url, dest):
        fake_urlretrieve.url = url
        with open(dest, "wb") as f:
            f.write(content)
    return _get


def test_good_checksum_is_accepted_and_revision_is_in_url(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(ingest.urllib.request, "urlretrieve", fake_urlretrieve(b"parquet bytes"))
    p = ingest.download("someone/code", "abc1234def", hashlib.sha256(b"parquet bytes").hexdigest())
    assert p.exists() and "/resolve/abc1234def/" in fake_urlretrieve.url


def test_bad_checksum_is_refused_and_file_removed(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(ingest.urllib.request, "urlretrieve", fake_urlretrieve(b"tampered"))
    with pytest.raises(RuntimeError, match="SHA-256 mismatch"):
        ingest.download("someone/code", "abc1234def", "0" * 64)
    assert not list(tmp_path.glob("*.parquet"))

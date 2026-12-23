"""Small checks for the threaded decoder policy and deferred format detection."""

import io
import lzma
import sys

import pytest

import lzma_mt
from lzma_mt import lzma_mt as native


OVERRIDE = "LZMA_MT_ASSUME_CVE_2025_31115_FIXED"


def test_small_multiblock_roundtrip():
    # Use the ambient policy. A 1 MiB input spans two blocks at preset 0.
    data = bytes(range(256)) * 4096
    encoded = lzma_mt.compress(data, preset=0, threads=2)
    assert lzma_mt.decompress(encoded, threads=2, memlimit=16 << 20) == data
    decoder = lzma_mt.LZMADecompressor(format=lzma.FORMAT_XZ, threads=2)
    assert decoder.decompress(encoded, max_length=17) == data[:17]
    assert decoder.decompress(b"") == data[17:]
    assert decoder.eof
    with lzma_mt.open(io.BytesIO(encoded), threads=2) as f:
        assert f.read() == data


@pytest.mark.parametrize("value", [None, "", "0", "true", "1"])
def test_backport_override(monkeypatch, value):
    if value is None:
        monkeypatch.delenv(OVERRIDE, raising=False)
    else:
        monkeypatch.setenv(OVERRIDE, value)

    # Exercise both sides of the version boundary on any installed liblzma.
    for version in (50030030, 50040052, 50080002):
        assert native._mt_decoder_allowed(version) is (value == "1")
    assert native._mt_decoder_allowed(50080012)
    if value == "1":
        assert lzma_mt.is_mt_decoder_safe()


@pytest.mark.parametrize("threads", [1, 2])
def test_override_respects_thread_choice(monkeypatch, threads):
    # With FORMAT_AUTO only the MT path delegates legacy data to Python.
    # This checks the actual decoder selection without invoking a potentially
    # unpatched MT decoder on CI machines.
    encoded = lzma.compress(b"legacy", format=lzma.FORMAT_ALONE, preset=0)
    factory = lzma.LZMADecompressor
    calls = []

    def track_fallback(**kwargs):
        calls.append(kwargs)
        return factory(**kwargs)

    monkeypatch.setenv(OVERRIDE, "1")
    monkeypatch.setattr(lzma, "LZMADecompressor", track_fallback)
    decoder = lzma_mt.LZMADecompressor(threads=threads)
    assert decoder.decompress(encoded) == b"legacy"
    assert len(calls) == (1 if threads == 2 else 0)


@pytest.mark.skipif(sys.version_info < (3, 12), reason="Python buffer protocol hook")
def test_fallback_selected_while_acquiring_input(monkeypatch):
    monkeypatch.setenv(OVERRIDE, "1")
    encoded = lzma.compress(b"legacy", format=lzma.FORMAT_ALONE, preset=0)
    decoder = lzma_mt.LZMADecompressor(threads=2)

    class Remainder:
        def __buffer__(self, flags):
            # Simulate another call selecting the fallback before the outer
            # call acquires the lock. No threads or timing assumptions needed.
            assert decoder.decompress(encoded[:1]) == b""
            return memoryview(encoded)[1:]

    assert decoder.decompress(Remainder(), max_length=0) == b""
    assert decoder.decompress(b"") == b"legacy"
    assert decoder.eof

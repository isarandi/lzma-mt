"""Concatenated XZ streams, including padding split across file reads."""

import io
import lzma

import pytest

import lzma_mt


FIRST = lzma.compress(b"first", preset=0)
SECOND = lzma.compress(b"second", preset=1)


class SmallReads(io.BytesIO):
    def read(self, size=-1):
        return super().read(min(3, size) if size >= 0 else 3)


@pytest.mark.parametrize("threads", [1, 2])
@pytest.mark.parametrize("format", [lzma.FORMAT_XZ, lzma.FORMAT_AUTO])
def test_padded_members(threads, format):
    encoded = FIRST + bytes(4) + SECOND + bytes(8)
    assert lzma_mt.decompress(encoded, format=format, threads=threads) == b"firstsecond"


@pytest.mark.parametrize("threads", [1, 2])
@pytest.mark.parametrize("source", [io.BytesIO, SmallReads])
def test_file_padding_and_rewind(threads, source):
    encoded = FIRST + bytes(8) + SECOND + bytes(4)
    with lzma_mt.open(source(encoded), threads=threads) as f:
        assert f.read() == b"firstsecond"
        f.seek(3)
        assert f.read() == b"stsecond"


def test_incremental_decoder_preserves_padding():
    decoder = lzma_mt.LZMADecompressor()
    assert decoder.decompress(FIRST + bytes(4) + SECOND) == b"first"
    assert decoder.unused_data == bytes(4) + SECOND


def test_padding_between_empty_streams():
    empty = lzma.compress(b"", preset=0)
    encoded = empty + bytes(4) + empty + bytes(8) + SECOND
    assert lzma_mt.decompress(encoded) == b"second"
    with lzma_mt.open(SmallReads(encoded)) as f:
        assert f.read() == b"second"

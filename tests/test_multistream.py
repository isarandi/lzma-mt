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


@pytest.mark.parametrize("threads", [1, 2])
def test_later_memory_limit_error(threads):
    # Preset 0 fits, but preset 1 needs a larger decoder dictionary.
    assert lzma_mt.decompress(FIRST, threads=threads, memlimit=1 << 20) == b"first"
    with pytest.raises(lzma.LZMAError, match="Memory usage limit"):
        lzma_mt.decompress(FIRST + SECOND, threads=threads, memlimit=1 << 20)


@pytest.mark.parametrize("threads", [1, 2])
@pytest.mark.parametrize("padding", [b"", bytes(4)])
def test_later_corrupt_footer(threads, padding):
    encoded = FIRST + padding + SECOND[:-1] + b"?"
    with pytest.raises(lzma.LZMAError):
        lzma_mt.decompress(encoded, threads=threads)
    for source in (io.BytesIO, SmallReads):
        with lzma_mt.open(source(encoded), threads=threads) as f:
            with pytest.raises(lzma.LZMAError):
                f.read()


@pytest.mark.parametrize("threads", [1, 2])
def test_strict_trailing_data(threads):
    encoded = FIRST + bytes(4) + SECOND + bytes(4)
    junk = b"this is not a valid lzma stream"
    assert lzma_mt.decompress(encoded + junk, threads=threads) == b"firstsecond"
    assert lzma_mt.decompress(encoded, strict=True, threads=threads) == b"firstsecond"
    for trailer in (junk, bytes(1), bytes(3), bytes(5)):
        with pytest.raises(lzma.LZMAError):
            lzma_mt.decompress(encoded + trailer, threads=threads, strict=True)
        with lzma_mt.open(io.BytesIO(encoded + trailer), threads=threads, strict=True) as f:
            with pytest.raises((lzma.LZMAError, EOFError)):
                f.read()


def test_strict_write_rejected_before_open(tmp_path):
    path = tmp_path / "data.xz"
    path.write_bytes(FIRST)
    with pytest.raises(ValueError):
        lzma_mt.open(path, "wb", strict=True)
    assert path.read_bytes() == FIRST


def test_strict_legacy_and_raw():
    filters = [{"id": lzma.FILTER_LZMA2, "preset": 0}]
    for kwargs in (dict(format=lzma.FORMAT_RAW, filters=filters),
                   dict(format=lzma.FORMAT_ALONE)):
        stream = lzma.compress(b"ok", **kwargs)
        assert lzma_mt.decompress(stream + stream, strict=True, **kwargs) == b"okok"
        with pytest.raises(lzma.LZMAError):
            lzma_mt.decompress(stream + b"bad data", strict=True, **kwargs)

"""Tests for decompressor input buffer handling - adapted from CPython's test_lzma.py

These tests verify correct behavior when the decompressor's internal input
buffer is reused, extended, or has data moved within it.
"""


import random
import sys
import tracemalloc

import pytest

import lzma_mt


# Generate test data - needs to be large enough that compressed size > 300 bytes
# for the input buffer tests to work properly
INPUT = (b"The quick brown fox jumps over the lazy dog. " * 500 +
         bytes(range(256)) * 20)  # Add some incompressible data
COMPRESSED_XZ = lzma_mt.compress(INPUT)
assert len(COMPRESSED_XZ) > 350, f"Compressed size {len(COMPRESSED_XZ)} too small for tests"


class TestDecompressorInputBuffer:
    """Test decompressor input buffer edge cases.

    Adapted from CPython Lib/test/test_lzma.py::CompressorDecompressorTestCase
    """

    @pytest.mark.skipif(tracemalloc.is_tracing(), reason="Requires isolated allocation tracing")
    def test_small_reads_do_not_copy_the_remaining_input(self):
        data = random.Random(42).randbytes(128 * 1024)
        encoded = lzma_mt.compress(data, preset=0)
        decoder = lzma_mt.LZMADecompressor()
        start = decoder.decompress(encoded, 100)
        # Start after liblzma initialization. A single copy of the remaining
        # compressed input would already exceed this budget.
        tracemalloc.start()
        try:
            chunks = [decoder.decompress(b"", 100) for _ in range(4)]
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        assert peak < len(encoded) // 2
        assert start + b"".join(chunks) + decoder.decompress(b"") == data

    @pytest.mark.parametrize("threads", [1, 2])
    def test_append_while_draining_and_preserve_tail(self, threads):
        data = random.Random(43).randbytes(8192)
        encoded = lzma_mt.compress(data, preset=0) + b"tail"
        decoder = lzma_mt.LZMADecompressor(threads=threads)
        out = bytearray(decoder.decompress(encoded[:4096], 3072))
        for pos in range(4096, len(encoded), 127):
            chunk = bytearray(encoded[pos:pos + 127])
            out.extend(decoder.decompress(chunk, 17))
            chunk[:] = bytes(len(chunk))
        out.extend(decoder.decompress(b""))
        assert out == data
        assert decoder.eof and decoder.unused_data == b"tail"
        assert type(decoder.unused_data) is bytes

    @pytest.mark.parametrize("threads", [1, 2])
    def test_zero_limit_parses_header(self, threads):
        decoder = lzma_mt.LZMADecompressor(threads=threads)
        assert decoder.decompress(COMPRESSED_XZ, 0) == b""
        assert decoder.check == lzma_mt.CHECK_CRC64
        assert not decoder.needs_input
        assert decoder.decompress(b"") == INPUT

    def test_zero_limit_rejects_bad_xz_header(self):
        decoder = lzma_mt.LZMADecompressor(format=lzma_mt.FORMAT_XZ)
        with pytest.raises(lzma_mt.LZMAError):
            decoder.decompress(b"invalid header", 0)

    @pytest.mark.parametrize("limit, error", [(None, TypeError), (sys.maxsize + 1, OverflowError)])
    def test_invalid_length_preserves_buffer(self, limit, error):
        decoder = lzma_mt.LZMADecompressor()
        assert decoder.decompress(COMPRESSED_XZ, max_length=0) == b""
        with pytest.raises(error):
            decoder.decompress(b"", max_length=limit)
        assert decoder.decompress(b"") == INPUT
        assert decoder.eof

    def test_decompressor_inputbuf_1(self):
        """Test reusing input buffer after moving existing contents to beginning.

        Adapted from CPython test_decompressor_inputbuf_1
        """
        lzd = lzma_mt.LZMADecompressor()
        out = []

        # Create input buffer and fill it
        assert lzd.decompress(COMPRESSED_XZ[:100], max_length=0) == b''

        # Retrieve some results, freeing capacity at beginning of input buffer
        out.append(lzd.decompress(b'', max_length=2))

        # Add more data that fits into input buffer after moving existing
        # data to beginning
        out.append(lzd.decompress(COMPRESSED_XZ[100:105], max_length=15))

        # Decompress rest of data
        out.append(lzd.decompress(COMPRESSED_XZ[105:]))
        assert b''.join(out) == INPUT

    def test_decompressor_inputbuf_2(self):
        """Test reusing input buffer by appending data at the end right away.

        Adapted from CPython test_decompressor_inputbuf_2
        """
        lzd = lzma_mt.LZMADecompressor()
        out = []

        # Create input buffer and empty it
        assert lzd.decompress(COMPRESSED_XZ[:200], max_length=0) == b''
        out.append(lzd.decompress(b''))

        # Fill buffer with new data
        out.append(lzd.decompress(COMPRESSED_XZ[200:280], max_length=2))

        # Append some more data, not enough to require resize
        out.append(lzd.decompress(COMPRESSED_XZ[280:300], max_length=2))

        # Decompress rest of data
        out.append(lzd.decompress(COMPRESSED_XZ[300:]))
        assert b''.join(out) == INPUT

    def test_decompressor_inputbuf_3(self):
        """Test reusing input buffer after extending it.

        Adapted from CPython test_decompressor_inputbuf_3
        """
        lzd = lzma_mt.LZMADecompressor()
        out = []

        # Create almost full input buffer
        out.append(lzd.decompress(COMPRESSED_XZ[:200], max_length=5))

        # Add even more data to it, requiring resize
        out.append(lzd.decompress(COMPRESSED_XZ[200:300], max_length=5))

        # Decompress rest of data
        out.append(lzd.decompress(COMPRESSED_XZ[300:]))
        assert b''.join(out) == INPUT

    def test_decompressor_inputbuf_empty_then_data(self):
        """Test feeding empty bytes then real data."""
        lzd = lzma_mt.LZMADecompressor()
        out = []

        # Feed empty data multiple times
        out.append(lzd.decompress(b''))
        out.append(lzd.decompress(b''))

        # Now feed real data
        out.append(lzd.decompress(COMPRESSED_XZ))
        assert b''.join(out) == INPUT

    def test_decompressor_inputbuf_byte_by_byte(self):
        """Test decompressing one byte at a time."""
        lzd = lzma_mt.LZMADecompressor()
        out = []

        for i in range(len(COMPRESSED_XZ)):
            chunk = lzd.decompress(COMPRESSED_XZ[i:i+1])
            out.append(chunk)
            if lzd.eof:
                break

        assert b''.join(out) == INPUT

    def test_decompressor_inputbuf_max_length_zero(self):
        """Test max_length=0 buffers input without producing output."""
        lzd = lzma_mt.LZMADecompressor()

        # Feed all data with max_length=0
        result = lzd.decompress(COMPRESSED_XZ, max_length=0)
        assert result == b''
        assert not lzd.eof
        assert not lzd.needs_input

        # Now decompress everything
        result = lzd.decompress(b'')
        assert result == INPUT
        assert lzd.eof

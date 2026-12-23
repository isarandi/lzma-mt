# LZMA Multi-Threaded

Multi-threaded LZMA/XZ compression for Python.

A drop-in replacement for Python's `lzma` module with multi-threading support, implemented as a Cython wrapper around liblzma.

## Installation

```bash
pip install lzma-mt
```

### Build from source

Requires liblzma development headers:

```bash
# Ubuntu/Debian
sudo apt install liblzma-dev

# macOS
brew install xz

# Fedora/RHEL
sudo dnf install xz-devel
```

Then install:

```bash
pip install .
```

## Usage

### Quick start

```python
import lzma_mt

# Compress with 4 threads
compressed = lzma_mt.compress(data, threads=4)

# Decompress with 4 threads
decompressed = lzma_mt.decompress(compressed, threads=4)

# Use threads=0 for auto-detect based on CPU count
compressed = lzma_mt.compress(data, threads=0)
```

### Drop-in replacement for lzma

The API follows Python's `lzma` module and adds `threads` for parallelism
and `strict` for checking trailing data.

```python
import lzma_mt

# One-shot compression/decompression
compressed = lzma_mt.compress(data, preset=6, threads=4)
decompressed = lzma_mt.decompress(compressed, threads=4)

# Streaming compression
compressor = lzma_mt.LZMACompressor(preset=6, threads=4)
out = compressor.compress(chunk1)
out += compressor.compress(chunk2)
out += compressor.flush()

# Streaming decompression
decompressor = lzma_mt.LZMADecompressor(threads=4)
result = decompressor.decompress(compressed)

# File I/O
with lzma_mt.open("file.xz", "wb", threads=4) as f:
    f.write(data)

with lzma_mt.open("file.xz", "rb", threads=4) as f:
    data = f.read()
```

### All lzma constants are available

```python
from lzma_mt import (
    FORMAT_XZ, FORMAT_ALONE, FORMAT_RAW, FORMAT_AUTO,
    CHECK_CRC64, CHECK_SHA256, CHECK_NONE,
    PRESET_DEFAULT, PRESET_EXTREME,
    # ... all other lzma constants
)
```

## Thread parameter

The `threads` parameter controls parallelism:

| Value | Behavior |
|-------|----------|
| `1` | Single-threaded (default). Uses the same liblzma code paths as the stdlib; compressed output is byte-identical to `lzma.compress()` |
| `0` | Auto-detect based on CPU count |
| `N` | Use N threads |

Multi-threading is only used for XZ format (`FORMAT_XZ`). Other formats fall back to the single-threaded stdlib implementation; with `FORMAT_AUTO`, the container format is detected from the data, so legacy `.lzma` files work too.

### Concatenated XZ streams

`decompress()` and `open()` read consecutive XZ streams, including streams
separated or followed by padding in multiples of four zero bytes.
`LZMADecompressor` stops after one stream and preserves every following
byte in `unused_data`, including any padding.

Once the next XZ magic bytes are recognized, corruption or a decoder memory
limit error raises `LZMAError` even if earlier streams were valid. Python's
`lzma.decompress()` can return just the earlier output in this case.

By default, unrecognized trailing junk can still be ignored. Pass
`strict=True` to `decompress()`, `open()` or `LZMAFile` to reject it. For
files, read through EOF to check the entire input. Closing a partially read
file does not validate the remaining data.

```python
data = lzma_mt.decompress(encoded, threads=2, strict=True)
with lzma_mt.open("archive.xz", "rb", strict=True) as f:
    data = f.read()
```

## Security

### CVE-2025-31115

Upstream xz-utils 5.3.3alpha through 5.8.0 have a use-after-free bug in
the multi-threaded decoder. For these versions, the library defaults to
single-threaded decoding even when multiple threads are requested.
Compression is unaffected. The default `threads=1` always stays single-threaded.

The wheel build pins liblzma from XZ Utils 5.8.5. Local builds normally
link against the system library. Use 5.8.5 or newer, or a distribution
build with the [LZMA2 encoder fix](https://github.com/tukaani-project/xz/security/advisories/GHSA-vhhh-g38j-pr8q)
backported. The decoder override below has no effect on this encoder issue.

Check whether the library allows multi-threaded decoding on your system.

```python
import lzma_mt

print(lzma_mt.get_xz_version())      # e.g., "5.8.5"
print(lzma_mt.is_mt_decoder_safe())  # Includes the backport override below
```

Some distributions backport the fix without changing the upstream version
reported by liblzma. **Only if you have verified that the linked liblzma
includes the fix**, you can opt in for a single process.

```bash
LZMA_MT_ASSUME_CVE_2025_31115_FIXED=1 python my_script.py
```

Only the exact value `1` enables the override. Each new decoder reads the
setting when constructed. The override also makes `is_mt_decoder_safe()`
return `True` based on your assertion. It cannot verify the patch. Leave
the variable unset if you are unsure.

### Memory limits

For untrusted input, set a decoder memory limit and bound the total output
separately. Use streaming with `max_length` on each call and track the total
number of bytes returned.

```python
# Limit decoder working memory to 100 MiB
lzma_mt.decompress(data, memlimit=100 * 1024 * 1024, threads=4)

# Or with streaming
decompressor = lzma_mt.LZMADecompressor(memlimit=100 * 1024 * 1024, threads=4)
```

## Thread safety

Compressor and decompressor instances are internally locked and safe to use from multiple Python threads. However:

- **Compressor**: Interleaved `compress()` calls produce output in undefined order
- **Decompressor**: Decompression is inherently sequential

For predictable results, use one instance per thread.

## Performance

Multi-threaded compression scales well with CPU cores. Decompression scaling depends on the compressed data having multiple independent blocks.

Benchmarks on Wikipedia text (enwik8), comparing lzma_mt, Python's stdlib lzma, and the xz command-line tool (AMD Ryzen 9 5900X, 12 cores / 24 threads, 64 GB RAM):

![Benchmark results](benchmark/benchmark_preset_comparison.png)

- **Compression**: lzma_mt matches xz binary speed (both use liblzma)
- **Decompression**: lzma_mt is ~20-25% faster than xz due to no subprocess overhead
- **Threading**: Significant speedups at larger data sizes (4-8x with auto threads)

```python
import lzma_mt
import time

data = b"x" * 100_000_000  # 100 MB

# Single-threaded
t0 = time.time()
lzma_mt.compress(data, threads=1)
print(f"1 thread: {time.time() - t0:.2f}s")

# Multi-threaded
t0 = time.time()
lzma_mt.compress(data, threads=0)
print(f"Auto threads: {time.time() - t0:.2f}s")
```

## API Reference

### Functions

- `compress(data, format=FORMAT_XZ, check=-1, preset=None, filters=None, *, threads=1)` - Compress data
- `decompress(data, format=FORMAT_AUTO, memlimit=None, filters=None, *, threads=1, strict=False)` - Decompress data
- `open(filename, mode="rb", *, format=None, check=-1, preset=None, filters=None, encoding=None, errors=None, newline=None, threads=1, strict=False)` - Open an LZMA file
- `is_check_supported(check)` - Check if integrity check type is supported
- `get_xz_version()` - Return xz-utils version string
- `is_mt_decoder_safe()` - Check whether the version or explicit backport override allows MT decoding

### Classes

- `LZMACompressor(format=FORMAT_XZ, check=-1, preset=None, filters=None, *, threads=1)` - Streaming compressor
- `LZMADecompressor(format=FORMAT_AUTO, memlimit=None, filters=None, *, threads=1)` - Streaming decompressor
- `LZMAFile(filename, mode="r", *, format=None, check=-1, preset=None, filters=None, threads=1, strict=False)` - File object for LZMA files
- `LZMAError` - Exception for LZMA errors

## License

The project uses the [MIT License](LICENSE). The stream helpers and tests
adapted from CPython are covered by the [Python license](LICENSE-PSF).

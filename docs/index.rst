lzma_mt
=======

Multi-threaded LZMA/XZ compression via Cython wrapper around liblzma.

A drop-in replacement for Python's :mod:`lzma` module with multi-threading support.

Features
--------

- An API based on Python's :mod:`lzma` module
- Multi-threaded compression and decompression
- Zero-copy buffer handling for performance
- GIL-free operation during compression/decompression
- Thread-safe streaming classes

Installation
------------

.. code-block:: bash

    pip install lzma_mt

Quick Start
-----------

One-shot compression/decompression
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

.. code-block:: python

    import lzma_mt

    # Compress with multiple threads
    data = b"Hello World!" * 1000
    compressed = lzma_mt.compress(data, threads=4)

    # Decompress
    decompressed = lzma_mt.decompress(compressed, threads=4)
    assert decompressed == data

Streaming compression
~~~~~~~~~~~~~~~~~~~~~

.. code-block:: python

    import lzma_mt

    # Streaming compression
    compressor = lzma_mt.LZMACompressor(threads=4)
    compressed = compressor.compress(b"Hello ")
    compressed += compressor.compress(b"World!")
    compressed += compressor.flush()

    # Streaming decompression
    decompressor = lzma_mt.LZMADecompressor(threads=4)
    result = decompressor.decompress(compressed)

File operations
~~~~~~~~~~~~~~~

.. code-block:: python

    import lzma_mt

    # Write compressed file
    with lzma_mt.open("data.xz", "wb", threads=4) as f:
        f.write(b"Hello World!")

    # Read compressed file
    with lzma_mt.open("data.xz", "rb", threads=4) as f:
        data = f.read()

Concatenated streams
--------------------

One-shot and file readers support XZ stream padding. They raise
``LZMAError`` for errors in a recognized later XZ member, including a
decoder memory limit failure. Pass ``strict=True`` to ``decompress()``,
``open()`` or ``LZMAFile`` to also reject unrecognized trailing data.
Read files through EOF to validate every member. The incremental
``LZMADecompressor`` always stops after one stream.

Security Note
-------------

For xz-utils 5.3.3alpha through 5.8.0, the module defaults to single-threaded
decoding because of CVE-2025-31115. If you have verified that the linked
liblzma includes a backported fix, set ``LZMA_MT_ASSUME_CVE_2025_31115_FIXED=1``
before constructing a decoder to allow multi-threaded decoding.
:func:`~lzma_mt.is_mt_decoder_safe` includes this override. The module cannot
verify a backport. Leave the variable unset if you are unsure.
The default ``threads=1`` always selects single-threaded decoding.

API Reference
-------------

See the full API documentation at :mod:`lzma_mt`.

.. toctree::
   :maxdepth: 3
   :caption: Contents
   :hidden:

* :ref:`genindex`

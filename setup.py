import os
import sys
from setuptools import setup, Extension
from Cython.Build import cythonize

# Platform-specific configuration for liblzma
include_dirs = []
library_dirs = []
extra_compile_args = []
extra_link_args = []
libraries = ["lzma"]
extra_objects = []
define_macros = []

static_prefix = os.environ.get("LZMA_MT_STATIC_PREFIX")
if static_prefix:
    # Wheel builds link the verified archive explicitly, even if the host
    # provides a different shared liblzma.
    include_dirs = [os.path.join(static_prefix, "include")]
    archive = "lzma.lib" if sys.platform == "win32" else "liblzma.a"
    extra_objects = [os.path.join(static_prefix, "lib", archive)]
    libraries = []
    define_macros = [("LZMA_API_STATIC", "1")]
elif sys.platform == "darwin":
    # Local macOS builds, including Homebrew on arm64.
    include_dirs = ["/usr/local/include", "/opt/homebrew/include"]
    library_dirs = ["/usr/local/lib", "/opt/homebrew/lib"]
    extra_compile_args = ["-Wno-unreachable-code"]
elif sys.platform == "win32":
    # Windows: vcpkg paths via environment variables; drop empty entries so
    # trailing semicolons don't turn into bare /LIBPATH: arguments
    include = os.environ.get("INCLUDE", "")
    lib = os.environ.get("LIB", "")
    include_dirs = [p for p in include.split(";") if p]
    library_dirs = [p for p in lib.split(";") if p]
else:
    # Local Linux builds.
    include_dirs = ["/usr/local/include"]
    library_dirs = ["/usr/local/lib"]

ext_modules = [
    Extension(
        "lzma_mt.lzma_mt",
        sources=["src/lzma_mt/lzma_mt.pyx"],
        libraries=libraries,
        extra_objects=extra_objects,
        define_macros=define_macros,
        include_dirs=include_dirs,
        library_dirs=library_dirs,
        extra_compile_args=extra_compile_args,
        extra_link_args=extra_link_args,
    ),
]

setup(ext_modules=cythonize(ext_modules))

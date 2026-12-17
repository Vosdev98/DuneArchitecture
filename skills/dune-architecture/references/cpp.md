# C++

Needs CMake 3.25, a C++20 compiler and Python 3.9 or newer, because the checker is a Python script.

1. Run the installer. Each feature is its own static library that can see only `core/include/`, so a private header does
   not compile from a feature.
2. CMake finds `features/*/entrypoint.cpp` and generates the registry. Re-run `cmake -B build` after adding a feature.

Public headers go in `core/include/core/`. Anything that touches the OS goes in `core/host/` behind a public header.

`.clang-tidy` is optional and adds ownership and global-variable checks: `clang-tidy -p build features/*/*.cpp`.

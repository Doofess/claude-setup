"""What the installer takes from a tool's vendor, where the system's package manager has none: the one release of it this
setup installs, by the processor it is for, as its address and the SHA-256 GitHub gives of that file. A newer one is
installed only once it is written here."""

RUFF = {  # 0.17.1, the version CI lints with (.github/workflows/ci.yml)
    "x86_64": ("https://github.com/astral-sh/ruff/releases/download/0.17.1/ruff-x86_64-unknown-linux-gnu.tar.gz",
               "a293ac937715ae6fb6b64da86761598379e6149f40fbc00fde9ba8a2a562ac65"),
    "aarch64": ("https://github.com/astral-sh/ruff/releases/download/0.17.1/ruff-aarch64-unknown-linux-gnu.tar.gz",
                "d3ead1f0ed779e777a034ccd9286be6bd9bd3cdaba732ff9797f8288a283e9e2"),
}

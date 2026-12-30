"""Allow python -m fusion_build to print package identity."""

from fusion_build import __version__

if __name__ == "__main__":
    print(f"fusion-build {__version__}")

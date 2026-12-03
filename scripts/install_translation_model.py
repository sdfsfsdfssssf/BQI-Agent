from __future__ import annotations

import sys


def main() -> int:
    try:
        import argostranslate.package as package
        import argostranslate.translate as translate
    except ImportError:
        print("Missing dependency. Install requirements-translation.txt first.", file=sys.stderr)
        return 2

    installed = translate.get_installed_languages()
    zh = next((lang for lang in installed if lang.code == "zh"), None)
    vi = next((lang for lang in installed if lang.code == "vi"), None)
    if zh and vi:
        try:
            if zh.get_translation(vi):
                print("Argos zh→vi model is already installed.")
                return 0
        except Exception:
            pass

    print("Updating the official Argos package index...")
    package.update_package_index()
    available = package.get_available_packages()
    match = next(
        (item for item in available if item.from_code == "zh" and item.to_code == "vi"),
        None,
    )
    if match is None:
        print("No direct Argos zh→vi package is currently listed; translation remains blocked.", file=sys.stderr)
        return 3
    print(f"Downloading Argos model: {match.from_code}→{match.to_code}")
    archive = package.download_package(match)
    package.install_from_path(archive)
    installed = translate.get_installed_languages()
    zh = next((lang for lang in installed if lang.code == "zh"), None)
    vi = next((lang for lang in installed if lang.code == "vi"), None)
    if not zh or not vi or not zh.get_translation(vi):
        print("Argos package installation finished but zh→vi translation is unavailable.", file=sys.stderr)
        return 4
    print("Argos zh→vi model installed and verified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

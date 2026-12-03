from __future__ import annotations

import sys


def main() -> int:
    try:
        import argostranslate.package as package
        import argostranslate.translate as translate
    except ImportError:
        print("Missing dependency. Install requirements-translation.txt first.", file=sys.stderr)
        return 2

    def route_exists(source: str, target: str) -> bool:
        # get_translation_from_codes understands Argos composite routes (e.g.
        # zh→en→vi). Checking Language.get_translation() only detects a direct
        # edge and incorrectly rejects a successfully installed pivot route.
        try:
            return translate.get_translation_from_codes(source, target) is not None
        except Exception:
            return False

    if route_exists("zh", "vi"):
        print("Argos zh→vi route (direct or composite) is already installed.")
        return 0

    print("Updating the official Argos package index...")
    package.update_package_index()
    available = package.get_available_packages()
    direct = any(item.from_code == "zh" and item.to_code == "vi" for item in available)
    required_routes = [("zh", "vi")] if direct else [("zh", "en"), ("en", "vi")]

    for source, target in required_routes:
        if route_exists(source, target):
            continue
        match = next(
            (item for item in available if item.from_code == source and item.to_code == target),
            None,
        )
        if match is None:
            print(
                f"Required Argos package {source}→{target} is not listed; "
                "Chinese-to-Vietnamese translation remains blocked.",
                file=sys.stderr,
            )
            return 3
        print(f"Downloading Argos model: {source}→{target}")
        package.install_from_path(match.download())

    if not route_exists("zh", "vi"):
        print(
            "Argos packages were installed but no zh→vi direct or composite route "
            "could be resolved. Check the installed model codes and package index.",
            file=sys.stderr,
        )
        return 4
    print("Argos zh→vi translation route installed and verified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

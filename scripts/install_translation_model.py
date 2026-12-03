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
        try:
            translate.get_installed_languages.cache_clear()
            source_language = translate.get_language_from_code(source)
            target_language = translate.get_language_from_code(target)
            return bool(source_language and target_language and source_language.get_translation(target_language))
        except Exception:
            return False

    def show_installed() -> None:
        try:
            translate.get_installed_languages.cache_clear()
            languages = translate.get_installed_languages()
            print("Installed Argos language codes:", ", ".join(sorted(lang.code for lang in languages)) or "(none)")
            packages = package.get_installed_packages()
            print("Installed Argos translation packages:", ", ".join(
                f"{pkg.from_code}→{pkg.to_code}" for pkg in packages if getattr(pkg, "type", "translate") == "translate"
            ) or "(none)")
        except Exception as exc:
            print(f"Could not inspect installed Argos models: {exc}", file=sys.stderr)

    if route_exists("zh", "vi"):
        print("Argos zh→vi route (direct or composite) is already installed.")
        return 0

    print("Updating the official Argos package index...")
    package.update_package_index()
    available = package.get_available_packages()
    direct = next((item for item in available if item.from_code == "zh" and item.to_code == "vi"), None)
    required_routes = [(direct.from_code, direct.to_code, direct)] if direct else []
    if not direct:
        for source, target in (("zh", "en"), ("en", "vi")):
            match = next((item for item in available if item.from_code == source and item.to_code == target), None)
            if match is None:
                print(f"Required Argos package {source}→{target} is not listed.", file=sys.stderr)
                show_installed()
                return 3
            required_routes.append((source, target, match))

    for source, target, model in required_routes:
        if route_exists(source, target):
            print(f"Argos model {source}→{target} already installed.")
            continue
        print(f"Downloading and installing Argos model: {source}→{target}")
        package.install_from_path(model.download())
        translate.get_installed_languages.cache_clear()

    show_installed()
    if route_exists("zh", "vi"):
        print("Argos zh→vi route installed and verified.")
        return 0

    # Build a composite route explicitly as a compatibility fallback.
    try:
        zh = translate.get_language_from_code("zh")
        en = translate.get_language_from_code("en")
        vi = translate.get_language_from_code("vi")
        first = zh.get_translation(en) if zh and en else None
        second = en.get_translation(vi) if en and vi else None
        if first is not None and second is not None:
            composite = translate.CompositeTranslation(first, second)
            zh.translations_from.append(composite)
            vi.translations_to.append(composite)
            if zh.get_translation(vi) is not None:
                print("Argos zh→vi composite route constructed and verified.")
                return 0
    except Exception as exc:
        print(f"Explicit composite route construction failed: {exc}", file=sys.stderr)

    print("Argos zh→vi route is unavailable after model installation; translation remains blocked.", file=sys.stderr)
    return 4


if __name__ == "__main__":
    raise SystemExit(main())

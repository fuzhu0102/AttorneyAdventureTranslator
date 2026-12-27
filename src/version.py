"""Single version number used by the window and Windows release metadata."""

APP_VERSION = "0.1.9"
APP_BASENAME = f"AttorneyAdventureTranslator-v{APP_VERSION}"


if __name__ == "__main__":
    import sys
    print(APP_BASENAME if sys.argv[1:] == ["--basename"] else APP_VERSION)

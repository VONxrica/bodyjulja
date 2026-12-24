"""One place for the version of the skill. SKILL.md and CHANGELOG.md have to agree with it; a test checks that."""

VERSION = "0.4.0"


def flag(parser):
    """Give a script its --version."""
    parser.add_argument("--version", action="version", version=f"Bodyjulja {VERSION}")

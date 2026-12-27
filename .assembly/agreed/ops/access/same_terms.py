"""Data that must be shared under the same terms stands in files of its own (ACCESS-009)."""


class MixedTerms(ValueError):
    """The text is "refused: ODbL needs a file of its own" with both terms named after it."""


def file_terms(keys: list[str], calculated: bool = False) -> str:
    """The key of terms for a file with values under these keys of terms.

    calculated: every value of the file was calculated from all of them, so the stricter terms hold for the file."""

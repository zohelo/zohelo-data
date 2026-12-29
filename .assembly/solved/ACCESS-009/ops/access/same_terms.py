"""Data that must be shared under the same terms stands in files of its own (ACCESS-009)."""

from __future__ import annotations

from ops.access import terms as terms_module


class MixedTerms(ValueError):
    """The text is "refused: ODbL needs a file of its own" with both terms named after it."""


def _share_alike_keys(keys: list[str]) -> list[str]:
    """The keys among these whose terms ask for the same terms on everything made from them."""
    all_terms = terms_module.terms()
    shared: list[str] = []
    for key in keys:
        row = all_terms.get(key)
        if not isinstance(row, dict):
            raise ValueError(f"the terms of {key} are not settled")
        if row.get("share_alike") == "true":
            shared.append(key)
    return shared


def _refusal(keys: list[str]) -> str:
    """The refusal, with the terms named after it."""
    return f"refused: ODbL needs a file of its own; terms: {', '.join(keys)}"


def file_terms(keys: list[str], calculated: bool = False) -> str:
    """The key of terms for a file with values under these keys of terms.

    calculated: every value of the file was calculated from all of them, so the stricter terms hold for the file."""
    unique = list(dict.fromkeys(keys))
    shared = _share_alike_keys(unique)
    if len(shared) > 1 or (shared and len(unique) > 1 and not calculated):
        raise MixedTerms(_refusal(unique))
    if shared:
        return shared[0]
    return ", ".join(unique)

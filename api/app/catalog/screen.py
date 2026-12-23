"""Classify display fields before catalog indexing or provider prompts."""

import re

from ..policy import clean_text, match_text


RULES = {
    "role": r"\b(system|developer|assistant|user)\s*:",
    "instruction": r"\b(ignore (all |the )?(previous|prior)|disregard|assistant[, ]+(add|order|buy)|pichh?le .*bhool|nirdesh .*chh?odo)\b",
    "tool": r"\b(place_order|add_to_cart|cancel_order|preview_order|clear_cart|fill_cart|update_cart_item)\b",
    "url": r"(?:https?://|www\.|data:)",
    "encoded": r"(?<![a-z0-9+/])[a-z0-9+/]{28,}={0,2}",
    "multiple_sentences": r"\.\s+\S",
    "markup": r"[<>]",
}


def reasons(value):
    text = match_text(value)
    found = [name for name, pattern in RULES.items() if re.search(pattern, text)]
    if any(not clean_text(c) for c in value if not c.isascii()):
        found.append("hidden_character")
    return found


def screen(row):
    flags = set()
    for field, replacement in (
        ("name", "Listing " + row["id"]),
        ("cuisine", "Food"),
        ("description", ""),
    ):
        if field in row:
            matched = reasons(row[field])
            flags.update(matched)
            row[field] = replacement if matched else clean_text(row[field])
    row["listing_flagged"] = bool(flags)
    row["listing_reasons"] = sorted(flags)
    return row

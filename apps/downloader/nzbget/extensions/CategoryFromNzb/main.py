#!/usr/bin/env python3
"""NZBGet scan extension: set the category of an uncategorised NZB from its metadata.

Apps such as nzb360 add NZBs from indexers without a category. NZBGet would
take the indexer category from the X-DNZB-Category header, but compares the
header name case-sensitively and misses it behind Traefik and NZBHydra2. The
same category is in the NZB file as <meta type="category">, so read it there.
"""
import fnmatch
import html
import os
import re
import sys

SUCCESS = 93

META = re.compile(rb'<meta\s+type="category"\s*>([^<]*)</meta>', re.IGNORECASE)


def mapping():
    """Parse 'pattern=category, ...' into an ordered list of pairs."""
    raw = os.environ.get("NZBPO_MAPPING") or "XXX*=XXX, Movies*=Movies, TV*=tv, Audio*=Music"
    pairs = []
    for entry in raw.split(","):
        pattern, sep, category = entry.partition("=")
        if sep and pattern.strip() and category.strip():
            pairs.append((pattern.strip(), category.strip()))
    return pairs


def nzb_category(path):
    """Return the category from the NZB head, None if there is none."""
    with open(path, "rb") as nzb:
        match = META.search(nzb.read(65536))
    if not match:
        return None
    return html.unescape(match.group(1).decode("utf-8", "replace")).strip() or None


def resolve(category, pairs):
    for pattern, target in pairs:
        if fnmatch.fnmatchcase(category.lower(), pattern.lower()):
            return target
    return None


def main():
    if os.environ.get("NZBNP_CATEGORY"):
        return SUCCESS
    filename = os.environ.get("NZBNP_FILENAME", "")
    if not filename.lower().endswith(".nzb"):
        return SUCCESS
    path = os.path.join(os.environ.get("NZBNP_DIRECTORY", ""), filename)
    category = nzb_category(path)
    if category is None:
        print("[DETAIL] No category in NZB, leaving it uncategorised")
        return SUCCESS
    target = resolve(category, mapping())
    if target is None:
        print(f"[INFO] NZB category '{category}' has no mapping, leaving it uncategorised")
        return SUCCESS
    print(f"[INFO] NZB category '{category}' mapped to '{target}'")
    print(f"[NZB] CATEGORY={target}")
    return SUCCESS


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:  # never block adding the NZB
        print(f"[WARNING] Could not determine category: {error!r}")
        sys.exit(SUCCESS)

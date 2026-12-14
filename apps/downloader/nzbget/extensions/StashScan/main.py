#!/usr/bin/env python3
"""NZBGet post-processing extension: scan and identify a finished download in Stash."""
import json
import os
import posixpath
import sys
import urllib.request

SUCCESS, ERROR, NONE = 93, 94, 95

SCAN = "mutation($i: ScanMetadataInput!) { metadataScan(input: $i) }"
IDENTIFY = "mutation($i: IdentifyMetadataInput!) { metadataIdentify(input: $i) }"
STASH_BOXES = "{ configuration { general { stashBoxes { endpoint } } } }"


def option(name, default):
    return os.environ.get(f"NZBPO_{name.upper()}") or default


def query(text, variables=None):
    request = urllib.request.Request(
        option("Url", "http://stash.stash.svc.cluster.local").rstrip("/") + "/graphql",
        json.dumps({"query": text, "variables": variables or {}}).encode(),
        {"Content-Type": "application/json", "ApiKey": os.environ["STASH_API_KEY"]},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        result = json.load(response)
    if result.get("errors"):
        raise RuntimeError(result["errors"][0].get("message"))
    return result["data"]


def stash_path(directory):
    """Translate an NZBGet path to the Stash path, None if it is outside the library."""
    source = option("PathFrom", "/vol_raidz1/video/DefinitelyOk").rstrip("/")
    directory = posixpath.normpath(directory)
    if not directory.startswith(source + "/"):
        return None
    return option("PathTo", "/data").rstrip("/") + directory[len(source):]


def main():
    if not os.environ.get("NZBPP_TOTALSTATUS", "").startswith("SUCCESS"):
        print("[INFO] Download was not successful, nothing to scan")
        return NONE
    path = stash_path(os.environ.get("NZBPP_FINALDIR") or os.environ["NZBPP_DIRECTORY"])
    if path is None:
        print("[INFO] Download is outside the Stash library, nothing to scan")
        return NONE

    # Stash queues both jobs and runs them one after the other.
    query(SCAN, {"i": {
        "paths": [path],
        "scanGenerateCovers": True,
        "scanGeneratePreviews": True,
        "scanGenerateSprites": True,
        "scanGeneratePhashes": True,
    }})
    print(f"[INFO] Stash scan queued for {path}")

    if option("Identify", "yes").lower() == "yes":
        boxes = query(STASH_BOXES)["configuration"]["general"]["stashBoxes"]
        if boxes:
            query(IDENTIFY, {"i": {
                "paths": [path],
                "sources": [{"source": {"stash_box_endpoint": b["endpoint"]}} for b in boxes],
                "options": {
                    "setCoverImage": True,
                    "setOrganized": False,
                    "includeMalePerformers": True,
                    "skipMultipleMatches": True,
                    "fieldOptions": [
                        {"field": f, "strategy": "MERGE", "createMissing": True}
                        for f in ("studio", "performers", "tags")
                    ],
                },
            }})
            print("[INFO] Stash identify queued")
    return SUCCESS


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:  # the download itself is fine, only report it
        print(f"[ERROR] Stash request failed: {error!r}")
        sys.exit(ERROR)

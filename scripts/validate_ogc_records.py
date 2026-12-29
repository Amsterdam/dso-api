import operator
import os
import subprocess
import sys
import traceback

import requests

BASE_URL = os.getenv(
    "OGC_BASE_URL",
    "http://localhost:8000/v1/ogc/records",
).rstrip("/")

API_URL = f"{BASE_URL}/api"
TIMEOUT = 15

session = requests.Session()
session.headers["Accept"] = (
    "application/geo+json, application/ogc-catalog+json, application/json, */*;q=0.1"
)


def get_json(url, media_type=None):
    """Fetch and return a JSON response."""
    response = session.get(url, timeout=TIMEOUT)
    response.raise_for_status()

    response_type = response.headers.get("Content-Type", "").split(";")[0].strip().lower()
    if media_type and response_type != media_type:
        raise ValueError(f"Expected {media_type}, got {response_type}")
    return response.json()


def get_paths(document: dict, comparison, rel="self") -> str:
    """Return self paths"""
    document_links = document.get("links", [])
    self_path = ""

    if not isinstance(document_links, list):
        return self_path

    return next(
        (
            link.get("href")
            for link in document_links
            if isinstance(link, dict)
            and isinstance(link.get("href"), str)
            and comparison(link.get("rel"), rel)
        ),
        None,
    )


def get_version_links(document: dict):
    """Return dataset version links"""

    features = document.get("features", [])
    version_links = []

    if not isinstance(features, list):
        return version_links

    for feature in features:
        if not isinstance(feature, dict):
            continue

        properties = feature.get("properties", {})
        links = properties.get("links", [])

        if not isinstance(links, list):
            continue

        for link in links:
            if (
                isinstance(link, dict)
                and link.get("rel") not in ("self", "collection")
                and isinstance(link.get("href"), str)
            ):
                version_links.append(link["href"])

    return version_links


def discover_collections():
    """Discover all collection endpoints."""
    print("\nDiscovering collections...")

    print(f"\nTry BASE_URL: {BASE_URL}")
    response = session.get(BASE_URL, timeout=TIMEOUT)
    response.raise_for_status()

    document = get_json(f"{BASE_URL}/collections")
    collections = document.get("collections")

    if not isinstance(collections, list):
        raise ValueError("Invalid collections response.")

    collection_paths = []

    for collection in collections:
        if not isinstance(collection, dict):
            continue

        # Try to use paths to self
        self_path = get_paths(collection, operator.eq)

        if self_path:
            collection_paths.append(self_path)

    if not collection_paths:
        raise ValueError("No collections discovered.")

    print(f"Discovered {len(collection_paths)} collections.")

    return collection_paths


def discover_records(collection_path):
    """Discover individual record endpoints."""
    collection = get_json(collection_path)
    record_paths = []

    if not isinstance(collection, dict):
        raise ValueError("Invalid records response.")

    items_path = get_paths(collection, operator.ne)
    items = get_json(items_path)

    version_paths = get_version_links(items)
    if version_paths:
        for version in version_paths:
            record_paths.append(version)

    if not record_paths:
        raise ValueError(f"No record paths found for {collection_path}")

    return record_paths


def validate_endpoint(url, endpoint_type):
    """Run the OGC checker against an endpoint."""
    print(f"\n[CHECK] {endpoint_type}: {url}")

    result = subprocess.run(  # noqa: S603
        [
            "npx",
            "--yes",
            "@geonovum/ogc-checker@1.4.1",
            "validate",
            "--standard",
            "ogc-api-records",
            "--input",
            url,
        ],
        text=True,
        shell=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )

    if result.stdout:
        print(result.stdout)

    if result.returncode != 0:
        print(f"[FAIL] {endpoint_type}: {url}")
        return False

    print(f"[PASS] {endpoint_type}: {url}")
    return True


def main():
    print("=" * 60)
    print("OGC API RECORDS VALIDATION")
    print("=" * 60)
    print(f"API URL: {BASE_URL}")

    # Validate OGC API definition
    api_passed = validate_endpoint(API_URL, "API definition")

    results = {
        "API definition": {
            "passed": int(api_passed),
            "failed": int(not api_passed),
        },
        "collections": {"passed": 0, "failed": 0},
        "records": {"passed": 0, "failed": 0},
    }

    try:
        collections = discover_collections()
    except (requests.RequestException, ValueError) as exc:
        print(f"\n[FATAL] Could not discover collections: {exc}")
        return 1

    for collection_url in collections:
        # Validate the collection itself.
        passed = validate_endpoint(collection_url, "Collection")
        results["collections"]["passed" if passed else "failed"] += 1

        # Discover records belonging to this collection.
        try:
            records = discover_records(collection_url)
            print(f"Discovered {len(records)} records in {collection_url}")
        except (requests.RequestException, ValueError) as exc:
            traceback.print_exc()
            print(f"[FAIL] Could not discover records: {exc}")
            results["records"]["failed"] += 1
            continue

        for record_url in records:
            passed = validate_endpoint(record_url, "Record")
            results["records"]["passed" if passed else "failed"] += 1

    total_passed = sum(item["passed"] for item in results.values())
    total_failed = sum(item["failed"] for item in results.values())

    print("\n" + "=" * 60)
    print("VALIDATION SUMMARY")
    print("=" * 60)

    for name, counts in results.items():
        print(f"{name.capitalize()}: {counts['passed']} passed, {counts['failed']} failed")

    print(f"\nTotal passed: {total_passed}")
    print(f"Total failed: {total_failed}")

    if total_failed:
        print("\nOGC VALIDATION FAILED.")
        return 1

    print("\nOGC VALIDATION PASSED.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

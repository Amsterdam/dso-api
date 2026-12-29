import json
from subprocess import CompletedProcess
from unittest.mock import Mock

import pytest
import requests

from dso_api.dynamic_api.views.ogc import CATALOG, RECORD, RECORDS
from scripts import validate_ogc_records as validation


@pytest.fixture
def validation_responses(monkeypatch):
    collection_url = f"{validation.BASE_URL}/collections/example"
    items_url = f"{collection_url}/items"
    record_url = f"{items_url}/example_v1"
    record = {
        "id": "example_v1",
        "type": "Feature",
        "geometry": None,
        "properties": {"type": "dataset", "title": "Example"},
        "links": [{"rel": "v1", "href": record_url}],
    }
    documents = {
        validation.BASE_URL: ({}, "application/json"),
        validation.API_URL: (
            {
                "components": {
                    "schemas": {"catalog": CATALOG, "record": RECORD, "records": RECORDS}
                }
            },
            "application/vnd.oai.openapi+json",
        ),
        f"{validation.BASE_URL}/collections": (
            {"collections": [{"links": [{"rel": "self", "href": collection_url}]}]},
            "application/json",
        ),
        collection_url: (
            {
                "id": "example",
                "type": "Collection",
                "links": [
                    {"rel": "self", "href": collection_url},
                    {"rel": "alternate", "href": f"{collection_url}.html"},
                    {"rel": "items", "href": items_url},
                ],
            },
            "application/ogc-catalog+json",
        ),
        items_url: ({"type": "FeatureCollection", "features": [record]}, "application/geo+json"),
        record_url: (record, "application/geo+json"),
    }
    expected_media_types = {url: media_type for url, (_, media_type) in documents.items()}

    def get(url, timeout, headers=None):
        document, media_type = documents[url]
        if headers:
            assert headers == {"Accept": expected_media_types[url]}
        response = requests.Response()
        response.status_code = 200
        response.headers["Content-Type"] = media_type
        response._content = json.dumps(document).encode()
        return response

    monkeypatch.setattr(validation.session, "get", get)
    checker = Mock(return_value=CompletedProcess([], 0, stdout="Diagnostics: 0"))
    monkeypatch.setattr(validation.subprocess, "run", checker)
    return documents, checker, collection_url, items_url, record_url


def test_validates_api_and_live_responses(validation_responses, capsys):
    _, checker, _, _, _ = validation_responses

    assert validation.main() == 0
    checker.assert_called_once()
    command = checker.call_args.args[0]
    assert command[command.index("--input") + 1] == validation.API_URL
    assert command[command.index("--fail-on") + 1] == "warn"
    assert "Total passed: 3" in capsys.readouterr().out


def test_checker_warning_fails_before_response_validation(validation_responses, capsys):
    _, checker, _, _, _ = validation_responses
    checker.return_value = CompletedProcess([], 1, stdout="unrecognized-format")

    assert validation.main() == 1
    output = capsys.readouterr().out
    assert "unrecognized-format" in output
    assert "[PASS]" not in output


@pytest.mark.parametrize("invalid_output", ["empty-geometry", "nested-record", "invalid-items"])
def test_invalid_response_fails(validation_responses, invalid_output, capsys):
    documents, _, _, items_url, record_url = validation_responses
    if invalid_output == "empty-geometry":
        documents[record_url][0]["geometry"] = ""
    elif invalid_output == "nested-record":
        documents[record_url] = (
            {"type": "FeatureCollection", "features": [[documents[record_url][0]]]},
            "application/geo+json",
        )
    else:
        documents[items_url][0]["features"] = ["not a record"]

    assert validation.main() == 1
    assert "OGC VALIDATION FAILED." in capsys.readouterr().out


def test_wrong_content_type_fails(validation_responses, capsys):
    documents, _, _, _, record_url = validation_responses
    documents[record_url] = (documents[record_url][0], "application/json")

    assert validation.main() == 1
    assert "Expected application/geo+json, got application/json" in capsys.readouterr().out


def test_missing_items_link_fails(validation_responses, capsys):
    documents, _, collection_url, _, _ = validation_responses
    documents[collection_url][0]["links"].pop()

    assert validation.main() == 1
    assert "No items link found" in capsys.readouterr().out

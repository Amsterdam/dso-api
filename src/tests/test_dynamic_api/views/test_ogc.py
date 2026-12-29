import pytest
from openapi_schema_validator import OAS30Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT4


def validate_ogc_response(api_client, response, schema_name):
    definition = api_client.get("/v1/ogc/records/api").json()
    registry = Registry().with_resource(
        "urn:ogc:api", Resource.from_contents(definition, default_specification=DRAFT4)
    )
    OAS30Validator(
        {"$ref": f"urn:ogc:api#/components/schemas/{schema_name}"}, registry=registry
    ).validate(response.json())


@pytest.mark.django_db
@pytest.mark.parametrize(
    "ogc_url",
    [
        "/v1/ogc",
        "/v1/ogc/",
        "/v1/ogc/records",
        "/v1/ogc/records/",
        "/v1/ogc/records/conformance",
        "/v1/ogc/records/conformance/",
        "/v1/ogc/records/collections",
        "/v1/ogc/records/collections/",
        "/v1/ogc/records/collections/afvalwegingen",
        "/v1/ogc/records/collections/afvalwegingen/",
        "/v1/ogc/records/collections/afvalwegingen/items",
        "/v1/ogc/records/collections/afvalwegingen/items/afvalwegingen_v1",
    ],
)
def test_ogc_routes_accept_optional_trailing_slash(api_client, afval_container, ogc_url):
    response = api_client.get(ogc_url)

    assert response.status_code == 200, response.content


@pytest.mark.django_db
class TestOGCIndexView:
    def test_ogc_index_view(self, api_client):
        ogc_url = "/v1/ogc"
        response = api_client.get(ogc_url)
        assert response.status_code == 200, response.content
        assert b"/v1/ogc/records" in response.content


@pytest.mark.django_db
class TestOGCRecordsIndexView:
    def test_ogc_records_view(self, api_client, afval_container):
        ogc_url = "/v1/ogc/records"
        response = api_client.get(ogc_url)
        assert response.status_code == 200, response.content
        assert b"/v1/ogc/records/collections" in response.content


@pytest.mark.django_db
class TestOGCRecordsCollectionView:
    def test_ogc_collection_view(self, api_client, afval_container):
        ogc_url = "/v1/ogc/records/collections"
        response = api_client.get(ogc_url)
        json = response.json()
        assert response.status_code == 200, response.content
        assert len(json["collections"]) == 1
        assert json["collections"][0]["id"] == "afvalwegingen"


@pytest.mark.django_db
class TestOGCRecordsCollectionDetailView:
    """Prove that the OGC server logic is properly integrated in the dynamic models."""

    def test_ogc_view(self, api_client, afval_container):
        ogc_url = "/v1/ogc/records/collections/afvalwegingen"
        response = api_client.get(ogc_url)
        assert response.status_code == 200, response.content
        assert response.data == {
            "id": "afvalwegingen",
            "conformsTo": ["http://www.opengis.net/spec/ogcapi-records-1/1.0/conf/json"],
            "type": "Collection",
            "itemType": "record",
            "title": "Afvalwegingen",
            "description": "unit testing version of afvalwegingen",
            "language": {
                "code": "nl",
                "name": "Dutch (Netherlands)",
            },
            "rights": "OPENBAAR",
            "links": [
                {
                    "rel": "self",
                    "type": "application/ogc-catalog+json",
                    "href": "http://testserver/v1/ogc/records/collections/afvalwegingen",
                },
                {
                    "rel": "items",
                    "type": "application/geo+json",
                    "href": "http://testserver/v1/ogc/records/collections/afvalwegingen/items",
                },
            ],
            "contacts": [{"name": "Datapunt", "emails": [{"value": "datapunt@amsterdam.nl"}]}],
            "crs": [
                "EPSG:28992",
            ],
            "license": "CC0 1.0",
        }
        assert response["Content-Type"] == "application/ogc-catalog+json"
        validate_ogc_response(api_client, response, "catalog")


@pytest.mark.django_db
class TestOGCRecordsCollectionItemsView:
    def test_ogc_items_view(self, api_client, afval_container):
        ogc_url = "/v1/ogc/records/collections/afvalwegingen/items"
        response = api_client.get(ogc_url)
        json = response.json()
        assert response.status_code == 200, response.content
        assert json["features"][0]["id"] == "afvalwegingen_v1"
        assert json["features"][0]["geometry"] is None
        assert json["features"][0]["links"][2]["rel"] == "v1"
        assert response["Content-Type"] == "application/geo+json"
        validate_ogc_response(api_client, response, "records")


@pytest.mark.django_db
class TestOGCRecordDetailView:
    def test_ogc_record_view(self, api_client, afval_container):
        ogc_url = "/v1/ogc/records/collections/afvalwegingen/items/afvalwegingen_v1"
        response = api_client.get(ogc_url)
        assert response.status_code == 200, response.content
        assert response.json() == {
            "id": "afvalwegingen_v1",
            "type": "Feature",
            "conformsTo": ["http://www.opengis.net/spec/ogcapi-records-1/1.0/conf/record-core"],
            "geometry": None,
            "properties": {
                "type": "dataset",
                "title": "afvalwegingen",
                "language": {"code": "nl", "name": "Dutch (Netherlands)"},
            },
            "links": [
                {
                    "rel": "self",
                    "type": "application/geo+json",
                    "href": "http://testserver/v1/ogc/records/collections/afvalwegingen/items/afvalwegingen_v1",
                },
                {
                    "rel": "collection",
                    "type": "application/ogc-catalog+json",
                    "href": "http://testserver/v1/ogc/records/collections/afvalwegingen",
                },
                {
                    "rel": "WFS",
                    "type": "application/xml",
                    "href": "http://testserver/v1/wfs/afvalwegingen/v1?service=WFS&request=GetCapabilities",
                },
            ],
        }
        assert response["Content-Type"] == "application/geo+json"
        validate_ogc_response(api_client, response, "record")

import logging

from django.utils.functional import cached_property
from django.views.generic import TemplateView
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from rest_framework.views import APIView

from dso_api.dynamic_api.datasets import get_active_datasets
from rest_framework_dso.renderers import (
    GeoJSONRenderer,
    OGCCatalogRenderer,
    OGCRecordsHTMLRenderer,
    OpenAPIRenderer,
)

logger = logging.getLogger(__name__)

STRING = {"type": "string"}
LINKS = {
    "type": "array",
    "items": {
        "type": "object",
        "required": ["href", "rel"],
        "properties": {
            "href": {"type": "string", "format": "uri-reference"},
            "rel": STRING,
            "type": STRING,
            "title": STRING,
        },
    },
}
RECORD = {
    "type": "object",
    "required": ["id", "type", "geometry", "properties"],
    "properties": {
        "id": STRING,
        "type": {"type": "string", "enum": ["Feature"]},
        "geometry": {"type": "object", "nullable": True},
        "properties": {
            "type": "object",
            "nullable": True,
            "properties": {"type": STRING, "title": STRING},
        },
        "links": LINKS,
    },
}
RECORDS = {
    "type": "object",
    "required": ["type", "features"],
    "properties": {
        "type": {"type": "string", "enum": ["FeatureCollection"]},
        "features": {"type": "array", "items": {"$ref": "#/components/schemas/record"}},
        "links": LINKS,
    },
}
CATALOG = {
    "type": "object",
    "required": ["id", "type", "links"],
    "properties": {
        "id": STRING,
        "type": {"type": "string", "enum": ["Collection"]},
        "itemType": {"type": "string", "enum": ["record"]},
        "title": STRING,
        "description": STRING,
        "links": LINKS,
    },
}


def path_param(name, values=None):
    schema = {"type": "string"}
    if values:
        schema["enum"] = values
    return {"name": name, "in": "path", "required": True, "schema": schema}


def get_operation(media_type, schema_name, parameters):
    schema = {"$ref": f"#/components/schemas/{schema_name}"}
    return {
        "get": {
            "parameters": parameters,
            "responses": {
                "200": {"description": "OK", "content": {media_type: {"schema": schema}}}
            },
        }
    }


class OGCIndexView(TemplateView):
    """Overview of available OGC endpoints."""

    template_name = "dso_api/dynamic_api/ogc_index.html"
    name = "OGC endpoints"
    api_type = "OGC"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        base = self.request.build_absolute_uri("/").rstrip("/")
        context["records_url"] = f"{base}/v1/ogc/records"
        context["conformance_url"] = f"{base}/v1/ogc/records/conformance"

        return context


class OGCRecordsAPIView(APIView):
    """API Definition for the landing page"""

    # Content-Type: application/vnd.oai.openapi+json;version=3.0
    renderer_classes = [OpenAPIRenderer, JSONRenderer]

    @cached_property
    def get_datasets(self):
        return [
            ds
            for ds in get_active_datasets().db_enabled().order_by("name")
            if ds.has_geometry_fields
        ]

    def get(self, request, *args, **kwargs):
        base = self.request.build_absolute_uri("/").rstrip("/")
        ids = sorted({dataset.path for dataset in self.get_datasets})
        collection_id = path_param("collectionId", ids)
        return Response(
            {
                "openapi": "3.0.3",
                "info": {"title": "Records API", "version": "1.0.0"},
                "servers": [{"url": f"{base}/v1/ogc/records"}],
                "paths": {
                    "/collections/{collectionId}": get_operation(
                        "application/ogc-catalog+json", "catalog", [collection_id]
                    ),
                    "/collections/{collectionId}/items": get_operation(
                        "application/geo+json", "records", [collection_id]
                    ),
                    "/collections/{collectionId}/items/{recordId}": get_operation(
                        "application/geo+json", "record", [collection_id, path_param("recordId")]
                    ),
                },
                "components": {
                    "schemas": {"catalog": CATALOG, "records": RECORDS, "record": RECORD}
                },
            }
        )


class OGCConformanceView(APIView):
    """Overview of conformance of the OGC endpoint."""

    renderer_classes = [JSONRenderer]

    def get(self, request, *args, **kwargs):

        conformance_list = [
            "http://www.opengis.net/spec/ogcapi-records-1/1.0/conf/json",
        ]

        return Response({"conformsTo": conformance_list})


class OGCRecordsIndexView(APIView):
    """Overview of OGC Records endpoints."""

    renderer_classes = [JSONRenderer, OGCRecordsHTMLRenderer]

    template_name = "dso_api/dynamic_api/ogc_records.html"
    name = "OGC records"
    api_type = "OGC"

    def get(self, request, *args, **kwargs):
        base = self.request.build_absolute_uri("/").rstrip("/")

        context = {
            "title": "Landing page OGC Records API",
            "links": [
                {
                    "rel": "service-desc",
                    "href": f"{base}/v1/ogc/records/api",
                    "type": "application/vnd.oai.openapi+json;version=3.0",
                },
                {
                    "rel": "conformance",
                    "href": f"{base}/v1/ogc/records/conformance",
                    "type": "application/json",
                },
                {
                    "rel": "data",
                    "href": f"{base}/v1/ogc/records/collections",
                    "type": "application/json",
                },
            ],
        }

        return Response(
            context,
            template_name=self.template_name,
        )


class OGCRecordsCollectionView(APIView):
    """Shows a JSON page with an overview of record collections."""

    renderer_classes = [JSONRenderer]
    name = "Record Collections"

    @cached_property
    def get_datasets(self):
        return [
            ds
            for ds in get_active_datasets().db_enabled().order_by("name")
            if ds.has_geometry_fields
        ]

    def get(self, request, *args, **kwargs):
        base = request.build_absolute_uri("/").rstrip("/")
        datasets = self.get_datasets

        collections = []

        for dataset in datasets:
            collections.append(
                {
                    "id": str(dataset.schema.id),
                    "title": dataset.schema.title or dataset.name,
                    "description": dataset.schema.description or "",
                    "itemType": "record",
                    "links": [
                        {
                            "rel": "self",
                            "type": "application/json",
                            "href": (f"{base}/v1/ogc/records/collections/{dataset.path}"),
                        }
                    ],
                }
            )

        return Response(
            {
                "collections": collections,
                "links": [
                    {
                        "rel": "self",
                        "type": "application/json",
                        "href": "http://localhost:8050/v1/ogc/records/collections",
                    }
                ],
            }
        )


class OGCRecordsCollectionDetailView(APIView):
    """A JSON page for a single OGC record collection (dataset)."""

    renderer_classes = [OGCCatalogRenderer, JSONRenderer]
    name = "Records"

    @cached_property
    def get_datasets(self):
        return [
            ds
            for ds in get_active_datasets().db_enabled().order_by("name")
            if ds.has_geometry_fields
        ]

    def get(self, request, *args, **kwargs):
        base = request.build_absolute_uri("/").rstrip("/")
        datasets = self.get_datasets
        dataset_path = self.kwargs.get("dataset_path")
        dataset_name = self.kwargs.get("dataset_name")
        collection_url = f"{base}/v1/ogc/records/collections/{dataset_path}"

        ds = next(
            (dataset for dataset in datasets if str(dataset.schema.id) == str(dataset_name)),
            None,
        )

        metadata = self.build_record_collection(
            ds=ds,
            base=base,
            collection_url=collection_url,
        )

        return Response(metadata)

    def build_record_collection(self, ds, base, collection_url):
        """Handle missing attributes and ensure each OGC field has the expected datatype."""
        metadata = {
            "id": f"{ds.schema.id}",
            "conformsTo": ["http://www.opengis.net/spec/ogcapi-records-1/1.0/conf/json"],
            "type": "Collection",
            "itemType": "record",
            "title": ds.schema.title or getattr(ds.schema, "name", None),
            "description": ds.schema.description or "",
            "language": {"code": "nl", "name": "Dutch (Netherlands)"},
            "rights": ", ".join(ds.schema.auth),
            "links": [
                {
                    "rel": "self",
                    "type": "application/ogc-catalog+json",
                    "href": collection_url,
                },
                {
                    "rel": "items",
                    "type": "application/geo+json",
                    "href": f"{collection_url}/items",
                },
            ],
        }

        # for version, _ in ds.schema.versions.items():
        #     metadata["links"].append(
        #         {
        #             "rel": f"{version}",
        #             "type": "application/json",
        #             "href": f"{base}/v1/ogc/records/collections/{ds.path}/items"
        #         }
        #     )

        if ds.schema.get("dateCreated"):
            metadata["created"] = ds.schema.get("dateCreated")

        contacts = getattr(ds.schema, "contactPoint", None) or [
            {"name": "Datapunt", "email": "datapunt@amsterdam.nl"}
        ]

        metadata["contacts"] = [
            {
                "name": c.get("name", "Datapunt"),
                "emails": [{"value": c["email"]}] if c.get("email") else [],
            }
            for c in contacts
        ]

        if ds.schema.get("crs"):
            metadata["crs"] = [ds.schema.get("crs")]

        if ds.schema.get("theme"):
            metadata["themes"] = [{"concepts": ds.schema.get("theme")}]

        if ds.schema.get("keywords"):
            metadata["keywords"] = list(ds.schema.get("keywords"))

        if ds.schema.get("license"):
            metadata["license"] = ds.schema.license

        return metadata


class OGCRecordsCollectionItemsView(APIView):
    """Shows a JSON page with an overview of record collection items."""

    renderer_classes = [GeoJSONRenderer, JSONRenderer]
    name = "Collection Items"

    @cached_property
    def get_datasets(self):
        return [
            ds
            for ds in get_active_datasets().db_enabled().order_by("name")
            if ds.has_geometry_fields
        ]

    def get(self, request, *args, **kwargs):
        base = request.build_absolute_uri("/").rstrip("/")
        datasets = self.get_datasets
        dataset_name = self.kwargs.get("dataset_name")

        ds = next(
            (dataset for dataset in datasets if str(dataset.schema.id) == str(dataset_name)),
            None,
        )

        items = []

        for version, _ in ds.schema.versions.items():
            items.append(
                {
                    "id": f"{ds.schema.id}_{version}",
                    "type": "Feature",
                    "geometry": "",
                    "properties": {
                        "type": "dataset",
                        "title": ds.schema.title or ds.name,
                        "description": ds.schema.description or "",
                    },
                    "links": [
                        {
                            "rel": "self",
                            "type": "application/geo+json",
                            "href": (f"{base}/v1/ogc/records/collections/{ds.path}/items"),
                        },
                        {
                            "rel": "collection",
                            "type": "application/ogc-catalog+json",
                            "href": (f"{base}/v1/ogc/records/collections/{ds.path}"),
                        },
                        {
                            "rel": f"{version}",
                            "type": "application/json",
                            "href": f"{base}/v1/ogc/records/collections/{ds.path}/items"
                            f"/{ds.schema.id}_{version}",
                        },
                    ],
                }
            )

        return Response(items)


class OGCRecordDetailView(APIView):
    """A JSON page for a single OGC record (datasetversion)."""

    renderer_classes = [JSONRenderer]
    name = "Record"

    @cached_property
    def get_datasets(self):
        return [
            ds
            for ds in get_active_datasets().db_enabled().order_by("name")
            if ds.has_geometry_fields
        ]

    def get(self, request, *args, **kwargs):
        base = request.build_absolute_uri("/").rstrip("/")
        datasets = self.get_datasets
        dataset_name = self.kwargs.get("dataset_name")
        dataset_path = self.kwargs.get("dataset_path")
        dataset_version = self.kwargs.get("dataset_version")
        record_url = (
            f"{base}/v1/ogc/records/collections/{dataset_path}/items"
            f"/{dataset_name}_{dataset_version}"
        )
        collection_url = f"{base}/v1/ogc/records/collections/{dataset_path}"
        wfs_url = (
            f"{base}/v1/wfs/{dataset_name}/{dataset_version}?service=WFS&request=GetCapabilities"
        )

        ds = next(
            (dataset for dataset in datasets if str(dataset.schema.id) == str(dataset_name)),
            None,
        )

        return Response(
            {
                "type": "FeatureCollection",
                "features": [
                    self.build_record(
                        ds=ds,
                        version=dataset_version,
                        record_url=record_url,
                        collection_url=collection_url,
                        wfs_url=wfs_url,
                    )
                ],
                "links": [
                    {"rel": "self", "type": "application/geo+json", "href": record_url},
                ],
            }
        )

    def build_record(self, ds, version, record_url, collection_url, wfs_url):
        """Handle missing attributes and ensure each OGC field has the expected datatype."""
        properties = {
            "type": "dataset",
            "title": f"{ds.schema.id}",
            "language": {"code": "nl", "name": "Dutch (Netherlands)"},
        }

        if ds.schema.get("dateCreated"):
            properties["created"] = ds.schema.get("dateCreated")

        return (
            {
                "id": f"{ds.schema.id}_{version}",
                "type": "Feature",
                "conformsTo": [
                    "http://www.opengis.net/spec/ogcapi-records-1/1.0/conf/record-core"
                ],
                "geometry": "",
                "properties": properties,
                "links": [
                    {
                        "rel": "self",
                        "type": "application/geo+json",
                        "href": record_url,
                    },
                    {
                        "rel": "collection",
                        "type": "application/ogc-catalog+json",
                        "href": collection_url,
                    },
                    {
                        "rel": "WFS",
                        "type": "application/xml",
                        "href": wfs_url,
                    },
                ],
            },
        )

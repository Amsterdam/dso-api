import logging

from django.utils.functional import cached_property
from django.views.generic import TemplateView
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response
from rest_framework.views import APIView

from dso_api.dynamic_api.datasets import get_active_datasets
from rest_framework_dso.renderers import OGCRecordsHTMLRenderer

logger = logging.getLogger(__name__)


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
                        "href": "http://localhost:8090/v1/ogc/records/collections",
                    }
                ],
            }
        )


class OGCRecordsCollectionDetailView(APIView):
    """A JSON page for a single OGC record collection (dataset)."""

    renderer_classes = [JSONRenderer]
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
        records = []

        ds = next(
            (dataset for dataset in datasets if str(dataset.schema.id) == str(dataset_name)),
            None,
        )

        for version, _ in ds.schema.versions.items():
            records.extend(
                self.build_record_collection(
                    ds=ds,
                    version=version,
                    base=base,
                    collection_url=collection_url,
                )
            )

        return Response({"records": records})

    def build_record_collection(self, ds, version, base, collection_url):
        """Handle missing attributes and ensure each OGC field has the expected datatype."""
        metadata = {
            "id": f"{ds.schema.id}_{version}",
            "conformsTo": [],
            "type": "Collection",
            "itemType": "catalog",
            "title": ds.schema.title or getattr(ds.schema, "name", None),
            "description": ds.schema.description or "",
            "language": {"code": "nl", "name": "Dutch (Netherlands)"},
            "rights": list(ds.schema.auth),
            "recordsArrayName": "records",
            "links": [
                {
                    "rel": "self",
                    "type": "application/json",
                    "href": collection_url,
                },
            ],
        }

        for version, _ in ds.schema.versions.items():
            metadata["links"].append(
                {
                    "rel": f"{version}",
                    "type": "application/json",
                    "href": f"{base}/v1/ogc/records/collections/{ds.path}/items"
                    f"/{ds.schema.id}_{version}",
                }
            )

        if ds.schema.get("dateCreated"):
            metadata["created"] = ds.schema.get("dateCreated")

        if getattr(ds.schema, "contactPoint", None) is not None:
            metadata["contacts"] = list(ds.schema.contactPoint)
        else:
            metadata["contacts"] = [{"name": "Datapunt", "email": "datapunt@amsterdam.nl"}]

        if ds.schema.get("crs"):
            metadata["crs"] = [ds.schema.get("crs")]

        if ds.schema.get("theme"):
            metadata["themes"] = [{"concepts": ds.schema.get("theme")}]

        if ds.schema.get("keywords"):
            metadata["keywords"] = list(ds.schema.get("keywords"))

        if ds.schema.get("license"):
            metadata["license"] = ds.schema.license

        return [metadata]


class OGCRecordsCollectionItemsView(APIView):
    """Shows a JSON page with an overview of record collection items."""

    renderer_classes = [JSONRenderer]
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
                    "title": ds.schema.title or ds.name,
                    "description": ds.schema.description or "",
                    "links": [
                        {
                            "rel": "self",
                            "type": "application/json",
                            "href": (f"{base}/v1/ogc/records/collections/{ds.path}/items"),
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

        return Response({"items": items})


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

        wfs_url = (
            f"{base}/v1/wfs/{dataset_name}/{dataset_version}?service=WFS&request=GetCapabilities"
        )

        ds = next(
            (dataset for dataset in datasets if str(dataset.schema.id) == str(dataset_name)),
            None,
        )

        record = self.build_record(
            ds=ds,
            version=dataset_version,
            record_url=record_url,
            wfs_url=wfs_url,
        )

        return Response({"record": record})

    def build_record(self, ds, version, record_url, wfs_url):
        """Handle missing attributes and ensure each OGC field has the expected datatype."""
        metadata = {
            "id": f"{ds.schema.id}_{version}",
            "conformsTo": [],
            "language": {"code": "nl", "name": "Dutch (Netherlands)"},
            "links": [
                {
                    "rel": "self",
                    "type": "application/json",
                    "href": record_url,
                },
                {
                    "rel": "WFS",
                    "type": "application/json",
                    "href": wfs_url,
                },
            ],
        }

        if ds.schema.get("dateCreated"):
            metadata["created"] = ds.schema.get("dateCreated")

        return metadata

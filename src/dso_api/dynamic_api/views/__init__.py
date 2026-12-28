"""All views for the dynamically generated API, split by protocol type."""

from .api import DynamicApiViewSet, viewset_factory
from .doc import DatasetDocView, DocsIndexView
from .index import APIIndexView
from .mvt import DatasetMVTIndexView, DatasetMVTSingleView, DatasetMVTView, DatasetTileJSONView
from .oauth import oauth2_redirect
from .ogc import (
    OGCConformanceView,
    OGCIndexView,
    OGCRecordDetailView,
    OGCRecordsAPIView,
    OGCRecordsCollectionDetailView,
    OGCRecordsCollectionItemsView,
    OGCRecordsCollectionView,
    OGCRecordsIndexView,
)
from .wfs import DatasetWFSIndexView, DatasetWFSView

__all__ = (
    "DynamicApiViewSet",
    "APIIndexView",
    "DatasetDocView",
    "DatasetMVTView",
    "DatasetMVTIndexView",
    "DatasetMVTSingleView",
    "DatasetTileJSONView",
    "DatasetWFSView",
    "DatasetWFSIndexView",
    "OGCIndexView",
    "OGCConformanceView",
    "OGCRecordsIndexView",
    "OGCRecordsAPIView",
    "OGCRecordsCollectionView",
    "OGCRecordsCollectionDetailView",
    "OGCRecordsCollectionItemsView",
    "OGCRecordDetailView",
    "DocsIndexView",
    "oauth2_redirect",
    "viewset_factory",
)

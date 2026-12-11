"""Check the committed API manifest baseline against a deterministic integration registry."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "tests.settings")

import django  # noqa: E402

django.setup()

from django.urls import re_path  # noqa: E402

from django_api_versioning.registry import UrlRegistry  # noqa: E402
from django_api_versioning.settings import api_settings  # noqa: E402
from django_api_versioning.testing import (  # noqa: E402
    assert_api_contract_manifest_snapshot,
)

SNAPSHOT = ROOT / "tests" / "fixtures" / "api-contract-manifest-v2.json"


def _view(request):
    return None


def main() -> None:
    # Pin this fixture to the committed manifest's reviewed API range.
    api_settings.API_MIN_VERSION = 1
    api_settings.API_MAX_VERSION = 3

    registry = UrlRegistry()
    registry.register(
        "api/v1/orders/",
        _view,
        source_version=1,
        route_version=1,
        logical_endpoint="orders",
    )
    registry.register(
        "api/v2/orders/",
        _view,
        source_version=1,
        route_version=2,
        logical_endpoint="orders",
    )
    registry.remove("orders", 2)
    registry.register("health/", _view, logical_endpoint="health")
    registry.register_urlpattern(
        re_path(r"^regex/(?P<pk>[0-9]+)/$", _view),
        logical_endpoint="regex-items",
    )
    registry.register_endpoint_lifecycle(
        "orders",
        1,
        method=" get ",
        deprecated_at="2026-01-02T03:04:05+03:30",
        sunset="2026-12-01T00:00:00Z",
        replacement_version=2,
        migration_url="guides/orders-v2.md#consumer-changes",
        migration_summary=(
            "Use the v2 order representation and confirm the new required fields."
        ),
    )
    registry.remove("never-registered", 3)

    assert_api_contract_manifest_snapshot(
        SNAPSHOT,
        registry=registry,
        strict=True,
    )


if __name__ == "__main__":
    main()

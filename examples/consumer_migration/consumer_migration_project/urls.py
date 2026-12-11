"""Versioned routes for the consumer migration walkthrough."""

from consumer_app.views import (
    OrderViewSetV1,
    OrderViewSetV2,
    OrderViewSetV3,
)

from django_api_versioning.routers import VersionedRouter

router = VersionedRouter()
router.register("orders", OrderViewSetV1, version=1, basename="order")
router.register("orders", OrderViewSetV2, version=2, basename="order")
router.register("orders", OrderViewSetV3, version=3, basename="order")
router.set_lifecycle(
    "orders",
    "order-list",
    version=1,
    action="list",
    methods=["GET"],
    deprecated_at="2026-01-01T00:00:00Z",
    sunset="2027-06-30T00:00:00Z",
    replacement_version=2,
    migration_url=(
        "docs/articles/020-migrate-django-rest-api-v1-v2-without-duplicating.md"
    ),
    migration_summary=(
        "Use the v2 order representation and include the required currency field."
    ),
)
router.remove("orders", "order-legacy-export", from_version=3)

urlpatterns = router.urls

import json

import pytest
from django.views import View

from django_api_versioning.exceptions import (
    ContractSnapshotError,
    VersionMatrixError,
)
from django_api_versioning.registry import registry
from django_api_versioning.testing import (
    _diff,
    assert_schema_snapshot,
    assert_version_matrix,
    build_version_matrix,
)


def test_matrix_snapshot_created(tmp_path):
    registry.urlpatterns.clear()
    snapshot = tmp_path / "matrix.json"
    assert_version_matrix(snapshot=str(snapshot))
    assert snapshot.exists()


def test_matrix_snapshot_update_creates_non_empty_baseline(tmp_path):
    registry.urlpatterns.clear()
    registry.register("api/v1/x", lambda request: None, route_version=1)
    snapshot = tmp_path / "matrix.json"

    assert_version_matrix(snapshot=str(snapshot), update=True)

    assert json.loads(snapshot.read_text()) == {"api/v1/x": {"1": "<lambda>"}}
    assert_version_matrix(snapshot=str(snapshot), strict=True)


def test_strict_matrix_requires_existing_snapshot(tmp_path):
    registry.urlpatterns.clear()
    registry.register("api/v1/x", lambda request: None, route_version=1)
    snapshot = tmp_path / "matrix.json"

    with pytest.raises(VersionMatrixError, match="does not exist"):
        assert_version_matrix(snapshot=str(snapshot), strict=True)

    assert not snapshot.exists()


def test_strict_matrix_rejects_empty_registry(tmp_path):
    registry.urlpatterns.clear()
    snapshot = tmp_path / "matrix.json"

    with pytest.raises(VersionMatrixError, match="No endpoints are registered"):
        assert_version_matrix(snapshot=str(snapshot), strict=True)

    assert not snapshot.exists()


def test_strict_matrix_requires_snapshot_path():
    registry.urlpatterns.clear()

    with pytest.raises(VersionMatrixError, match="snapshot path is required"):
        assert_version_matrix(strict=True)


def test_matrix_without_snapshot_preserves_no_op_behavior():
    registry.urlpatterns.clear()

    assert_version_matrix() is None


def test_matrix_mismatch_raises(tmp_path):
    registry.urlpatterns.clear()
    snapshot = tmp_path / "matrix.json"
    snapshot.write_text(json.dumps({"api/v1/x": {"1": "old"}}))
    with pytest.raises(VersionMatrixError):
        assert_version_matrix(snapshot=str(snapshot))


class TestDiffFormatting:
    def test_diff_unversioned_label_not_prefixed_with_v(self):
        """Ensure unversioned routes use correct label without 'v' prefix."""
        expected = {"api/health/": {"unversioned": "old_view"}}
        current = {"api/health/": {"unversioned": "new_view"}}
        diff = _diff(expected, current)

        # Should NOT contain 'vunversioned' - that's the bug
        assert "vunversioned" not in diff
        # Should contain 'unversioned' without 'v' prefix
        assert "unversioned: old_view -> new_view" in diff

    def test_diff_versioned_label_has_v_prefix(self):
        """Ensure versioned routes use 'v' prefix correctly."""
        expected = {"api/v1/users/": {"1": "old_view"}}
        current = {"api/v1/users/": {"1": "new_view"}}
        diff = _diff(expected, current)

        # Should contain 'v1' with the 'v' prefix
        assert "v1: old_view -> new_view" in diff

    def test_diff_mixed_versioned_and_unversioned(self):
        """Ensure mixed versioned and unversioned routes format correctly."""
        expected = {
            "api/v1/users/": {"1": "old_users"},
            "api/health/": {"unversioned": "old_health"},
        }
        current = {
            "api/v1/users/": {"1": "new_users"},
            "api/health/": {"unversioned": "new_health"},
        }
        diff = _diff(expected, current)

        # Check both labels appear correctly
        assert "v1: old_users -> new_users" in diff
        assert "unversioned: old_health -> new_health" in diff
        # Make sure bug (vunversioned) doesn't appear
        assert "vunversioned" not in diff

    def test_diff_no_changes_when_identical(self):
        """Ensure no diff is output when matrices are identical."""
        matrix = {"api/v1/users/": {"1": "view_func"}}
        diff = _diff(matrix, matrix)

        assert diff == ""

    def test_diff_route_missing_in_current(self):
        """Ensure missing routes are shown in diff."""
        expected = {"api/v1/users/": {"1": "old_view"}}
        current = {}
        diff = _diff(expected, current)

        assert "api/v1/users/" in diff
        assert "<missing>" in diff


def test_build_version_matrix_supports_callable_instances():
    class CallableView:
        def __call__(self, request):
            return None

    registry.register("api/v1/callable/", CallableView(), route_version=1)

    assert build_version_matrix() == {"api/v1/callable/": {"1": "CallableView"}}


def test_build_version_matrix_uses_class_name_for_class_based_views():
    class SampleView(View):
        def get(self, request):
            return None

    registry.register("api/v1/items/", SampleView, route_version=1)

    assert build_version_matrix() == {"api/v1/items/": {"1": "SampleView"}}


def test_schema_snapshot_is_created_and_verified(tmp_path):
    schema = {
        "openapi": "3.1.0",
        "paths": {"/api/v1/users/": {"get": {"responses": {"200": {}}}}},
    }
    snapshot = tmp_path / "contracts" / "v1.json"

    assert_schema_snapshot(schema, snapshot, update=True)
    assert snapshot.is_file()
    assert_schema_snapshot(schema, snapshot, strict=True)


def test_schema_snapshot_strict_mode_requires_a_reviewed_baseline(tmp_path):
    snapshot = tmp_path / "v1.json"

    with pytest.raises(ContractSnapshotError, match="does not exist"):
        assert_schema_snapshot({"openapi": "3.1.0"}, snapshot, strict=True)

    assert not snapshot.exists()


def test_schema_snapshot_detects_unreviewed_contract_drift(tmp_path):
    snapshot = tmp_path / "v1.json"
    assert_schema_snapshot({"openapi": "3.1.0"}, snapshot, update=True)

    with pytest.raises(ContractSnapshotError, match="differs from its reviewed"):
        assert_schema_snapshot(
            {"openapi": "3.1.0", "paths": {"/api/v1/new/": {}}},
            snapshot,
            strict=True,
        )


def test_schema_snapshot_rejects_non_mapping_input(tmp_path):
    with pytest.raises(ContractSnapshotError, match="must be a mapping"):
        assert_schema_snapshot([], tmp_path / "v1.json")


def test_matrix_snapshot_update_creates_missing_parent_directories(tmp_path):
    registry.urlpatterns.clear()
    registry.register("api/v1/x", lambda request: None, route_version=1)
    snapshot = tmp_path / "nested" / "snapshots" / "matrix.json"

    assert_version_matrix(snapshot=str(snapshot), update=True)

    assert snapshot.is_file()
    assert json.loads(snapshot.read_text(encoding="utf-8")) == {
        "api/v1/x": {"1": "<lambda>"}
    }


def _manifest_registry(*, sunset="2026-12-01T00:00:00Z"):
    from django_api_versioning.registry import UrlRegistry

    target = UrlRegistry()
    target.register(
        "api/v1/orders/",
        lambda request: None,
        source_version=1,
        route_version=1,
        logical_endpoint="orders",
    )
    target.register(
        "api/v2/orders/",
        lambda request: None,
        source_version=1,
        route_version=2,
        logical_endpoint="orders",
    )
    target.register_endpoint_lifecycle(
        "orders",
        1,
        method="GET",
        deprecated_at="2026-01-01T00:00:00Z",
        sunset=sunset,
    )
    return target


def test_api_manifest_snapshot_accepts_an_unchanged_reviewed_baseline(tmp_path):
    from django_api_versioning.testing import assert_api_contract_manifest_snapshot

    target = _manifest_registry()
    snapshot = tmp_path / "manifest.json"

    assert_api_contract_manifest_snapshot(
        snapshot, registry=target, update=True, strict=False
    )
    assert_api_contract_manifest_snapshot(snapshot, registry=target, strict=True)


def test_api_manifest_snapshot_strict_mode_requires_a_baseline(tmp_path):
    from django_api_versioning.testing import assert_api_contract_manifest_snapshot

    target = _manifest_registry()
    snapshot = tmp_path / "missing.json"

    with pytest.raises(ContractSnapshotError, match="does not exist"):
        assert_api_contract_manifest_snapshot(snapshot, registry=target, strict=True)

    assert not snapshot.exists()


def test_api_manifest_snapshot_strict_mode_rejects_empty_registry(tmp_path):
    from django_api_versioning.registry import UrlRegistry
    from django_api_versioning.testing import assert_api_contract_manifest_snapshot

    with pytest.raises(ContractSnapshotError, match="manifest is empty"):
        assert_api_contract_manifest_snapshot(
            tmp_path / "empty.json", registry=UrlRegistry(), strict=True
        )


def test_api_manifest_snapshot_rejects_malformed_json(tmp_path):
    from django_api_versioning.testing import assert_api_contract_manifest_snapshot

    snapshot = tmp_path / "malformed.json"
    snapshot.write_text("{not-json", encoding="utf-8")

    with pytest.raises(ContractSnapshotError, match="not valid readable JSON"):
        assert_api_contract_manifest_snapshot(
            snapshot, registry=_manifest_registry(), strict=True
        )


def test_api_manifest_snapshot_rejects_valid_json_with_invalid_shape(tmp_path):
    from django_api_versioning.testing import assert_api_contract_manifest_snapshot

    snapshot = tmp_path / "wrong-shape.json"
    snapshot.write_text('{"routes": []}', encoding="utf-8")

    with pytest.raises(ContractSnapshotError, match="must be a JSON object"):
        assert_api_contract_manifest_snapshot(
            snapshot, registry=_manifest_registry(), strict=True
        )


def test_api_manifest_snapshot_reports_route_removal_and_state_drift(tmp_path):
    from django_api_versioning.testing import assert_api_contract_manifest_snapshot

    target = _manifest_registry()
    snapshot = tmp_path / "manifest.json"
    assert_api_contract_manifest_snapshot(
        snapshot, registry=target, update=True, strict=False
    )

    target.remove("orders", 2)
    with pytest.raises(ContractSnapshotError) as error:
        assert_api_contract_manifest_snapshot(snapshot, registry=target, strict=True)

    message = str(error.value)
    assert "api/v2/orders/" in message
    assert "v2" in message
    assert "state 'active' -> 'removed'" in message
    assert "removal boundary" in message


def test_api_manifest_snapshot_reports_lifecycle_metadata_drift(tmp_path):
    from django_api_versioning.testing import assert_api_contract_manifest_snapshot

    snapshot = tmp_path / "manifest.json"
    reviewed = _manifest_registry(sunset="2026-12-01T00:00:00Z")
    current = _manifest_registry(sunset="2027-01-01T00:00:00Z")
    assert_api_contract_manifest_snapshot(
        snapshot, registry=reviewed, update=True, strict=False
    )

    with pytest.raises(ContractSnapshotError) as error:
        assert_api_contract_manifest_snapshot(snapshot, registry=current, strict=True)

    message = str(error.value)
    assert "lifecycle endpoint='orders' v1 method='GET'" in message
    assert "sunset" in message
    assert "2026-12-01T00:00:00Z" in message
    assert "2027-01-01T00:00:00Z" in message


def test_api_manifest_snapshot_refresh_requires_explicit_non_strict_update(tmp_path):
    from django_api_versioning.testing import assert_api_contract_manifest_snapshot

    target = _manifest_registry()
    snapshot = tmp_path / "nested" / "manifest.json"

    with pytest.raises(ContractSnapshotError, match="mutually exclusive"):
        assert_api_contract_manifest_snapshot(
            snapshot, registry=target, update=True, strict=True
        )

    assert_api_contract_manifest_snapshot(
        snapshot, registry=target, update=True, strict=False
    )
    assert snapshot.is_file()
    assert_api_contract_manifest_snapshot(snapshot, registry=target, strict=True)


def test_api_manifest_snapshot_non_strict_check_does_not_create_missing_baseline(
    tmp_path,
):
    from django_api_versioning.testing import assert_api_contract_manifest_snapshot

    snapshot = tmp_path / "missing.json"
    assert_api_contract_manifest_snapshot(
        snapshot, registry=_manifest_registry(), strict=False
    )
    assert not snapshot.exists()


def _route_only_manifest_registry():
    from django_api_versioning.registry import UrlRegistry

    target = UrlRegistry()
    target.register(
        "api/v1/orders/",
        lambda request: None,
        source_version=1,
        route_version=1,
        logical_endpoint="orders",
    )
    return target


def test_api_manifest_snapshot_diff_reports_format_and_api_range_changes(tmp_path):
    from django_api_versioning.testing import assert_api_contract_manifest_snapshot

    target = _manifest_registry()
    snapshot = tmp_path / "manifest.json"
    assert_api_contract_manifest_snapshot(
        snapshot, registry=target, update=True, strict=False
    )
    expected = json.loads(snapshot.read_text(encoding="utf-8"))
    expected["manifest_format_version"] = 0
    expected["api_version_range"]["maximum"] = 99
    snapshot.write_text(json.dumps(expected), encoding="utf-8")

    with pytest.raises(ContractSnapshotError) as error:
        assert_api_contract_manifest_snapshot(snapshot, registry=target, strict=True)

    message = str(error.value)
    assert "manifest format: 0 -> 1" in message
    assert "api version range:" in message


def test_api_manifest_snapshot_diff_reports_added_and_removed_routes(tmp_path):
    from django_api_versioning.registry import UrlRegistry
    from django_api_versioning.testing import assert_api_contract_manifest_snapshot

    snapshot = tmp_path / "manifest.json"
    baseline = _route_only_manifest_registry()
    current = UrlRegistry()
    current.register(
        "api/v2/invoices/",
        lambda request: None,
        source_version=2,
        route_version=2,
        logical_endpoint="invoices",
    )
    assert_api_contract_manifest_snapshot(
        snapshot, registry=baseline, update=True, strict=False
    )

    with pytest.raises(ContractSnapshotError) as error:
        assert_api_contract_manifest_snapshot(snapshot, registry=current, strict=True)

    message = str(error.value)
    assert "+ route 'api/v2/invoices/' (v2, endpoint='invoices', kind=path)" in message
    assert "- route 'api/v1/orders/' (v1, endpoint='orders', kind=path)" in message


def test_api_manifest_snapshot_diff_reports_added_and_removed_lifecycle_records(
    tmp_path,
):
    from django_api_versioning.testing import assert_api_contract_manifest_snapshot

    snapshot = tmp_path / "manifest.json"
    reviewed = _route_only_manifest_registry()
    current = _manifest_registry()
    assert_api_contract_manifest_snapshot(
        snapshot, registry=reviewed, update=True, strict=False
    )

    with pytest.raises(ContractSnapshotError) as added_error:
        assert_api_contract_manifest_snapshot(snapshot, registry=current, strict=True)
    assert "+ lifecycle endpoint='orders' v1 method='GET'" in str(added_error.value)

    assert_api_contract_manifest_snapshot(
        snapshot, registry=current, update=True, strict=False
    )
    with pytest.raises(ContractSnapshotError) as removed_error:
        assert_api_contract_manifest_snapshot(
            snapshot, registry=reviewed, strict=True
        )
    assert "- lifecycle endpoint='orders' v1 method='GET'" in str(removed_error.value)


def test_api_manifest_snapshot_wraps_invalid_registry_type(tmp_path):
    from django_api_versioning.testing import assert_api_contract_manifest_snapshot

    with pytest.raises(ContractSnapshotError, match="Cannot build API contract manifest"):
        assert_api_contract_manifest_snapshot(
            tmp_path / "manifest.json", registry=object(), strict=False
        )


def test_api_manifest_snapshot_wraps_baseline_write_errors(tmp_path):
    from django_api_versioning.testing import assert_api_contract_manifest_snapshot

    destination = tmp_path / "existing-directory"
    destination.mkdir()

    with pytest.raises(ContractSnapshotError, match="Could not write API contract"):
        assert_api_contract_manifest_snapshot(
            destination, registry=_manifest_registry(), update=True, strict=False
        )

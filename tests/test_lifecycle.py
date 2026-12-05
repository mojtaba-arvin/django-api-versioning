from datetime import date, datetime, timedelta, timezone

import pytest
from django.http import HttpResponse
from django.test import RequestFactory

from django_api_versioning.lifecycle import LifecycleMiddleware, _to_http_date
from django_api_versioning.settings import api_settings as settings

# Dates relative to "today" so the tests never depend on the current date.
FUTURE = (date.today() + timedelta(days=365)).isoformat()
PAST = (date.today() - timedelta(days=365)).isoformat()
DEPRECATED_AT = "2025-01-01T00:00:00+00:00"


def _request(version: str):
    request = RequestFactory().get(f"/api/v{version}/users")
    request.version = version
    return request


def test_deprecated_version_gets_headers(monkeypatch):
    monkeypatch.setitem(
        settings.API_VERSION_LIFECYCLE,
        2,
        {"status": "deprecated", "deprecated_at": DEPRECATED_AT, "sunset": FUTURE},
    )
    middleware = LifecycleMiddleware(lambda req: HttpResponse("ok"))
    response = middleware(_request("2"))

    assert response["Deprecation"] == "@1735689600"
    assert "Sunset" in response


def test_deprecated_without_sunset_only_deprecation(monkeypatch):
    monkeypatch.setitem(
        settings.API_VERSION_LIFECYCLE,
        2,
        {"status": "deprecated", "deprecated_at": DEPRECATED_AT},
    )
    middleware = LifecycleMiddleware(lambda req: HttpResponse("ok"))
    response = middleware(_request("2"))

    assert response["Deprecation"] == "@1735689600"
    assert "Sunset" not in response


def test_deprecated_without_valid_deprecation_date_omits_header(monkeypatch, caplog):
    monkeypatch.setitem(
        settings.API_VERSION_LIFECYCLE,
        2,
        {"status": "deprecated", "deprecated_at": "not-a-date"},
    )
    middleware = LifecycleMiddleware(lambda req: HttpResponse("ok"))
    response = middleware(_request("2"))

    assert response.status_code == 200
    assert "Deprecation" not in response
    assert "no valid deprecated_at date" in caplog.text


def test_retired_version_keeps_lifecycle_headers_on_410(monkeypatch):
    """The enforced 410 response still carries the configured lifecycle dates."""
    monkeypatch.setitem(
        settings.API_VERSION_LIFECYCLE,
        1,
        {
            "status": "retired",
            "deprecated_at": DEPRECATED_AT,
            "sunset": PAST,
        },
    )
    request = _request("1")
    middleware = LifecycleMiddleware(lambda req: HttpResponse("ok"))

    response = middleware.process_view(request, lambda req: HttpResponse("ok"), [], {})
    assert response is not None
    response = middleware.process_response(request, response)

    assert response.status_code == 410
    assert response["Deprecation"] == "@1735689600"
    assert "Sunset" in response


def test_response_short_circuited_before_view_keeps_lifecycle_headers(monkeypatch):
    """A response created before process_view still gets retirement headers."""
    monkeypatch.setitem(
        settings.API_VERSION_LIFECYCLE,
        1,
        {
            "status": "retired",
            "deprecated_at": DEPRECATED_AT,
            "sunset": PAST,
        },
    )
    request = _request("1")
    middleware = LifecycleMiddleware(lambda req: HttpResponse("blocked"))

    response = middleware.process_response(request, HttpResponse("blocked"))

    assert response.status_code == 410
    assert response["Deprecation"] == "@1735689600"
    assert "Sunset" in response


def test_retired_version_returns_410(monkeypatch):
    monkeypatch.setitem(
        settings.API_VERSION_LIFECYCLE,
        1,
        {"status": "retired", "sunset": PAST},
    )
    middleware = LifecycleMiddleware(lambda req: HttpResponse("ok"))
    response = middleware(_request("1"))

    assert response.status_code == 410


def test_future_sunset_with_retired_status_still_serves(monkeypatch):
    """status=retired but sunset is in the future -> serve normally with no 410."""
    monkeypatch.setitem(
        settings.API_VERSION_LIFECYCLE,
        1,
        {"status": "retired", "sunset": FUTURE},
    )
    middleware = LifecycleMiddleware(lambda req: HttpResponse("ok"))
    response = middleware(_request("1"))

    assert response.status_code == 200


def test_retired_with_future_sunset_sends_sunset_header(monkeypatch):
    """A retired version still being served must warn clients via ``Sunset``."""
    monkeypatch.setitem(
        settings.API_VERSION_LIFECYCLE,
        1,
        {"status": "retired", "sunset": FUTURE},
    )
    middleware = LifecycleMiddleware(lambda req: HttpResponse("ok"))
    response = middleware(_request("1"))

    assert response.status_code == 200
    assert "Sunset" in response
    assert "Deprecation" not in response


def test_retired_with_future_sunset_and_deprecated_at_sends_both(monkeypatch):
    monkeypatch.setitem(
        settings.API_VERSION_LIFECYCLE,
        1,
        {"status": "retired", "deprecated_at": DEPRECATED_AT, "sunset": FUTURE},
    )
    middleware = LifecycleMiddleware(lambda req: HttpResponse("ok"))
    response = middleware(_request("1"))

    assert response.status_code == 200
    assert response["Deprecation"] == "@1735689600"
    assert "Sunset" in response


def test_retired_with_future_sunset_does_not_warn_about_missing_deprecated_at(
    monkeypatch, caplog
):
    """The missing-``deprecated_at`` warning is specific to deprecated versions."""
    monkeypatch.setitem(
        settings.API_VERSION_LIFECYCLE,
        1,
        {"status": "retired", "sunset": FUTURE},
    )
    middleware = LifecycleMiddleware(lambda req: HttpResponse("ok"))
    middleware(_request("1"))

    assert "no valid deprecated_at date" not in caplog.text


def test_active_version_has_no_headers(monkeypatch):
    monkeypatch.setitem(settings.API_VERSION_LIFECYCLE, 3, {"status": "active"})
    middleware = LifecycleMiddleware(lambda req: HttpResponse("ok"))
    response = middleware(_request("3"))

    assert "Deprecation" not in response
    assert "Sunset" not in response


def test_unknown_version_is_passthrough(monkeypatch):
    monkeypatch.setitem(settings.API_VERSION_LIFECYCLE, 3, {"status": "active"})
    middleware = LifecycleMiddleware(lambda req: HttpResponse("ok"))
    response = middleware(_request("99"))

    assert response.status_code == 200
    assert "Deprecation" not in response


def test_unrelated_route_version_kwarg_does_not_enforce_retirement(monkeypatch):
    """A non-API view with a version parameter must not receive API 410."""
    from django.urls import ResolverMatch

    monkeypatch.setitem(
        settings.API_VERSION_LIFECYCLE,
        2,
        {"status": "retired", "sunset": PAST},
    )
    request = RequestFactory().get("/documents/2/")
    request.version = None
    request.resolver_match = ResolverMatch(
        lambda req: HttpResponse("document"),
        (),
        {"version": "2"},
        route="documents/<int:version>/",
    )

    middleware = LifecycleMiddleware(lambda req: HttpResponse("document"))
    response = middleware(request)

    assert response.status_code == 200
    assert "Deprecation" not in response
    assert "Sunset" not in response


def test_request_without_version_is_passthrough():
    request = RequestFactory().get("/some/path")
    middleware = LifecycleMiddleware(lambda req: HttpResponse("ok"))
    response = middleware(request)

    assert response.status_code == 200


def test_invalid_sunset_date_is_ignored(monkeypatch, caplog):
    monkeypatch.setitem(
        settings.API_VERSION_LIFECYCLE,
        2,
        {
            "status": "deprecated",
            "deprecated_at": DEPRECATED_AT,
            "sunset": "not-a-date",
        },
    )
    middleware = LifecycleMiddleware(lambda req: HttpResponse("ok"))
    response = middleware(_request("2"))

    assert response["Deprecation"] == "@1735689600"
    assert "Sunset" not in response
    assert "Invalid sunset date" in caplog.text


def test_non_string_sunset_is_ignored(monkeypatch, caplog):
    monkeypatch.setitem(
        settings.API_VERSION_LIFECYCLE,
        2,
        {
            "status": "deprecated",
            "deprecated_at": DEPRECATED_AT,
            "sunset": 123,
        },
    )
    middleware = LifecycleMiddleware(lambda req: HttpResponse("ok"))
    response = middleware(_request("2"))

    assert response.status_code == 200
    assert response["Deprecation"] == "@1735689600"
    assert "Sunset" not in response
    assert "Invalid sunset date" in caplog.text


def test_timezone_aware_sunset_is_converted_to_utc(monkeypatch):
    monkeypatch.setitem(
        settings.API_VERSION_LIFECYCLE,
        2,
        {
            "status": "deprecated",
            "deprecated_at": "2030-01-01T12:00:00+03:00",
            "sunset": "2030-01-01T12:00:00+03:00",
        },
    )
    middleware = LifecycleMiddleware(lambda req: HttpResponse("ok"))
    response = middleware(_request("2"))

    assert response["Deprecation"] == "@1893488400"
    assert response["Sunset"] == "Tue, 01 Jan 2030 09:00:00 GMT"


def test_utc_z_suffix_is_supported_on_python_310(monkeypatch):
    monkeypatch.setitem(
        settings.API_VERSION_LIFECYCLE,
        2,
        {
            "status": "deprecated",
            "deprecated_at": "2030-01-01T12:00:00Z",
            "sunset": "2030-01-02T12:00:00Z",
        },
    )
    middleware = LifecycleMiddleware(lambda req: HttpResponse("ok"))
    response = middleware(_request("2"))

    assert response.status_code == 200
    assert response["Deprecation"] == "@1893499200"
    assert response["Sunset"] == "Wed, 02 Jan 2030 12:00:00 GMT"


# Tests for _extract_version() and _extract_version_from_path()
class TestVersionExtraction:
    """Focused unit tests for version extraction logic."""

    def test_extract_version_prefers_request_version(self):
        """Version extraction prefers request.version when set."""
        from django_api_versioning.lifecycle import _extract_version

        request = RequestFactory().get("/api/v2/users/")
        request.version = "3"
        # Even though path says v2, request.version should win
        version = _extract_version(request)
        assert version == 3

    def test_extract_version_accepts_integer_request_version(self):
        """Integer request.version values are accepted without coercion."""
        from django_api_versioning.lifecycle import _extract_version

        request = RequestFactory().get("/unrelated/")
        request.version = 3

        assert _extract_version(request) == 3

    def test_extract_version_prefers_resolver_match_kwargs(self):
        """Version extraction prefers resolver_match.kwargs["version"] over path."""
        from unittest.mock import Mock

        from django_api_versioning.lifecycle import _extract_version

        request = RequestFactory().get("/api/v2/users/")
        request.version = None
        request.resolver_match = Mock()
        request.resolver_match.kwargs = {"version": "4"}
        request.resolver_match.route = "api/v4/users/"
        # The matched API route, not an unrelated request attribute, is authoritative.
        version = _extract_version(request)
        assert version == 4

    def test_unrelated_route_version_kwarg_is_not_an_api_version(self):
        """A generic Django version parameter must not trigger API lifecycle."""
        from unittest.mock import Mock

        from django_api_versioning.lifecycle import _extract_version

        request = RequestFactory().get("/documents/2/")
        request.version = None
        request.resolver_match = Mock()
        request.resolver_match.kwargs = {"version": "2"}
        request.resolver_match.route = "documents/<int:version>/"

        assert _extract_version(request) is None

    def test_extract_version_falls_back_to_path(self):
        """Version extraction falls back to URL path when others are unavailable."""
        from django_api_versioning.lifecycle import _extract_version

        request = RequestFactory().get("/api/v2/users/")
        request.version = None
        request.resolver_match = None
        # Should extract version from path
        version = _extract_version(request)
        assert version == 2

    def test_extract_version_from_path_static_url(self):
        """Extract version from static URL path."""
        from django_api_versioning.lifecycle import _extract_version_from_path

        request = RequestFactory().get("/api/v1/users/")
        request.version = None
        version = _extract_version_from_path(request)
        assert version == 1

    def test_extract_version_multi_digit_version(self):
        """Extract multi-digit version numbers from path."""
        from django_api_versioning.lifecycle import _extract_version_from_path

        request = RequestFactory().get("/api/v42/users/")
        request.version = None
        version = _extract_version_from_path(request)
        assert version == 42

    def test_extract_version_with_url_parameters(self):
        """Version is extracted from prefix, not from URL parameters."""
        from django_api_versioning.lifecycle import _extract_version_from_path

        request = RequestFactory().get("/api/v2/users/42/")
        request.version = None
        # Should extract v2, not 42
        version = _extract_version_from_path(request)
        assert version == 2

    def test_extract_version_with_query_string(self):
        """Query string doesn't affect version extraction."""
        from django_api_versioning.lifecycle import _extract_version_from_path

        request = RequestFactory().get("/api/v2/users/?page=1&limit=10")
        request.version = None
        version = _extract_version_from_path(request)
        assert version == 2

    def test_extract_version_no_match_returns_none(self):
        """Returns None when path doesn't match API_BASE_PATH pattern."""
        from django_api_versioning.lifecycle import _extract_version_from_path

        request = RequestFactory().get("/unrelated/path/")
        request.version = None
        version = _extract_version_from_path(request)
        assert version is None

    def test_extract_version_invalid_version_format(self):
        """Returns None for non-numeric version strings."""
        from django_api_versioning.lifecycle import _extract_version_from_path

        request = RequestFactory().get("/api/vx/users/")
        request.version = None
        version = _extract_version_from_path(request)
        assert version is None

    def test_extract_version_from_nested_include_prefix(self):
        """Version extraction supports APIs mounted below a parent URL prefix."""
        from django_api_versioning.lifecycle import _extract_version_from_path

        request = RequestFactory().get("/prefix/api/v2/users/")
        request.version = None
        assert _extract_version_from_path(request) == 2

    def test_extract_version_requires_api_base_path_segment_boundary(self):
        """A matching API base path must start at a path-segment boundary."""
        from django_api_versioning.lifecycle import _extract_version_from_path

        request = RequestFactory().get("/prefixnotapi/v2/users/")
        request.version = None
        assert _extract_version_from_path(request) is None

    def test_extract_version_with_request_version_invalid(self):
        """Invalid request.version falls back to path extraction."""
        from django_api_versioning.lifecycle import _extract_version

        request = RequestFactory().get("/api/v2/users/")
        request.version = "not_a_number"
        version = _extract_version(request)
        # Should fall back to path and get 2
        assert version == 2

    @pytest.mark.parametrize("invalid_version", [True, 2.5, "2.5", " 2 "])
    def test_non_integer_request_versions_are_not_truncated(self, invalid_version):
        """Booleans, floats and malformed strings must not alias an integer version."""
        from django_api_versioning.lifecycle import _extract_version

        request = RequestFactory().get("/unrelated/")
        request.version = invalid_version
        request.resolver_match = None

        assert _extract_version(request) is None

    def test_non_integer_resolver_version_is_not_truncated(self):
        """Resolver kwargs use the same strict version parsing as request.version."""
        from unittest.mock import Mock

        from django_api_versioning.lifecycle import _extract_version

        request = RequestFactory().get("/unrelated/")
        request.version = None
        request.resolver_match = Mock()
        request.resolver_match.kwargs = {"version": 2.5}

        assert _extract_version(request) is None

    def test_extract_version_empty_lifecycle_config(self):
        """Version extraction works even with empty lifecycle config."""
        from django_api_versioning.lifecycle import _extract_version

        request = RequestFactory().get("/api/v2/users/")
        request.version = None
        request.resolver_match = None
        version = _extract_version(request)
        # Should still extract from path
        assert version == 2

    def test_extract_version_no_resolver_match(self):
        """Handles missing resolver_match gracefully."""
        from django_api_versioning.lifecycle import _extract_version

        request = RequestFactory().get("/api/v1/users/")
        request.version = None
        # Don't set resolver_match at all
        version = _extract_version(request)
        assert version == 1

    def test_extract_version_precedence_order(self):
        """Verifies resolver metadata > request.version > path fallback precedence."""
        from unittest.mock import Mock

        from django_api_versioning.lifecycle import _extract_version

        # A version captured by the actual resolver wins over an unrelated
        # request.version value; the route selected by Django is authoritative.
        request = RequestFactory().get("/api/v1/users/")
        request.version = "5"
        request.resolver_match = Mock()
        request.resolver_match.kwargs = {"version": "3"}
        request.resolver_match.route = "api/v3/users/"
        version = _extract_version(request)
        assert version == 3

        # An unrelated route has no API version metadata; request.version remains a fallback.
        request.resolver_match.kwargs = {}
        request.resolver_match.route = "documents/<int:pk>/"
        version = _extract_version(request)
        assert version == 5

        # When resolver metadata and request.version are both absent, path wins.
        request.resolver_match.kwargs = {}
        request.version = None
        version = _extract_version(request)
        assert version == 1


# Tests for override_settings compatibility
class TestOverrideSettingsCompatibility:
    """Regression tests for override_settings compatibility (Bug: LifecycleMiddleware ignores override_settings)."""

    def test_override_settings_lifecycle_active_version(self):
        """override_settings(API_VERSION_LIFECYCLE) should affect middleware behavior."""
        from django.test import override_settings

        with override_settings(API_VERSION_LIFECYCLE={1: {"status": "active"}}):
            middleware = LifecycleMiddleware(lambda req: HttpResponse("ok"))
            response = middleware(_request("1"))

            assert response.status_code == 200
            assert "Deprecation" not in response

    def test_override_settings_lifecycle_deprecated_version(self):
        """override_settings should apply deprecated status and Sunset header."""
        from django.test import override_settings

        with override_settings(
            API_VERSION_LIFECYCLE={
                2: {
                    "status": "deprecated",
                    "deprecated_at": DEPRECATED_AT,
                    "sunset": FUTURE,
                }
            }
        ):
            middleware = LifecycleMiddleware(lambda req: HttpResponse("ok"))
            response = middleware(_request("2"))

            assert response.status_code == 200
            assert response["Deprecation"] == "@1735689600"
            assert "Sunset" in response

    def test_override_settings_lifecycle_retired_past_sunset(self):
        """override_settings with past sunset should return 410."""
        from django.test import override_settings

        with override_settings(
            API_VERSION_LIFECYCLE={1: {"status": "retired", "sunset": PAST}}
        ):
            middleware = LifecycleMiddleware(lambda req: HttpResponse("ok"))
            response = middleware(_request("1"))

            assert response.status_code == 410

    def test_override_settings_lifecycle_retired_future_sunset(self):
        """override_settings with future sunset should serve normally."""
        from django.test import override_settings

        with override_settings(
            API_VERSION_LIFECYCLE={1: {"status": "retired", "sunset": FUTURE}}
        ):
            middleware = LifecycleMiddleware(lambda req: HttpResponse("ok"))
            response = middleware(_request("1"))

            assert response.status_code == 200
            assert "Deprecation" not in response

    def test_override_settings_lifecycle_empty_dict(self):
        """override_settings with empty lifecycle should pass through."""
        from django.test import override_settings

        with override_settings(API_VERSION_LIFECYCLE={}):
            middleware = LifecycleMiddleware(lambda req: HttpResponse("ok"))
            response = middleware(_request("1"))

            assert response.status_code == 200
            assert "Deprecation" not in response

    def test_override_settings_lifecycle_removed(self):
        """After override_settings context ends, behavior should revert."""
        from django.test import override_settings

        # First, with override_settings: version 1 is retired
        with override_settings(
            API_VERSION_LIFECYCLE={1: {"status": "retired", "sunset": PAST}}
        ):
            middleware = LifecycleMiddleware(lambda req: HttpResponse("ok"))
            response = middleware(_request("1"))
            assert response.status_code == 410

        # Then, outside context: version 1 uses cached settings (no lifecycle entry)
        middleware = LifecycleMiddleware(lambda req: HttpResponse("ok"))
        response = middleware(_request("1"))
        assert response.status_code == 200
        assert "Deprecation" not in response

    def test_override_settings_base_path_extraction(self):
        """override_settings(API_BASE_PATH) should affect version extraction."""
        from django.test import override_settings

        from django_api_versioning.lifecycle import _extract_version_from_path

        with override_settings(API_BASE_PATH="svc/v{version}/"):
            request = RequestFactory().get("/svc/v2/things/")
            request.version = None
            version = _extract_version_from_path(request)
            assert version == 2

    def test_override_settings_base_path_extraction_custom_format(self):
        """override_settings with custom base path format should work."""
        from django.test import override_settings

        from django_api_versioning.lifecycle import _extract_version_from_path

        with override_settings(API_BASE_PATH="api/version-{version}/"):
            request = RequestFactory().get("/api/version-3/users/")
            request.version = None
            version = _extract_version_from_path(request)
            assert version == 3

    def test_override_settings_base_path_unchanged_outside_context(self):
        """Version extraction should revert after override_settings context."""
        from django.test import override_settings

        from django_api_versioning.lifecycle import _extract_version_from_path

        # With override_settings, custom path works
        with override_settings(API_BASE_PATH="svc/v{version}/"):
            request = RequestFactory().get("/svc/v2/things/")
            request.version = None
            version = _extract_version_from_path(request)
            assert version == 2

        # Outside override_settings, custom path doesn't match
        request = RequestFactory().get("/svc/v2/things/")
        request.version = None
        version = _extract_version_from_path(request)
        assert version is None  # Uses default api/v{version}/, doesn't match svc/

    def test_override_settings_lifecycle_multiple_versions(self):
        """override_settings with multiple lifecycle entries should work."""
        from django.test import override_settings

        with override_settings(
            API_VERSION_LIFECYCLE={
                1: {"status": "retired", "sunset": PAST},
                2: {
                    "status": "deprecated",
                    "deprecated_at": DEPRECATED_AT,
                    "sunset": FUTURE,
                },
                3: {"status": "active"},
            }
        ):
            middleware = LifecycleMiddleware(lambda req: HttpResponse("ok"))

            # Version 1: retired with past sunset -> 410
            response = middleware(_request("1"))
            assert response.status_code == 410

            # Version 2: deprecated with future sunset -> 200 with headers
            response = middleware(_request("2"))
            assert response.status_code == 200
            assert response["Deprecation"] == "@1735689600"

            # Version 3: active -> 200 with no headers
            response = middleware(_request("3"))
            assert response.status_code == 200
            assert "Deprecation" not in response

    def test_override_settings_with_extract_version_precedence(self):
        """Version extraction precedence should work with override_settings."""
        from django.test import override_settings

        from django_api_versioning.lifecycle import _extract_version

        with override_settings(API_BASE_PATH="custom/v{version}/"):
            # request.version takes precedence even with custom base path
            request = RequestFactory().get("/custom/v1/things/")
            request.version = "5"
            request.resolver_match = None
            version = _extract_version(request)
            assert version == 5

            # Falls back to custom path when request.version is None
            request.version = None
            version = _extract_version(request)
            assert version == 1

    def test_override_settings_deprecated_without_sunset(self):
        """override_settings with deprecated status but no sunset."""
        from django.test import override_settings

        with override_settings(
            API_VERSION_LIFECYCLE={
                2: {
                    "status": "deprecated",
                    "deprecated_at": DEPRECATED_AT,
                }
            }
        ):
            middleware = LifecycleMiddleware(lambda req: HttpResponse("ok"))
            response = middleware(_request("2"))

            assert response.status_code == 200
            assert response["Deprecation"] == "@1735689600"
            assert "Sunset" not in response

    def test_override_settings_lifecycle_and_base_path_together(self):
        """override_settings with both lifecycle and base path changes."""
        from django.test import override_settings

        from django_api_versioning.lifecycle import _extract_version

        with override_settings(
            API_BASE_PATH="svc/v{version}/",
            API_VERSION_LIFECYCLE={2: {"status": "retired", "sunset": PAST}},
        ):
            middleware = LifecycleMiddleware(lambda req: HttpResponse("ok"))

            # Extract version from overridden base path
            request = RequestFactory().get("/svc/v2/things/")
            request.version = None
            version = _extract_version(request)
            assert version == 2

            # Check lifecycle with extracted version
            response = middleware(request)
            assert response.status_code == 410


def test_lifecycle_headers_are_applied_when_api_is_mounted_under_prefix(monkeypatch):
    """Nested URL includes still receive lifecycle headers before DRF dispatch."""

    monkeypatch.setitem(
        settings.API_VERSION_LIFECYCLE,
        2,
        {"status": "deprecated", "deprecated_at": DEPRECATED_AT, "sunset": FUTURE},
    )
    request = RequestFactory().get("/prefix/api/v2/users/")
    middleware = LifecycleMiddleware(lambda req: HttpResponse("ok"))

    response = middleware(request)

    assert response.status_code == 200
    assert response["Deprecation"] == "@1735689600"
    assert "Sunset" in response


@pytest.mark.parametrize(
    ("field", "value", "expected_header", "log_message"),
    [
        (
            "deprecated_at",
            "0001-01-01T00:00:00+23:59",
            "Deprecation",
            "Invalid deprecation date",
        ),
        (
            "sunset",
            "9999-12-31T23:59:59-23:59",
            "Sunset",
            "Invalid sunset date",
        ),
    ],
)
def test_timezone_normalization_overflow_is_ignored(
    monkeypatch, caplog, field, value, expected_header, log_message
):
    """Valid ISO offsets can overflow when normalized at datetime boundaries."""
    lifecycle = {
        "status": "deprecated",
        "deprecated_at": DEPRECATED_AT,
        "sunset": FUTURE,
    }
    lifecycle[field] = value
    monkeypatch.setitem(settings.API_VERSION_LIFECYCLE, 2, lifecycle)

    middleware = LifecycleMiddleware(lambda req: HttpResponse("ok"))
    response = middleware(_request("2"))

    assert response.status_code == 200
    assert expected_header not in response
    assert log_message in caplog.text


def test_structured_field_date_floors_fractional_pre_epoch_seconds():
    from django_api_versioning.lifecycle import _to_structured_field_date

    pre_epoch = datetime(1969, 12, 31, 23, 59, 59, 500000, tzinfo=timezone.utc)
    post_epoch = datetime(1970, 1, 1, 0, 0, 0, 500000, tzinfo=timezone.utc)

    assert _to_structured_field_date(pre_epoch) == "@-1"
    assert _to_structured_field_date(post_epoch) == "@0"


def test_http_date_uses_locale_independent_gmt_format():
    value = datetime(2031, 1, 1, 3, 0, tzinfo=timezone(timedelta(hours=3)))

    assert _to_http_date(value) == "Wed, 01 Jan 2031 00:00:00 GMT"


def test_package_owned_route_version_overrides_negotiation_and_request_version():
    from django.urls import resolve

    from django_api_versioning import UrlRegistry, endpoint
    from django_api_versioning.lifecycle import _extract_version

    custom = UrlRegistry()

    @endpoint("users/", versions=[2], registry=custom)
    def users(request):
        return HttpResponse("ok")

    request = RequestFactory().get("/api/v2/users/")
    request.resolver_match = resolve(
        "/api/v2/users/", urlconf=tuple(custom.urlpatterns)
    )
    request._django_api_version_negotiated = True
    request.api_version = 3
    request.version = "5"

    assert _extract_version(request) == 2


def test_package_owned_unversioned_route_blocks_parent_and_request_fallbacks():
    from django.urls import include, path, resolve

    from django_api_versioning import UrlRegistry, endpoint
    from django_api_versioning.lifecycle import _extract_version

    custom = UrlRegistry()

    @endpoint("users/", registry=custom)
    def users(request):
        return HttpResponse("ok")

    urlconf = (
        path(
            "api/v2/",
            include((tuple(custom.urlpatterns), "custom"), namespace="custom"),
        ),
    )
    request = RequestFactory().get("/api/v2/users/")
    request.resolver_match = resolve("/api/v2/users/", urlconf=urlconf)
    request.version = "5"
    request._django_api_version_negotiated = True
    request.api_version = 3

    assert _extract_version(request) is None


def test_external_matched_route_uses_negotiated_then_route_then_legacy_version():
    from django.urls import path, resolve

    from django_api_versioning.lifecycle import _extract_version

    def external_view(request):
        return HttpResponse("external")

    urlconf = (path("api/v3/external/", external_view),)
    request = RequestFactory().get("/api/v3/external/")
    request.resolver_match = resolve("/api/v3/external/", urlconf=urlconf)
    request.version = "5"

    # A resolved external route's explicit version in its route string wins
    # over the generic DRF/application request.version fallback.
    assert _extract_version(request) == 3

    # Middleware-selected negotiation has stronger provenance than the
    # external route string.
    request._django_api_version_negotiated = True
    request.api_version = 4
    assert _extract_version(request) == 4


def test_unresolved_request_prefers_marked_negotiation_over_legacy_version():
    from django_api_versioning.lifecycle import _extract_version

    request = RequestFactory().get("/api/v2/missing/")
    request.version = "3"
    request._django_api_version_negotiated = True
    request.api_version = 4

    assert _extract_version(request) == 4


def test_external_route_without_api_version_retains_request_version_fallback():
    from django.urls import path, resolve

    from django_api_versioning.lifecycle import _extract_version

    def external_view(request):
        return HttpResponse("external")

    urlconf = (path("documents/", external_view),)
    request = RequestFactory().get("/documents/")
    request.resolver_match = resolve("/documents/", urlconf=urlconf)
    request.version = 5

    assert _extract_version(request) == 5


def test_invalid_negotiated_version_is_ignored_without_raising():
    from django_api_versioning.lifecycle import _extract_version

    request = RequestFactory().get("/api/v2/missing/")
    request._django_api_version_negotiated = True
    request.api_version = True
    request.requested_api_version = 2.5
    request.version = "3"

    assert _extract_version(request) == 3


def test_path_negotiation_and_lifecycle_share_exact_route_version():
    from django.test import override_settings
    from django.urls import resolve

    from django_api_versioning import UrlRegistry, endpoint
    from django_api_versioning.negotiation import VersionNegotiationMiddleware

    custom = UrlRegistry()

    @endpoint("users/", versions=[2], registry=custom)
    def users(request):
        return HttpResponse("view")

    def downstream(request):
        # Simulate a later DRF/application version assignment. The exact
        # package-owned route must remain authoritative for lifecycle policy.
        request.version = "3"
        request.resolver_match = resolve(
            request.path_info, urlconf=tuple(custom.urlpatterns)
        )
        return HttpResponse("ok")

    request = RequestFactory().get("/api/v2/users/")
    with override_settings(
        API_VERSIONING_SCHEME="path",
        API_BASE_PATH="api/v{version}/",
        API_MIN_VERSION=1,
        API_MAX_VERSION=3,
        API_VERSION_LIFECYCLE={
            2: {
                "status": "deprecated",
                "deprecated_at": "2025-01-01T00:00:00Z",
            }
        },
    ):
        response = VersionNegotiationMiddleware(LifecycleMiddleware(downstream))(
            request
        )

    assert request._django_api_version_negotiated is True
    assert request.version == "3"
    assert response["Deprecation"] == "@1735689600"


def test_lifecycle_exception_skips_response_processing():
    from django.test import override_settings
    from django.urls import resolve

    from django_api_versioning import UrlRegistry, endpoint

    custom = UrlRegistry()

    @endpoint("users/", versions=[2], registry=custom)
    def users(request):
        return HttpResponse("ok")

    request = RequestFactory().get("/api/v2/users/")
    request.resolver_match = resolve(
        "/api/v2/users/", urlconf=tuple(custom.urlpatterns)
    )
    response_processing = []

    def fail(_request):
        raise RuntimeError("downstream view failed")

    middleware = LifecycleMiddleware(fail)
    original_process_response = middleware.process_response

    def observe_response(current_request, response):
        response_processing.append(True)
        return original_process_response(current_request, response)

    middleware.process_response = observe_response

    with override_settings(
        API_VERSION_LIFECYCLE={
            2: {
                "status": "deprecated",
                "deprecated_at": "2025-01-01T00:00:00Z",
            }
        }
    ):
        assert middleware.process_view(request, fail, [], {}) is None
        with pytest.raises(RuntimeError, match="downstream view failed"):
            middleware(request)

    assert request._django_api_version_lifecycle_state[0] == 2
    assert response_processing == []


@pytest.mark.parametrize(
    ("request_path", "expected_version"),
    [
        ("/documents/missing/", None),
        ("/api/v2/missing/", 2),
        ("/api/v2/api/v3/missing/", None),
        ("/api/v2/api/v2/missing/", 2),
    ],
)
def test_unresolved_path_fallback_requires_one_distinct_version(
    request_path, expected_version
):
    from django_api_versioning.lifecycle import _extract_version

    request = RequestFactory().get(request_path)

    assert _extract_version(request) == expected_version


def test_invalid_generic_request_version_falls_back_to_unambiguous_path():
    from django_api_versioning.lifecycle import _extract_version

    request = RequestFactory().get("/api/v2/missing/")
    request.version = True

    assert _extract_version(request) == 2

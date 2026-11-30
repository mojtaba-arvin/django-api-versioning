"""Pure version declaration expansion shared by routing adapters.

Validation and diagnostics intentionally remain in the public adapters.
This module maps valid declarations and explicit bounds to concrete
(route_version, source_version) pairs, plus values skipped below minimum.
"""

from collections.abc import Sequence

Version = int | None
VersionDeclaration = tuple[Version, Version]


def expand_version_declarations(
    version: int | None,
    versions: Sequence[int] | None,
    min_version: int,
    max_version: int,
) -> tuple[list[VersionDeclaration], list[int]]:
    """Expand a validated declaration into concrete routes and skipped values.

    A single starting version inherits forward through max_version. Explicit
    versions are concrete declarations; omitting both keeps the route unversioned.
    """
    if version is not None:
        if version < min_version:
            return [], [version]
        declarations = [
            (concrete, version) for concrete in range(version, max_version + 1)
        ]
        return declarations, []

    if versions is not None:
        skipped = [declared for declared in versions if declared < min_version]
        declarations = [
            (declared, declared) for declared in versions if declared >= min_version
        ]
        return declarations, skipped

    return [(None, None)], []

import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from ...contract_manifest import build_api_contract_manifest
from ...registry import registry
from ...testing import _load_root_urlconf


class Command(BaseCommand):
    help = (
        "Export a deterministic JSON manifest of registered API routes and lifecycle."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--output",
            help="Write the manifest to this file instead of stdout.",
        )
        parser.add_argument(
            "--allow-empty",
            action="store_true",
            help="Allow export when the registry contains no route or lifecycle data.",
        )
        parser.add_argument(
            "--overwrite",
            action="store_true",
            help="Allow replacing an existing --output file. Never updates a baseline implicitly.",
        )

    def handle(self, *args, **options):
        output = options.get("output")
        overwrite = options.get("overwrite")
        if overwrite and not output:
            raise CommandError("--overwrite requires --output.")

        try:
            _load_root_urlconf()
        except Exception as exc:
            raise CommandError(
                f"Could not load the project's root URLconf: {exc}"
            ) from exc

        snapshot = registry.current_snapshot
        if (
            not snapshot.routes
            and not snapshot.lifecycle
            and not snapshot.removal_boundaries
            and not options.get("allow_empty")
        ):
            raise CommandError(
                "No API endpoints are registered. Ensure the root URLconf imports "
                "the modules containing @endpoint declarations, or pass --allow-empty "
                "to explicitly export an empty manifest."
            )

        manifest = build_api_contract_manifest(registry)
        serialized = (
            json.dumps(
                manifest,
                ensure_ascii=False,
                indent=2,
                sort_keys=True,
            )
            + "\n"
        )

        if not output:
            self.stdout.write(serialized, ending="")
            return

        path = Path(output).expanduser()
        if path.exists() and not overwrite:
            raise CommandError(
                f"Output file {str(path)!r} already exists. Pass --overwrite "
                "to replace it explicitly; reviewed baselines are never updated "
                "implicitly."
            )
        if path.exists() and not path.is_file():
            raise CommandError(f"Output path is not a regular file: {path}")

        try:
            path.write_text(serialized, encoding="utf-8")
        except OSError as exc:
            raise CommandError(
                f"Could not write API manifest to {path}: {exc}"
            ) from exc

        self.stdout.write(f"API contract manifest written to {path}")

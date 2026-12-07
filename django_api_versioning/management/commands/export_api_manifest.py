import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from ...contract_manifest import build_api_contract_manifest
from ...registry import registry
from ...testing import _load_root_urlconf


class Command(BaseCommand):
    help = "Export the registered API routing and lifecycle contract as JSON."

    def add_arguments(self, parser):
        parser.add_argument(
            "--output",
            help="Write the manifest to this file instead of standard output.",
        )
        parser.add_argument(
            "--allow-empty",
            action="store_true",
            help="Allow export when the loaded URLconf has no registered contract data.",
        )

    def handle(self, *args, **options):
        # Importing the root URLconf executes the application's endpoint and
        # VersionedRouter declarations before the immutable snapshot is read.
        _load_root_urlconf()
        manifest = build_api_contract_manifest(registry)
        has_contract_data = any(
            manifest[key] for key in ("routes", "lifecycle", "removal_boundaries")
        )
        if not has_contract_data and not options.get("allow_empty"):
            raise CommandError(
                "No API contract data registered. Check that ROOT_URLCONF imports "
                "the modules containing @endpoint and VersionedRouter declarations. "
                "Use --allow-empty only when an empty manifest is intentional."
            )

        rendered = (
            json.dumps(
                manifest,
                ensure_ascii=False,
                indent=2,
                sort_keys=True,
            )
            + "\n"
        )

        output = options.get("output")
        if output:
            try:
                Path(output).write_text(rendered, encoding="utf-8")
            except OSError as exc:
                raise CommandError(
                    f"Could not write API contract manifest to {output!r}: {exc}"
                ) from exc
            self.stdout.write(f"API contract manifest written to {output}")
            return

        self.stdout.write(rendered, ending="")

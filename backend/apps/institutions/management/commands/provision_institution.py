from django.core.management.base import BaseCommand, CommandError

from apps.institutions.provisioning import (
    ProvisioningInputError,
    load_dataset,
    provision,
)


class Command(BaseCommand):
    help = (
        "Validate and provision one institution hierarchy. Runs as a dry-run "
        "unless --confirm is supplied."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--file",
            required=True,
            help="UTF-8 JSON file containing the institution structure.",
        )
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument(
            "--dry-run",
            action="store_true",
            help="Validate and report changes, then roll the transaction back (default).",
        )
        mode.add_argument(
            "--confirm",
            action="store_true",
            help="Apply the provisioning plan. Required for writes in every environment.",
        )

    def handle(self, *args, **options):
        try:
            dataset, source_hash = load_dataset(options["file"])
        except (OSError, ProvisioningInputError) as error:
            raise CommandError(str(error)) from error

        confirm = options["confirm"]
        mode = "APPLY" if confirm else "DRY RUN"
        self.stdout.write(f"{mode}: institution {dataset['institution']['name']}")
        self.stdout.write(f"Source SHA-256: {source_hash}")

        try:
            institution, counts = provision(dataset, source_hash, confirm=confirm)
        except ProvisioningInputError as error:
            self.stderr.write("Provisioning rejected. No changes were committed.")
            self.stderr.write("Created: 0 | Reused: 0 | Updated: 0 | Rejected: 1")
            raise CommandError(str(error)) from error

        created = sum(value for key, value in counts.items() if key.startswith("created_"))
        reused = sum(value for key, value in counts.items() if key.startswith("reused_"))
        summary_verb = "Would create" if not confirm else "Created"
        self.stdout.write(f"Institution ID: {institution.pk}")
        for key in sorted(counts):
            label = key.replace("created_", "created ").replace("reused_", "reused ").replace("_", " ")
            self.stdout.write(f"  {label}: {counts[key]}")
        self.stdout.write(
            f"{summary_verb}: {created} | Reused: {reused} | Updated: 0 | Rejected: 0"
        )
        if confirm:
            self.stdout.write(
                self.style.SUCCESS(
                    f"Provisioning completed. Institution remains {institution.status}; "
                    "activate it separately through an authorized institution lifecycle operation."
                )
            )
        else:
            self.stdout.write(
                self.style.WARNING(
                    "Dry-run only: all database writes were rolled back. Review the report, "
                    "then repeat with --confirm to apply."
                )
            )

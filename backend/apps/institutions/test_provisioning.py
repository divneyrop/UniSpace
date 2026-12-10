import json
import tempfile
from pathlib import Path
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase, override_settings

from apps.accounts.models import User
from apps.bookings.models import Booking, MaintenanceRecord
from apps.institutions.models import (
    AuditEvent,
    Building,
    Campus,
    Institution,
    InstitutionInvitation,
    InstitutionMembership,
)
from apps.institutions.provisioning import (
    ProvisioningInputError,
    load_dataset,
    parse_dataset,
    provision,
)
from apps.notifications.models import Notification
from apps.resources.models import Resource, ResourceFeature, ResourceFeatureLink, ResourceType


def valid_dataset():
    return {
        "schema_version": 1,
        "institution": {
            "name": "Sample Technical University",
            "email": "operations@sample.example",
            "phone": "+254700000000",
            "max_booking_duration_minutes": 180,
            "max_advance_booking_days": 45,
        },
        "campuses": [
            {
                "key": "main",
                "name": "Main Campus",
                "location": "Nairobi",
                "timezone": "Africa/Nairobi",
                "max_booking_duration_minutes": 120,
                "buildings": [
                    {
                        "key": "library",
                        "name": "Library",
                        "description": "Central library building",
                        "resources": [
                            {
                                "key": "study-room-1",
                                "name": "Study Room 1",
                                "resource_type_key": "meeting-room",
                                "description": "Small group study room",
                                "capacity": 8,
                                "feature_keys": ["whiteboard"],
                            }
                        ],
                    }
                ],
            }
        ],
        "resource_types": [
            {"key": "meeting-room", "name": "Meeting Room", "description": "A bookable meeting room"}
        ],
        "resource_features": [
            {"key": "whiteboard", "name": "Whiteboard", "description": "Wall-mounted whiteboard"}
        ],
    }


class ProvisionInstitutionTests(TestCase):
    def setUp(self):
        self.dataset = valid_dataset()

    def run_dataset(self, *, confirm=True, dataset=None):
        source = json.dumps(dataset or self.dataset).encode("utf-8")
        return provision(parse_dataset(json.loads(source)), "a" * 64, confirm=confirm)

    def write_dataset(self, dataset=None):
        handle = tempfile.NamedTemporaryFile(mode="w", suffix=".json", encoding="utf-8", delete=False)
        self.addCleanup(Path(handle.name).unlink, missing_ok=True)
        json.dump(dataset or self.dataset, handle)
        handle.close()
        return handle.name

    def test_provisions_hierarchy_pending_and_without_identity_or_operational_rows(self):
        institution, counts = self.run_dataset()

        self.assertEqual(institution.status, Institution.Status.PENDING)
        campus = Campus.objects.get(institution=institution)
        building = Building.objects.get(campus=campus)
        resource = Resource.objects.get(building=building)
        resource_type = ResourceType.objects.get(institution=institution)
        feature = ResourceFeature.objects.get(institution=institution)
        self.assertEqual(campus.timezone, "Africa/Nairobi")
        self.assertEqual(campus.max_booking_duration_minutes, 120)
        self.assertEqual(institution.max_advance_booking_days, 45)
        self.assertEqual(resource.resource_type, resource_type)
        self.assertEqual(list(resource.features.all()), [feature])
        self.assertEqual(resource_type.institution, institution)
        self.assertEqual(feature.institution, institution)
        self.assertEqual(counts["created_institution"], 1)
        self.assertEqual(counts["created_campus"], 1)
        self.assertEqual(counts["created_building"], 1)
        self.assertEqual(counts["created_resourcetype"], 1)
        self.assertEqual(counts["created_resourcefeature"], 1)
        self.assertEqual(counts["created_resource"], 1)
        self.assertEqual(User.objects.count(), 0)
        self.assertEqual(InstitutionMembership.objects.count(), 0)
        self.assertEqual(InstitutionInvitation.objects.count(), 0)
        self.assertEqual(Booking.objects.count(), 0)
        self.assertEqual(MaintenanceRecord.objects.count(), 0)
        self.assertEqual(Notification.objects.count(), 0)
        self.assertTrue(AuditEvent.objects.filter(action="institution.provisioned", institution=institution).exists())

    def test_codes_remain_optional_and_names_are_scoped_natural_keys(self):
        self.assertNotIn("code", self.dataset["campuses"][0])
        institution, _ = self.run_dataset()
        self.assertEqual(Campus.objects.get(institution=institution).code, "")
        self.assertEqual(Building.objects.get(campus__institution=institution).code, "")

    def test_dry_run_rolls_back_all_hierarchy_and_audit_writes(self):
        output = tempfile.SpooledTemporaryFile(mode="w+", encoding="utf-8")
        call_command("provision_institution", "--file", self.write_dataset(), "--dry-run", stdout=output)
        output.seek(0)
        report = output.read()

        self.assertIn("Would create: 7", report)
        self.assertIn("Updated: 0 | Rejected: 0", report)
        self.assertEqual(Institution.objects.count(), 0)
        self.assertEqual(Campus.objects.count(), 0)
        self.assertEqual(Building.objects.count(), 0)
        self.assertEqual(ResourceType.objects.count(), 0)
        self.assertEqual(ResourceFeature.objects.count(), 0)
        self.assertEqual(Resource.objects.count(), 0)
        self.assertEqual(AuditEvent.objects.count(), 0)

    def test_default_mode_is_dry_run(self):
        call_command("provision_institution", "--file", self.write_dataset(), stdout=tempfile.SpooledTemporaryFile(mode="w+", encoding="utf-8"))
        self.assertFalse(Institution.objects.exists())

    def test_repeated_input_reuses_records_without_changing_lifecycle(self):
        institution, _ = self.run_dataset()
        institution.status = Institution.Status.ACTIVE
        institution.save(update_fields=["status"])

        reused_institution, counts = self.run_dataset()

        self.assertEqual(reused_institution.pk, institution.pk)
        self.assertEqual(reused_institution.status, Institution.Status.ACTIVE)
        self.assertEqual(Institution.objects.count(), 1)
        self.assertEqual(Campus.objects.count(), 1)
        self.assertEqual(Building.objects.count(), 1)
        self.assertEqual(Resource.objects.count(), 1)
        self.assertEqual(counts["reused_institution"], 1)
        self.assertEqual(counts["reused_campus"], 1)
        self.assertEqual(counts["reused_building"], 1)
        self.assertEqual(counts["reused_resource"], 1)

    def test_supplied_drift_is_rejected_without_overwriting_operator_values(self):
        institution, _ = self.run_dataset()
        campus = Campus.objects.get(institution=institution)
        campus.location = "Operator-edited location"
        campus.save(update_fields=["location"])
        self.dataset["campuses"][0]["location"] = "Nairobi"

        with self.assertRaisesRegex(ProvisioningInputError, "location.*No values were changed"):
            self.run_dataset()

        campus.refresh_from_db()
        self.assertEqual(campus.location, "Operator-edited location")
        self.assertEqual(Campus.objects.count(), 1)

    def test_missing_timezone_is_rejected_before_any_writes(self):
        del self.dataset["campuses"][0]["timezone"]
        with self.assertRaisesRegex(ProvisioningInputError, "campuses\\[0\\].*timezone"):
            parse_dataset(self.dataset)
        self.assertFalse(Institution.objects.exists())

    def test_invalid_timezone_and_booking_caps_are_rejected(self):
        self.dataset["campuses"][0]["timezone"] = "Mars/Olympus"
        with self.assertRaisesRegex(ProvisioningInputError, "valid IANA timezone"):
            parse_dataset(self.dataset)

        self.dataset = valid_dataset()
        self.dataset["institution"]["max_booking_duration_minutes"] = 241
        with self.assertRaisesRegex(ProvisioningInputError, "max_booking_duration_minutes.*between 1 and 240"):
            parse_dataset(self.dataset)

    def test_duplicate_keys_natural_names_and_unknown_relationships_are_rejected(self):
        self.dataset["resource_features"].append({"key": "other", "name": "whiteboard"})
        with self.assertRaisesRegex(ProvisioningInputError, "case-insensitive name"):
            parse_dataset(self.dataset)

        self.dataset = valid_dataset()
        self.dataset["campuses"][0]["buildings"][0]["resources"][0]["resource_type_key"] = "foreign-type"
        with self.assertRaisesRegex(ProvisioningInputError, "Unknown resource type key"):
            parse_dataset(self.dataset)

    def test_cross_institution_ids_and_managed_fields_are_not_accepted(self):
        self.dataset["campuses"][0]["buildings"][0]["resources"][0]["resource_type_id"] = "foreign-uuid"
        with self.assertRaisesRegex(ProvisioningInputError, "Unknown field"):
            parse_dataset(self.dataset)

    def test_production_settings_still_require_explicit_confirm_for_writes(self):
        path = self.write_dataset()
        output = tempfile.SpooledTemporaryFile(mode="w+", encoding="utf-8")
        with override_settings(DEBUG=False):
            call_command("provision_institution", "--file", path, stdout=output)
        self.assertFalse(Institution.objects.exists())

    def test_confirmed_command_creates_audited_inactive_institution(self):
        call_command("provision_institution", "--file", self.write_dataset(), "--confirm", stdout=tempfile.SpooledTemporaryFile(mode="w+", encoding="utf-8"))
        institution = Institution.objects.get(name="Sample Technical University")
        self.assertEqual(institution.status, Institution.Status.PENDING)
        self.assertEqual(AuditEvent.objects.filter(institution=institution, action="institution.provisioned").count(), 1)

    def test_failure_after_parent_creation_rolls_back_entire_hierarchy(self):
        with patch.object(ResourceFeatureLink, "full_clean", side_effect=ValidationError({"feature": "forced failure"})):
            with self.assertRaisesRegex(ProvisioningInputError, "forced failure"):
                self.run_dataset()

        self.assertFalse(Institution.objects.exists())
        self.assertFalse(Campus.objects.exists())
        self.assertFalse(Building.objects.exists())
        self.assertFalse(ResourceType.objects.exists())
        self.assertFalse(ResourceFeature.objects.exists())
        self.assertFalse(Resource.objects.exists())
        self.assertFalse(AuditEvent.objects.exists())

    def test_command_file_loader_reports_malformed_json(self):
        path = self.write_dataset()
        Path(path).write_text("{broken", encoding="utf-8")
        with self.assertRaisesRegex(ProvisioningInputError, "file:1:2"):
            load_dataset(path)

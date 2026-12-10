"""Validated, additive institution provisioning for operator supplied JSON."""

import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, connection, transaction

from apps.resources.models import (
    Resource,
    ResourceFeature,
    ResourceFeatureLink,
    ResourceType,
)

from .audit import record_audit_event
from .booking_policies import (
    PLATFORM_MAX_ADVANCE_BOOKING_DAYS,
    PLATFORM_MAX_BOOKING_DURATION_MINUTES,
)
from .models import Building, Campus, Institution

KEY_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
MAX_INPUT_BYTES = 2 * 1024 * 1024


class ProvisioningInputError(ValueError):
    """The provisioning document is invalid or conflicts with existing data."""


def _identity(value):
    return " ".join(value.casefold().split())


def _fail(path, message):
    raise ProvisioningInputError(f"{path}: {message}")


def _object(value, path, required, optional):
    if not isinstance(value, dict):
        _fail(path, "Expected an object.")
    missing = set(required) - value.keys()
    unknown = value.keys() - set(required) - set(optional)
    if missing:
        _fail(path, f"Missing required field(s): {', '.join(sorted(missing))}.")
    if unknown:
        field = sorted(unknown)[0]
        _fail(f"{path}.{field}", "Unknown field.")
    return value


def _text(value, path, *, required=True, maximum=255):
    if not isinstance(value, str):
        _fail(path, "Expected a string.")
    result = value.strip()
    if required and not result:
        _fail(path, "Must not be blank.")
    if len(result) > maximum:
        _fail(path, f"Must be no longer than {maximum} characters.")
    return result


def _key(value, path):
    value = _text(value, path, maximum=64)
    if not KEY_PATTERN.fullmatch(value):
        _fail(path, "Use lowercase letters, numbers, hyphens, or underscores; start with a letter or number.")
    return value


def _array(value, path, *, minimum=0):
    if not isinstance(value, list):
        _fail(path, "Expected an array.")
    if len(value) < minimum:
        _fail(path, f"Must contain at least {minimum} item(s).")
    return value


def _policy(value, path, maximum):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        _fail(path, "Expected a whole number or null to inherit the parent limit.")
    if not 1 <= value <= maximum:
        _fail(path, f"Must be between 1 and {maximum}.")
    return value


def _unique(items, get_key, path, description):
    seen = set()
    for index, item in enumerate(items):
        key = get_key(item)
        if key in seen:
            _fail(f"{path}[{index}]", f"Duplicate {description}: {key!r}.")
        seen.add(key)


def _unique_optional_code_names(items, path):
    for index, item in enumerate(items):
        if item.get("code"):
            continue
        same_name = [other for other in items if _identity(other["name"]) == _identity(item["name"])]
        if len(same_name) > 1:
            _fail(f"{path}[{index}].name", "Name is ambiguous when code is omitted; provide distinct codes or names.")


def _parse_named_catalog(items, path, *, active=False):
    result = []
    allowed = {"key", "name", "description"}
    if active:
        allowed.add("is_active")
    for index, raw in enumerate(_array(items, path)):
        item_path = f"{path}[{index}]"
        item = _object(raw, item_path, {"key", "name"}, allowed - {"key", "name"})
        parsed = {
            "key": _key(item["key"], f"{item_path}.key"),
            "name": _text(item["name"], f"{item_path}.name", maximum=100),
            "provided": set(item),
        }
        if "description" in item:
            parsed["description"] = _text(item["description"], f"{item_path}.description", required=False)
        if active:
            if "is_active" in item and not isinstance(item["is_active"], bool):
                _fail(f"{item_path}.is_active", "Expected true or false.")
            parsed["is_active"] = item.get("is_active", True)
        result.append(parsed)
    _unique(result, lambda item: item["key"], path, "key")
    _unique(result, lambda item: _identity(item["name"]), path, "case-insensitive name")
    return result


def parse_dataset(value):
    """Validate the complete document and relationships before any writes."""
    root = _object(
        value,
        "dataset",
        {"schema_version", "institution", "campuses", "resource_types", "resource_features"},
        set(),
    )
    if isinstance(root["schema_version"], bool) or not isinstance(root["schema_version"], int) or root["schema_version"] != 1:
        _fail("schema_version", "Only version 1 is supported.")

    raw_institution = _object(
        root["institution"],
        "institution",
        {"name"},
        {"email", "phone", "max_booking_duration_minutes", "max_advance_booking_days"},
    )
    institution = {
        "name": _text(raw_institution["name"], "institution.name"),
        "provided": set(raw_institution),
    }
    if "email" in raw_institution:
        email = _text(raw_institution["email"], "institution.email", required=False, maximum=254)
        if email:
            try:
                validate_email(email)
            except ValidationError as error:
                _fail("institution.email", "; ".join(error.messages))
        institution["email"] = email
    if "phone" in raw_institution:
        institution["phone"] = _text(raw_institution["phone"], "institution.phone", required=False, maximum=32)
    for field, maximum in (
        ("max_booking_duration_minutes", PLATFORM_MAX_BOOKING_DURATION_MINUTES),
        ("max_advance_booking_days", PLATFORM_MAX_ADVANCE_BOOKING_DAYS),
    ):
        if field in raw_institution:
            institution[field] = _policy(raw_institution[field], f"institution.{field}", maximum)

    resource_types = _parse_named_catalog(root["resource_types"], "resource_types")
    features = _parse_named_catalog(root["resource_features"], "resource_features")
    type_keys = {item["key"] for item in resource_types}
    feature_keys = {item["key"] for item in features}

    campuses = []
    for campus_index, raw_campus in enumerate(_array(root["campuses"], "campuses", minimum=1)):
        campus_path = f"campuses[{campus_index}]"
        campus = _object(
            raw_campus,
            campus_path,
            {"key", "name", "timezone", "buildings"},
            {"code", "location", "max_booking_duration_minutes", "max_advance_booking_days"},
        )
        campus_item = {
            "key": _key(campus["key"], f"{campus_path}.key"),
            "name": _text(campus["name"], f"{campus_path}.name"),
            "timezone": _text(campus["timezone"], f"{campus_path}.timezone", maximum=64),
            "provided": set(campus),
            "buildings": [],
        }
        try:
            ZoneInfo(campus_item["timezone"])
        except (ValueError, ZoneInfoNotFoundError) as error:
            _fail(f"{campus_path}.timezone", "Enter a valid IANA timezone identifier.")
        if "code" in campus:
            campus_item["code"] = _text(campus["code"], f"{campus_path}.code", required=False, maximum=32)
        if "location" in campus:
            campus_item["location"] = _text(campus["location"], f"{campus_path}.location", required=False)
        for field, maximum in (
            ("max_booking_duration_minutes", PLATFORM_MAX_BOOKING_DURATION_MINUTES),
            ("max_advance_booking_days", PLATFORM_MAX_ADVANCE_BOOKING_DAYS),
        ):
            if field in campus:
                campus_item[field] = _policy(campus[field], f"{campus_path}.{field}", maximum)

        buildings = []
        for building_index, raw_building in enumerate(_array(campus["buildings"], f"{campus_path}.buildings")):
            building_path = f"{campus_path}.buildings[{building_index}]"
            building = _object(
                raw_building,
                building_path,
                {"key", "name", "resources"},
                {"code", "description"},
            )
            building_item = {
                "key": _key(building["key"], f"{building_path}.key"),
                "name": _text(building["name"], f"{building_path}.name"),
                "provided": set(building),
                "resources": [],
            }
            if "code" in building:
                building_item["code"] = _text(building["code"], f"{building_path}.code", required=False, maximum=32)
            if "description" in building:
                building_item["description"] = _text(building["description"], f"{building_path}.description", required=False)

            resources = []
            for resource_index, raw_resource in enumerate(_array(building["resources"], f"{building_path}.resources")):
                resource_path = f"{building_path}.resources[{resource_index}]"
                resource = _object(
                    raw_resource,
                    resource_path,
                    {"key", "name", "resource_type_key", "feature_keys"},
                    {"description", "capacity"},
                )
                resource_type_key = _key(resource["resource_type_key"], f"{resource_path}.resource_type_key")
                if resource_type_key not in type_keys:
                    _fail(f"{resource_path}.resource_type_key", f"Unknown resource type key {resource_type_key!r}.")
                feature_values = _array(resource["feature_keys"], f"{resource_path}.feature_keys")
                feature_values = [_key(key, f"{resource_path}.feature_keys[{i}]") for i, key in enumerate(feature_values)]
                if len(set(feature_values)) != len(feature_values):
                    _fail(f"{resource_path}.feature_keys", "Feature keys must not repeat.")
                unknown = set(feature_values) - feature_keys
                if unknown:
                    _fail(f"{resource_path}.feature_keys", f"Unknown feature key(s): {', '.join(sorted(unknown))}.")
                resource_item = {
                    "key": _key(resource["key"], f"{resource_path}.key"),
                    "name": _text(resource["name"], f"{resource_path}.name"),
                    "resource_type_key": resource_type_key,
                    "feature_keys": feature_values,
                    "provided": set(resource),
                }
                if "description" in resource:
                    resource_item["description"] = _text(resource["description"], f"{resource_path}.description", required=False)
                if "capacity" in resource:
                    capacity = resource["capacity"]
                    if capacity is not None and (isinstance(capacity, bool) or not isinstance(capacity, int) or capacity < 0):
                        _fail(f"{resource_path}.capacity", "Expected a non-negative whole number or null.")
                    resource_item["capacity"] = capacity
                resources.append(resource_item)
            _unique(resources, lambda item: item["key"], f"{building_path}.resources", "key")
            _unique(resources, lambda item: _identity(item["name"]), f"{building_path}.resources", "case-insensitive name")
            building_item["resources"] = resources
            buildings.append(building_item)
        _unique(buildings, lambda item: item["key"], f"{campus_path}.buildings", "key")
        _unique(buildings, lambda item: _natural_key(item.get("code"), item["name"]), f"{campus_path}.buildings", "natural key")
        _unique_optional_code_names(buildings, f"{campus_path}.buildings")
        campus_item["buildings"] = buildings
        campuses.append(campus_item)
    _unique(campuses, lambda item: item["key"], "campuses", "key")
    _unique(campuses, lambda item: _natural_key(item.get("code"), item["name"]), "campuses", "natural key")
    _unique_optional_code_names(campuses, "campuses")

    return {
        "institution": institution,
        "campuses": campuses,
        "resource_types": resource_types,
        "resource_features": features,
    }


def _natural_key(code, name):
    return ("code", code.casefold()) if code else ("name", _identity(name))


def load_dataset(path):
    path = Path(path)
    try:
        raw = path.read_bytes()
        if len(raw) > MAX_INPUT_BYTES:
            _fail("file", f"Input exceeds the {MAX_INPUT_BYTES}-byte limit.")
        if not raw:
            _fail("file", "Input file is empty.")
        value = json.loads(raw.decode("utf-8"))
    except FileNotFoundError as error:
        raise ProvisioningInputError(f"file: Not found: {path}") from error
    except UnicodeDecodeError as error:
        raise ProvisioningInputError("file: Must be UTF-8 encoded JSON.") from error
    except json.JSONDecodeError as error:
        raise ProvisioningInputError(f"file:{error.lineno}:{error.colno}: {error.msg}.") from error
    return parse_dataset(value), hashlib.sha256(raw).hexdigest()


def _model_error(path, error):
    if hasattr(error, "message_dict"):
        detail = "; ".join(
            f"{field}: {', '.join(messages)}"
            for field, messages in error.message_dict.items()
        )
    else:
        detail = "; ".join(error.messages)
    _fail(path, detail)


class Provisioner:
    """Apply additive-only input while refusing operator-managed drift."""

    def __init__(self, dataset, source_hash):
        self.dataset = dataset
        self.source_hash = source_hash
        self.counts = Counter()

    def _lock_tenant_key(self):
        if connection.vendor == "postgresql":
            canonical = _identity(self.dataset["institution"]["name"])
            lock_key = int.from_bytes(hashlib.sha256(canonical.encode("utf-8")).digest()[:8], "big", signed=True)
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_xact_lock(%s)", [lock_key])

    def _find(self, model, queryset, *, name, path, code=None, code_field="code"):
        items = list(queryset.select_for_update())
        name_matches = [item for item in items if _identity(item.name) == _identity(name)]
        if code:
            code_matches = [item for item in items if getattr(item, code_field, None) and getattr(item, code_field).casefold() == code.casefold()]
            if len(code_matches) > 1:
                _fail(path, f"Multiple existing {model.__name__} records use code {code!r}.")
            if code_matches:
                return code_matches[0]
            # A same-name record without a different supplied code is a likely
            # attempt to assign a new code to an existing object. Refuse to
            # silently create a second object or mutate the first.
            unkeyed_name_matches = [item for item in name_matches if not getattr(item, code_field, "")]
            if unkeyed_name_matches:
                _fail(path, f"Existing {model.__name__} {name!r} has no code; supplied code {code!r} would change its natural key.")
            return None
        if len(name_matches) > 1:
            _fail(path, f"Name {name!r} is ambiguous; supply a stable code to identify it.")
        return name_matches[0] if name_matches else None

    @staticmethod
    def _compare(instance, desired, provided, fields, path, *, related=None):
        differences = []
        for field in fields:
            if field not in provided:
                continue
            expected = desired[field]
            if field == "name":
                actual = getattr(instance, field)
                matches = _identity(actual) == _identity(expected)
            elif field in {"resource_type_key", "feature_keys"}:
                matches = related[field]
            else:
                actual = getattr(instance, field)
                matches = actual == expected
            if not matches:
                differences.append(field)
        if differences:
            _fail(path, "Existing record differs in supplied field(s): " + ", ".join(differences) + ". No values were changed.")

    def _ensure(self, model, queryset, *, name, path, values, provided, compare_fields, code=None, code_field="code"):
        instance = self._find(model, queryset, name=name, path=path, code=code, code_field=code_field)
        if instance is not None:
            self._compare(instance, values, provided, compare_fields, path)
            self.counts[f"reused_{model.__name__.lower()}"] += 1
            return instance
        instance = model(**values)
        try:
            instance.full_clean()
            instance.save()
        except ValidationError as error:
            _model_error(path, error)
        except IntegrityError as error:
            _fail(path, f"Database uniqueness or integrity conflict: {error}.")
        self.counts[f"created_{model.__name__.lower()}"] += 1
        return instance

    def run(self):
        self._lock_tenant_key()
        institution_data = self.dataset["institution"]
        institutions = list(Institution.objects.select_for_update())
        same_name = [item for item in institutions if _identity(item.name) == _identity(institution_data["name"])]
        if len(same_name) > 1:
            _fail("institution.name", "This name matches multiple existing institutions; resolve the ambiguity before provisioning.")
        institution = same_name[0] if same_name else None
        institution_fields = ["name", "email", "phone", "max_booking_duration_minutes", "max_advance_booking_days"]
        if institution is None:
            initial = {
                "name": institution_data["name"],
                "status": Institution.Status.PENDING,
                "email": institution_data.get("email", ""),
                "phone": institution_data.get("phone", ""),
                "max_booking_duration_minutes": institution_data.get("max_booking_duration_minutes"),
                "max_advance_booking_days": institution_data.get("max_advance_booking_days"),
            }
            institution = self._ensure(
                Institution,
                Institution.objects.none(),
                name=institution_data["name"],
                path="institution",
                values=initial,
                provided=set(initial),
                compare_fields=institution_fields,
            )
        else:
            for field in institution_fields:
                if field not in institution_data["provided"]:
                    continue
                if getattr(institution, field) != institution_data.get(field):
                    _fail("institution", f"Existing institution differs in supplied field {field!r}. No values were changed.")
            self.counts["reused_institution"] += 1

        building_by_key = {}
        for campus_data in self.dataset["campuses"]:
            campus_path = f"campuses[{campus_data['key']}]"
            campus_values = {
                "institution": institution,
                "name": campus_data["name"],
                "code": campus_data.get("code", ""),
                "location": campus_data.get("location", ""),
                "timezone": campus_data["timezone"],
                "max_booking_duration_minutes": campus_data.get("max_booking_duration_minutes"),
                "max_advance_booking_days": campus_data.get("max_advance_booking_days"),
            }
            campus = self._ensure(
                Campus,
                Campus.objects.filter(institution=institution),
                name=campus_data["name"],
                path=campus_path,
                values=campus_values,
                provided=campus_data["provided"],
                compare_fields=["name", "code", "location", "timezone", "max_booking_duration_minutes", "max_advance_booking_days"],
                code=campus_data.get("code"),
            )

            for building_data in campus_data["buildings"]:
                building_path = f"{campus_path}.buildings[{building_data['key']}]"
                building_values = {
                    "campus": campus,
                    "name": building_data["name"],
                    "code": building_data.get("code", ""),
                    "description": building_data.get("description", ""),
                }
                building = self._ensure(
                    Building,
                    Building.objects.filter(campus=campus),
                    name=building_data["name"],
                    path=building_path,
                    values=building_values,
                    provided=building_data["provided"],
                    compare_fields=["name", "code", "description"],
                    code=building_data.get("code"),
                )
                building_by_key[(campus_data["key"], building_data["key"])] = building

        type_by_key = {}
        for item in self.dataset["resource_types"]:
            path = f"resource_types[{item['key']}]"
            values = {
                "institution": institution,
                "name": item["name"],
                "description": item.get("description", ""),
                "is_active": item.get("is_active", True),
            }
            records = list(ResourceType.objects.filter(institution=institution).select_for_update())
            same_name = [record for record in records if _identity(record.name) == _identity(item["name"])]
            if len(same_name) > 1:
                _fail(path, f"Multiple institution resource types match {item['name']!r}.")
            record = same_name[0] if same_name else None
            if record:
                self._compare(record, item, item["provided"], ["name", "description", "is_active"], path)
                self.counts["reused_resourcetype"] += 1
            else:
                record = ResourceType(**values)
                try:
                    record.full_clean()
                    record.save()
                except ValidationError as error:
                    _model_error(path, error)
                self.counts["created_resourcetype"] += 1
            type_by_key[item["key"]] = record

        feature_by_key = {}
        for item in self.dataset["resource_features"]:
            path = f"resource_features[{item['key']}]"
            values = {"institution": institution, "name": item["name"], "description": item.get("description", "")}
            records = list(ResourceFeature.objects.filter(institution=institution).select_for_update())
            same_name = [record for record in records if _identity(record.name) == _identity(item["name"])]
            if len(same_name) > 1:
                _fail(path, f"Multiple institution features match {item['name']!r}.")
            record = same_name[0] if same_name else None
            if record:
                self._compare(record, item, item["provided"], ["name", "description"], path)
                self.counts["reused_resourcefeature"] += 1
            else:
                record = ResourceFeature(**values)
                try:
                    record.full_clean()
                    record.save()
                except ValidationError as error:
                    _model_error(path, error)
                self.counts["created_resourcefeature"] += 1
            feature_by_key[item["key"]] = record

        for campus_data in self.dataset["campuses"]:
            for building_data in campus_data["buildings"]:
                building = building_by_key[(campus_data["key"], building_data["key"])]
                for resource_data in building_data["resources"]:
                    resource_path = f"campuses[{campus_data['key']}].buildings[{building_data['key']}].resources[{resource_data['key']}]"
                    resource_type = type_by_key[resource_data["resource_type_key"]]
                    feature_records = [feature_by_key[key] for key in resource_data["feature_keys"]]
                    resource_values = {
                        "building": building,
                        "resource_type": resource_type,
                        "name": resource_data["name"],
                        "description": resource_data.get("description", ""),
                        "capacity": resource_data.get("capacity"),
                    }
                    existing_resources = list(Resource.objects.filter(building=building).select_related("resource_type").prefetch_related("features").select_for_update())
                    name_matches = [record for record in existing_resources if _identity(record.name) == _identity(resource_data["name"])]
                    if len(name_matches) > 1:
                        _fail(resource_path, "Resource name is ambiguous within this building.")
                    resource = name_matches[0] if name_matches else None
                    if resource:
                        supplied = resource_data["provided"] | {"resource_type_key", "feature_keys"}
                        related = {
                            "resource_type_key": resource.resource_type_id == resource_type.id,
                            "feature_keys": set(resource.features.values_list("id", flat=True)) == {item.id for item in feature_records},
                        }
                        self._compare(resource, resource_data, supplied, ["name", "description", "capacity", "resource_type_key", "feature_keys"], resource_path, related=related)
                        self.counts["reused_resource"] += 1
                    else:
                        resource = Resource(**resource_values)
                        try:
                            resource.full_clean()
                            resource.save()
                            for feature in feature_records:
                                link = ResourceFeatureLink(resource=resource, feature=feature)
                                link.full_clean()
                                link.save()
                        except ValidationError as error:
                            _model_error(resource_path, error)
                        self.counts["created_resource"] += 1
                        self.counts["created_resourcefeaturelink"] += len(feature_records)

        return institution


def provision(dataset, source_hash, *, confirm):
    """Run the hierarchy in one transaction; dry-run writes are rolled back."""
    provisioner = Provisioner(dataset, source_hash)
    try:
        with transaction.atomic():
            institution = provisioner.run()
            if confirm:
                record_audit_event(
                    actor_user=None,
                    institution=institution,
                    action="institution.provisioned",
                    object_type="institution",
                    object_id=institution.pk,
                    metadata={
                        "source_sha256": source_hash,
                        "created": {key.removeprefix("created_"): value for key, value in provisioner.counts.items() if key.startswith("created_")},
                        "reused": {key.removeprefix("reused_"): value for key, value in provisioner.counts.items() if key.startswith("reused_")},
                        "updated": {},
                    },
                )
            else:
                transaction.set_rollback(True)
    except (ValidationError, IntegrityError) as error:
        raise ProvisioningInputError(f"Database validation failed; transaction rolled back: {error}") from error
    return institution, provisioner.counts

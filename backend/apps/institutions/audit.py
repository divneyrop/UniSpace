from .models import AuditEvent


def record_audit_event(
    *,
    actor_user,
    institution,
    action,
    object_type,
    object_id,
    metadata=None,
):
    return AuditEvent.objects.create(
        actor_user=actor_user,
        institution=institution,
        action=action,
        object_type=object_type,
        object_id=object_id,
        metadata=metadata or {},
    )

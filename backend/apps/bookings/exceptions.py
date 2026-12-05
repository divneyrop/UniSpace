class BookingDomainError(Exception):
    code = 'booking_error'

    def __init__(self, detail):
        self.detail = detail
        super().__init__(str(detail))


class BookingValidationError(BookingDomainError):
    code = 'invalid_booking'


class BookingPermissionDenied(BookingDomainError):
    code = 'booking_permission_denied'


class BookingNotFound(BookingDomainError):
    code = 'booking_not_found'


class BookingStateError(BookingDomainError):
    code = 'invalid_booking_state'


class BookingConflict(BookingDomainError):
    code = 'booking_conflict'


class MaintenanceDomainError(Exception):
    code = 'maintenance_error'

    def __init__(self, detail):
        self.detail = detail
        super().__init__(str(detail))


class MaintenanceValidationError(MaintenanceDomainError):
    code = 'invalid_maintenance'


class MaintenanceCampusTimezoneError(MaintenanceValidationError):
    code = 'campus_timezone_not_configured'


class MaintenancePermissionDenied(MaintenanceDomainError):
    code = 'maintenance_permission_denied'


class MaintenanceNotFound(MaintenanceDomainError):
    code = 'maintenance_not_found'


class MaintenanceStateError(MaintenanceDomainError):
    code = 'invalid_maintenance_state'


class MaintenanceConflict(MaintenanceDomainError):
    code = 'maintenance_conflict'


class MaintenanceBookingConflict(MaintenanceConflict):
    code = 'maintenance_booking_conflict'

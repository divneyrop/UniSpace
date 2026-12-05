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

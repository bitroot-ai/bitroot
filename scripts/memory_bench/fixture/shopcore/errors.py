class AppError(Exception):
    status = 400
    code = "bad_request"


class NotFound(AppError):
    status = 404
    code = "not_found"


class InvalidOrder(AppError):
    code = "invalid_order"


class PaymentFailed(AppError):
    status = 402
    code = "payment_failed"

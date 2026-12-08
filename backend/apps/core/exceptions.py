from django.db.models.deletion import ProtectedError, RestrictedError
from rest_framework.exceptions import APIException
from rest_framework.views import exception_handler


class Conflict(APIException):
    status_code = 409
    default_code = "conflict"


def api_exception_handler(exc, context):
    if isinstance(exc, (ProtectedError, RestrictedError)):
        exc = Conflict("Запись используется в других данных CRM и не может быть удалена.", code="record_in_use")
    response = exception_handler(exc, context)
    if response is None:
        return None

    detail = response.data
    if isinstance(detail, dict) and "detail" in detail:
        message = str(detail["detail"])
        code = getattr(detail["detail"], "code", "error")
        errors = None
    else:
        message = "The request could not be processed."
        code = "validation_error" if response.status_code == 400 else "error"
        errors = detail

    response.data = {
        "success": False,
        "error": {"code": code, "message": message, "details": errors},
    }
    return response

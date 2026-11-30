"""Every error leaves the API as {"error": {"code": ..., "message": ...}} (SPEC section 7)."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from kinsenas.engine import NegativeNetPay
from kinsenas.rates import NoRateTable


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status, self.code, self.message = status, code, message


def _body(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status)


def _field_errors(exc: RequestValidationError) -> str:
    parts = []
    for e in exc.errors():
        where = ".".join(str(x) for x in e["loc"] if x != "body")
        msg = e["msg"].removeprefix("Value error, ")
        parts.append(f"{where}: {msg}" if where else msg)
    return "; ".join(parts)


STATUS_CODES = {401: "unauthorized", 403: "forbidden", 404: "not_found", 405: "method_not_allowed"}


def install(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def api_error(_: Request, exc: ApiError):
        return _body(exc.status, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, exc: RequestValidationError):
        return _body(422, "invalid_input", _field_errors(exc))

    @app.exception_handler(NoRateTable)
    async def no_table(_: Request, exc: NoRateTable):
        return _body(422, "no_rate_table", str(exc))

    @app.exception_handler(NegativeNetPay)
    async def negative(_: Request, exc: NegativeNetPay):
        return _body(422, "negative_net_pay", str(exc))

    @app.exception_handler(HTTPException)
    async def http(_: Request, exc: HTTPException):
        code = STATUS_CODES.get(exc.status_code, "error")
        return _body(exc.status_code, code, str(exc.detail))

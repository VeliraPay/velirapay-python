"""The errors this library raises, all of them a VeliraPayError."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ._http import ApiResponse


class VeliraPayError(Exception):
    """The base of every error this library raises."""

    message: str
    """What went wrong."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class ApiError(VeliraPayError):
    """Raised when the API answers with an error."""

    status: int
    """The HTTP status the API answered with."""

    body: dict[str, Any]
    """The decoded JSON body of the response, or an empty dict when it had none."""

    response: ApiResponse
    """The response itself."""

    def __init__(self, message: str, response: ApiResponse) -> None:
        super().__init__(message)
        self.response = response
        self.status = response.status
        self.body = response.decode() or {}

    def __reduce__(self) -> tuple[Any, ...]:
        return type(self), (self.message, self.response)

    @staticmethod
    def from_response(response: ApiResponse, *, idempotency_key: str | None = None) -> ApiError:
        """Create the matching error, keeping the request key on conflicts, rate limits and server errors."""
        message = (response.decode() or {}).get("message")
        text = (
            message
            if isinstance(message, str) and message != ""
            else f"The VeliraPay API answered with HTTP {response.status}."
        )

        match response.status:
            case 401:
                return AuthenticationError(text, response)
            case 403:
                return PermissionDeniedError(text, response)
            case 404:
                return NotFoundError(text, response)
            case 409:
                return ConflictError(text, response, idempotency_key)
            case 422:
                return ValidationError(text, response)
            case 429:
                return RateLimitError(text, response, idempotency_key)
            case status if status >= 500:
                return ServerError(text, response, idempotency_key)
            case _:
                return InvalidRequestError(text, response)

    def header(self, name: str) -> str | None:
        """The value of a response header."""
        return self.response.header(name)

    def retry_after(self) -> int | None:
        """How many seconds the API asked to wait before trying again, or None when it did not say."""
        return self.response.retry_after()


class AuthenticationError(ApiError):
    """The API key is missing, revoked or unknown (401)."""


class PermissionDeniedError(ApiError):
    """The API key may not do what was asked (403)."""


class NotFoundError(ApiError):
    """The object does not exist for this account and mode (404)."""


class _ApiErrorWithKey(ApiError):
    """An API error that keeps the key of a write whose outcome may be unknown."""

    idempotency_key: str | None
    """The Idempotency-Key the request was sent with, given or made up by the library, or None when it carried none."""

    def __init__(self, message: str, response: ApiResponse, idempotency_key: str | None = None) -> None:
        super().__init__(message, response)
        self.idempotency_key = idempotency_key

    def __reduce__(self) -> tuple[Any, ...]:
        return type(self), (self.message, self.response, self.idempotency_key)


class ConflictError(_ApiErrorWithKey):
    """The object's state does not allow the action, or an idempotency key was reused for a different request or is held by one still being processed (409).

    It is also how the API answers a request repeating the idempotency key of one that succeeded but whose answer is
    not kept: one that carried a secret, which is shown once (creating an API key or a webhook endpoint, or rotating a
    signing secret), or one that changed an API key or a member's role, since who may do so is decided on every request.
    was_replayed() tells such an answer from the other conflicts.
    """

    def was_replayed(self) -> bool:
        """Whether an earlier request with the same idempotency key succeeded and its answer was not kept.

        What to do depends on the call. After api_keys.create(), webhook_endpoints.create() or rotate_secret(), the
        key or webhook endpoint exists, or the secret was rotated, but the secret is lost: list the keys or endpoints,
        revoke or rotate, and try again under a new idempotency key. After api_keys.update() or members.update(), the
        change was made, since who may make it is decided on every request: read the key or member again with list(),
        rather than revoking the key or repeating the change. api_keys.revoke() and members.remove() take such an
        answer as done and return as usual.
        """
        return self.response.was_replayed()


class ValidationError(ApiError):
    """The request failed validation (422)."""

    def errors(self) -> dict[str, list[str]]:
        """The validation messages keyed by field, such as "amount" or "items.0.quantity"."""
        given = self.body.get("errors")

        if isinstance(given, list):
            given = {str(index): messages for index, messages in enumerate(given)}

        if not isinstance(given, dict):
            return {}

        return {
            str(field): [
                message
                for message in (messages if isinstance(messages, list) else [messages])
                if isinstance(message, str)
            ]
            for field, messages in given.items()
        }

    def first_error(self, field: str) -> str | None:
        """The first validation message for a field."""
        messages = self.errors().get(field, [])

        return messages[0] if messages else None


class RateLimitError(_ApiErrorWithKey):
    """Too many requests were made, or a limit such as emailing an invoice again was reached (429)."""


class ServerError(_ApiErrorWithKey):
    """The API failed to handle the request (5xx)."""


class InvalidRequestError(ApiError):
    """The request was malformed (400 and other client errors), or was answered with a redirect, which is not followed."""


class UnexpectedResponseError(ApiError):
    """The API answered with something this library cannot read."""

    @property
    def idempotency_key(self) -> str | None:
        """The request key to reuse if the API already completed the write."""
        return self.response.idempotency_key


class ApiConnectionError(VeliraPayError):
    """The API could not be reached, or its answer not read, after any retries."""

    idempotency_key: str | None
    """The Idempotency-Key the request was sent with, under which repeating it is safe: given or made up by the library, or None for a read, or with retries off and no key given."""

    def __init__(self, message: str, idempotency_key: str | None = None) -> None:
        super().__init__(message)
        self.idempotency_key = idempotency_key


class SignatureVerificationError(VeliraPayError):
    """A webhook delivery's signature is missing, invalid or too old."""


class InvalidArgumentError(VeliraPayError, ValueError):
    """The library was given something it cannot use."""

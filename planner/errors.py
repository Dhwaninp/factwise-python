"""Domain exceptions. The HTTP layer maps each one to a status code."""


class PlannerError(Exception):
    status = 400


class ValidationError(PlannerError):
    """Malformed or constraint-violating input."""
    status = 400


class NotFoundError(PlannerError):
    status = 404


class ConflictError(PlannerError):
    """Uniqueness or state conflict (duplicate name, closing a board with open tasks...)."""
    status = 409

from pydantic import BaseModel, StringConstraints, field_validator, ConfigDict
from typing import Annotated
from agent.core import EMAIL


class AskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
    email: Annotated[str, StringConstraints(strip_whitespace=True, max_length=254)] | None = None

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str | None) -> str | None:
        if v is not None and not EMAIL.fullmatch(v):
            raise ValueError("invalid email")
        return v


class AskResponse(BaseModel):
    answer: str
    request_id: str
    version: str
    steps: int
    tokens: int
    seconds: float
    limited: bool

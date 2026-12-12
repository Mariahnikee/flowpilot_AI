from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, StringConstraints

# PostgreSQL text cannot hold NUL, so reject it here instead of failing in the database.
_NO_NUL = r"^[^\x00]*$"


class RequestModel(BaseModel):
    """Unknown fields are an error, so a typo or an attempt to set `role` is not ignored."""

    model_config = ConfigDict(extra="forbid")


class ResponseModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


Email = Annotated[EmailStr, AfterValidator(str.lower)]


def text_field(max_length: int, min_length: int = 1) -> StringConstraints:
    return StringConstraints(
        strip_whitespace=True, min_length=min_length, max_length=max_length, pattern=_NO_NUL
    )


Name = Annotated[str, text_field(120)]
Subject = Annotated[str, text_field(200)]
Phone = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\+?[0-9 ()./-]{6,31}$")]

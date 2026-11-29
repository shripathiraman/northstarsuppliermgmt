from pydantic import BaseModel, ConfigDict, Field


class AppModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True)


class RequestModel(AppModel):
    model_config = ConfigDict(extra="forbid")


class PageResponse[T](AppModel):
    items: list[T]
    page: int = Field(ge=1)
    size: int = Field(ge=1, le=100)
    total: int = Field(ge=0)

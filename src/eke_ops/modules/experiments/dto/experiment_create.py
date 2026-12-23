from pydantic import BaseModel, ConfigDict, Field

from .configuration_create import ConfigurationCreate


class ExperimentCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=200)
    dataset_id: str = Field(min_length=1, max_length=200)
    configurations: list[ConfigurationCreate] = Field(min_length=1, max_length=10)

from pydantic import Field

from .credentials import Credentials


class Registration(Credentials):
    display_name: str = Field(min_length=1, max_length=60)

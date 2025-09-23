from pydantic import BaseModel, Field


class UserLoginSchema(BaseModel):
    username: str = Field(min_length=2, max_length=50)
    password: str = Field(min_length=6, max_length=128)



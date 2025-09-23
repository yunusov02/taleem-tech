import uuid
from pydantic import BaseModel



class Token(BaseModel):
    access_token: str
    token_type: str


class TokenData(BaseModel):
    username: str | None = None
    centre_id: uuid.UUID | None = None




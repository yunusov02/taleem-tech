from datetime import datetime

from sqlmodel import SQLModel, Field, select


class SoftDelete(SQLModel):
    created_at: datetime = Field(
        default_factory=datetime.now,
        nullable=False
    )
    updated_at: datetime | None = Field(
        default=None,
        nullable=True
    )
    deleted_at: datetime | None = Field(
        default=None,
        nullable=True
    )

    @property
    def is_deleted(self) -> bool:
        return self.deleted_at is not None
    

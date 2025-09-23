from datetime import datetime

from sqlalchemy.sql import Select
from sqlmodel import select, or_
from .basemodel import SoftDelete

from apps.dependencies import CommonParametersDependency


def custom_select(
    model: SoftDelete,
    commons: CommonParametersDependency | None,
    *extra_filters
) -> Select:
    
    statement = select(model).where(model.deleted_at.is_(None), *extra_filters)

    if commons:
        
        if commons.q:
            condition = []

            if hasattr(model, "name"):
                condition.append(model.name.ilike(f"%{commons.q}%"))
            if hasattr(model, "first_name"):
                condition.append(model.first_name.ilike(f"%{commons.q}%"))
            if hasattr(model, "last_name"):
                condition.append(model.last_name.ilike(f"%{commons.q}%"))

            if condition:
                statement = statement.where(or_(*condition))

        statement = statement.offset(commons.skip).limit(commons.limit)

    return statement.order_by(model.created_at.desc())


def custom_delete(model: SoftDelete):
    model.deleted_at = datetime.now()

def custom_update(model: SoftDelete):
    model.updated_at = datetime.now()

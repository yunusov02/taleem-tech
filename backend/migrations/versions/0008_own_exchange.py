"""our own telephone exchange

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-17 22:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel

# revision identifiers, used by Alembic.
revision: str = '0008'
down_revision: Union[str, Sequence[str], None] = '0007'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('phone_line', sa.Column('service', sa.Enum('onlinepbx', 'own', name='phone_service', native_enum=False, create_constraint=True, length=32), server_default='onlinepbx', nullable=False))
    op.add_column('phone_line', sa.Column('login', sqlmodel.sql.sqltypes.AutoString(length=100), nullable=True))
    op.add_column('phone_line', sa.Column('phone_number', sqlmodel.sql.sqltypes.AutoString(length=20), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    # A number at our own exchange means nothing to the older code.
    op.execute("DELETE FROM phone_line WHERE service = 'own'")
    op.drop_column('phone_line', 'phone_number')
    op.drop_column('phone_line', 'login')
    op.drop_column('phone_line', 'service')

"""add attendance distance metrics

Revision ID: 337022cee804
Revises: ce62d3548a29
Create Date: 2026-12-05 15:09:50.073941

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '337022cee804'
down_revision: Union[str, Sequence[str], None] = 'ce62d3548a29'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# Menambahkan kolom nullable untuk jarak wajah dan jarak masuk/pulang.
def upgrade() -> None:
    op.add_column('attendance_logs', sa.Column('jarak_wajah', sa.Float(), nullable=True))
    op.add_column('attendances', sa.Column('jarak_masuk', sa.Float(), nullable=True))
    op.add_column('attendances', sa.Column('jarak_pulang', sa.Float(), nullable=True))


# Menghapus kolom metrik baru saat revisi dibatalkan.
def downgrade() -> None:
    op.drop_column('attendances', 'jarak_pulang')
    op.drop_column('attendances', 'jarak_masuk')
    op.drop_column('attendance_logs', 'jarak_wajah')

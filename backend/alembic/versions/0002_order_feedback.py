"""Add order_feedback table for customer ratings, safety accuracy, and reviews.

Revision ID: 0002_order_feedback
Revises: 0001_initial_schema
Create Date: 2026-12-27
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002_order_feedback"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "order_feedback",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("order_id", sa.String(36), sa.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "restaurant_id", sa.String(16), sa.ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("rating", sa.Integer(), nullable=False),
        sa.Column("food_rating", sa.Integer(), nullable=True),
        sa.Column("delivery_rating", sa.Integer(), nullable=True),
        sa.Column("safety_accurate", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("tags", sa.JSON(), nullable=False),
        sa.Column("comment", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("order_id", name="uq_order_feedback_order_id"),
    )
    op.create_index("ix_order_feedback_order_id", "order_feedback", ["order_id"], unique=True)
    op.create_index("ix_order_feedback_user_id", "order_feedback", ["user_id"])
    op.create_index("ix_order_feedback_restaurant_id", "order_feedback", ["restaurant_id"])


def downgrade() -> None:
    op.drop_table("order_feedback")

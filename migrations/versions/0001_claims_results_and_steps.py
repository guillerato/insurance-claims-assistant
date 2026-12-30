"""Claims, triage results and triage steps."""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "claims",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("raw_claim", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_claims"),
    )
    op.create_table(
        "triage_results",
        sa.Column("claim_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("verdict", sa.Text(), nullable=False),
        sa.Column("decided_by", sa.Text()),
        sa.Column("cited_clauses", sa.JSON(), nullable=False),
        sa.Column("justification", sa.Text()),
        sa.Column("review_reason", sa.Text()),
        sa.Column("facts", sa.JSON()),
        sa.Column("deductible_eur", sa.Numeric()),
        sa.Column("cost_usd", sa.Numeric()),
        sa.PrimaryKeyConstraint("claim_id", name="pk_triage_results"),
        sa.ForeignKeyConstraint(
            ["claim_id"], ["claims.id"], name="fk_triage_results_claim_id", ondelete="CASCADE"
        ),
    )
    op.create_table(
        "triage_steps",
        sa.Column("claim_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("node", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("detail", sa.Text()),
        sa.Column("usage", sa.JSON()),
        sa.Column("cost_usd", sa.Numeric()),
        sa.PrimaryKeyConstraint("claim_id", "position", name="pk_triage_steps"),
        sa.ForeignKeyConstraint(
            ["claim_id"], ["claims.id"], name="fk_triage_steps_claim_id", ondelete="CASCADE"
        ),
    )


def downgrade() -> None:
    op.drop_table("triage_steps")
    op.drop_table("triage_results")
    op.drop_table("claims")

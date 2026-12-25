from alembic import op
import sqlalchemy as sa

revision = '0004'
down_revision = '0003'
branch_labels = depends_on = None


def upgrade():
    op.add_column('users', sa.Column('level', sa.String(), nullable=False, server_default=''))
    op.add_column('interaction_events', sa.Column('source', sa.String(), nullable=False, server_default='live'))
    with op.batch_alter_table('resources') as batch:
        batch.add_column(sa.Column('youtube_id', sa.String(), nullable=True))
        batch.add_column(sa.Column('position', sa.Integer(), nullable=False, server_default='0'))
        batch.create_unique_constraint('uq_resources_course_youtube', ['course_id', 'youtube_id'])


def downgrade():
    raise RuntimeError('Downgrade destructif non pris en charge')

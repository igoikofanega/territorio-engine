"""la ficha del municipio se materializa como documento JSONB

`/municipio/{cod}` ejecutaba 19 consultas contra 17 tablas para devolver 4.631 bytes: una
lectura por clave escrita como consulta relacional. Esta tabla guarda el resultado ya
ensamblado, uno por municipio.

La forma —clave más documento— es deliberada: es la que se traduce a un ítem de DynamoDB
sin rediseñar nada cuando la plataforma salga a AWS (ver docs/despliegue-aws.md).

Sin índice GIN: solo hay búsquedas por clave primaria. Un índice sobre el JSONB costaría
escritura diaria para consultas que nadie hace.

Sin clave ajena a `dim_municipio`, por dos motivos. Ninguna de las 33 migraciones
anteriores declara una, y `municipio_aire`, `riesgo_municipio` o `similar_municipio`
tienen exactamente la misma relación con la tabla maestra. Y sería activamente dañina: al
fusionarse dos municipios, el cargador de `dim_municipio` borraría la fila y la clave
ajena se lo impediría mientras existiese su ficha. La invariante «ninguna ficha huérfana»
la mantienen el DELETE de `load_fichas` y la comprobación `ficha_completa`.

Revision ID: 0034
Revises: 0033
Create Date: 2026-09-23
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0034"
down_revision = "0033"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ficha_municipio",
        sa.Column("cod_municipio", sa.String(5), primary_key=True),
        sa.Column("doc", postgresql.JSONB(), nullable=False),
        sa.Column(
            "generado_en",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )


def downgrade() -> None:
    op.drop_table("ficha_municipio")

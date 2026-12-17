"""Tabela do cache no banco (CACHES em config/settings/base.py).

Guarda os contadores do limite de tentativas, compartilhados entre os
workers. ``createcachetable`` só cria o que falta e ignora caches que não
são de banco (os testes usam memória).
"""

from django.core.management import call_command
from django.db import migrations


def criar_tabela(apps, schema_editor):
    call_command("createcachetable", database=schema_editor.connection.alias, verbosity=0)


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0006_equipes_convite_senha"),
    ]

    operations = [
        migrations.RunPython(criar_tabela, migrations.RunPython.noop),
    ]

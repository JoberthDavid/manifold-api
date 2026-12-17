import uuid

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("auth", "0012_alter_user_first_name_max_length"),
        ("security", "0007_servicecredential_token_prefix"),
    ]

    operations = [
        migrations.CreateModel(
            name="GroupTechnicalEndpoint",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "endpoint",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="authorized_groups",
                        to="security.technicalendpoint",
                    ),
                ),
                (
                    "group",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="technical_endpoints",
                        to="auth.group",
                    ),
                ),
            ],
            options={
                "verbose_name": "operação do grupo",
                "verbose_name_plural": "operações dos grupos",
                "ordering": ["group", "endpoint"],
                "constraints": [
                    models.UniqueConstraint(fields=("group", "endpoint"), name="uq_group_technical_endpoint")
                ],
            },
        ),
    ]

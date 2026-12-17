from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="EmailLog",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("recipient", models.CharField(db_index=True, max_length=254, verbose_name="destinatário")),
                ("subject", models.CharField(max_length=255, verbose_name="assunto")),
                (
                    "status",
                    models.CharField(
                        choices=[("SENT", "Enviado"), ("FAILED", "Falhou")], max_length=10, verbose_name="situação"
                    ),
                ),
                ("error", models.TextField(blank=True, verbose_name="erro")),
                ("provider", models.CharField(blank=True, max_length=40, verbose_name="provedor")),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True, verbose_name="enviado em")),
            ],
            options={
                "verbose_name": "e-mail enviado",
                "verbose_name_plural": "e-mails enviados",
                "ordering": ("-created_at",),
            },
        ),
    ]

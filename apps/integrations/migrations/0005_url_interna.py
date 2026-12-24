import apps.integrations.validators
from django.db import migrations, models


def service_url(max_length, verbose_name, **extra):
    return models.CharField(
        max_length=max_length,
        validators=[apps.integrations.validators.ServiceURLValidator()],
        verbose_name=verbose_name,
        **extra,
    )


class Migration(migrations.Migration):
    """URLs aceitam os nomes internos do Docker (http://budget-engine:8000)."""

    dependencies = [("integrations", "0004_ambiente")]

    operations = [
        migrations.AlterField(
            model_name="integration",
            name="base_url",
            field=service_url(
                500, "URL base",
                help_text="Público (https://budget.exemplo.com.br) ou interno do Docker (http://budget-engine:8000).",
            ),
        ),
        migrations.AlterField(model_name="environmentsettings", name="manifold_url", field=service_url(255, "manifold-api")),
        migrations.AlterField(model_name="environmentsettings", name="pricebook_url", field=service_url(255, "pricebook-engine")),
        migrations.AlterField(
            model_name="environmentsettings", name="composition_engine_url", field=service_url(255, "composition-engine")
        ),
        migrations.AlterField(model_name="environmentsettings", name="budget_engine_url", field=service_url(255, "budget-engine")),
    ]

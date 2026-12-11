from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("integrations", "0002_alter_integrationoperation_request_schema"),
    ]

    operations = [
        migrations.AlterField(
            model_name="integration",
            name="slug",
            field=models.SlugField(
                blank=True,
                help_text=(
                    "Parte da URL no Manifold: /api/integrations/<slug>/<operação>/. "
                    "Vazio, é gerado a partir do nome. Trocar o slug muda a URL das "
                    "operações: os endpoints técnicos e as autorizações acompanham, "
                    "mas quem chama (o código dos serviços) precisa usar o novo."
                ),
                max_length=200,
                unique=True,
                verbose_name="slug",
            ),
        ),
    ]

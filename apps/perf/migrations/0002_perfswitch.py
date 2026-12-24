from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("perf", "0001_initial")]

    operations = [
        migrations.CreateModel(
            name="PerfSwitch",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("enabled", models.BooleanField(default=False, verbose_name="ligada")),
                ("until", models.DateTimeField(blank=True, null=True, verbose_name="desliga sozinha em")),
                ("changed_by", models.CharField(blank=True, max_length=254, verbose_name="alterada por")),
                ("changed_at", models.DateTimeField(auto_now=True, verbose_name="alterada em")),
            ],
            options={
                "verbose_name": "chave da medição",
                "verbose_name_plural": "chave da medição",
                "db_table": "perf_switch",
            },
        ),
    ]

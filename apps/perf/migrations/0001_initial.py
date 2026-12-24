import uuid

from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="PerfSample",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True, verbose_name="medido em")),
                ("source", models.CharField(choices=[("USER", "Usuário"), ("BENCHMARK", "Benchmark")], default="USER", max_length=10, verbose_name="origem")),
                ("method", models.CharField(max_length=10, verbose_name="método")),
                ("path", models.CharField(max_length=255, verbose_name="caminho")),
                ("operation", models.CharField(db_index=True, max_length=160, verbose_name="operação")),
                ("status", models.PositiveSmallIntegerField(default=0, verbose_name="HTTP")),
                ("user_email", models.CharField(blank=True, max_length=254, verbose_name="usuário")),
                ("client_ms", models.FloatField(blank=True, null=True, verbose_name="visto no navegador")),
                ("total_ms", models.FloatField(default=0, verbose_name="total no manifold")),
                ("app_ms", models.FloatField(default=0, verbose_name="Python do manifold")),
                ("db_ms", models.FloatField(default=0, verbose_name="banco do manifold")),
                ("db_queries", models.PositiveIntegerField(default=0, verbose_name="consultas do manifold")),
                ("ext_ms", models.FloatField(default=0, verbose_name="chamadas aos motores")),
                ("ext_calls", models.PositiveIntegerField(default=0, verbose_name="nº de chamadas")),
                ("deep_db_ms", models.FloatField(default=0, verbose_name="banco (cadeia)")),
                ("deep_app_ms", models.FloatField(default=0, verbose_name="Python (cadeia)")),
                ("deep_net_ms", models.FloatField(default=0, verbose_name="rede interna (cadeia)")),
                ("deep_other_ms", models.FloatField(default=0, verbose_name="serviço sem medição")),
                ("deep_queries", models.PositiveIntegerField(default=0, verbose_name="consultas (cadeia)")),
            ],
            options={
                "verbose_name": "medição",
                "verbose_name_plural": "medições",
                "db_table": "perf_samples",
                "ordering": ("-created_at",),
            },
        ),
    ]

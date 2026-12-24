"""Medição de desempenho (plug and play).

Liga com PERF_ENABLED=True no .env. Desligada, só a tabela e o admin
existem; nenhuma requisição é medida. Para remover de vez: tirar
"apps.perf" do INSTALLED_APPS, a rota "api/perf/" do config/urls.py e
apagar esta pasta (a tabela perf_samples pode ser apagada no banco).
"""

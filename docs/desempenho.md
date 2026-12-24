# Medição de desempenho (plug and play)

Mede cada requisição em todos os serviços para achar o gargalo: **banco**,
**código Python** ou **rede** (latência). Desligada por padrão.

## Ligar e desligar

No admin do manifold › Desempenho › **Medições**: o quadro "Medição" no
topo tem o botão **Ligar** (por 1 h, 4 h, 24 h ou até desligar) e
**Desligar**. Vale na hora, sem reiniciar nada: o manifold marca as
chamadas que faz aos motores (cabeçalho `X-Perf: 1`) e eles medem só
essas. Passado o prazo escolhido, desliga sozinha.

Emergência: `PERF_ENABLED=True` no `.env` e `docker compose up -d` forçam
a medição ligada em todos os serviços (o botão então não desliga).

## O que é medido

Cada serviço (manifold, budget, pricebook, composition) mede, por
requisição: tempo total, tempo e número de consultas ao banco, chamadas
HTTP a outros serviços e o resto (Python). Vai no cabeçalho `Server-Timing`,
e cada serviço soma os números dos que chamou. O manifold guarda uma linha
por requisição da API; o eng-app completa a linha com o tempo que o usuário
esperou no navegador.

Partes do tempo, no resumo:

| Parte | O que é |
|---|---|
| Rede navegador ↔ manifold | internet, TLS, Caddy e fila do navegador (visto − total do manifold) |
| Python do manifold | autenticação, permissões, montagem da chamada |
| Banco do manifold | consultas do manifold |
| Python dos motores | código dos serviços chamados |
| Banco dos motores | consultas dos serviços chamados |
| Rede entre serviços | tempo da chamada − tempo que o serviço chamado disse que gastou |
| Serviço sem medição | chamada a um serviço com a medição desligada |

**Consultas** é o total de consultas ao banco na cadeia toda: um número
alto para uma tela simples indica consultas repetidas (N+1).

## Onde ver

- **Uso real:** use o eng-app normalmente com a medição ligada. Admin do
  manifold › Desempenho › Medições › **Resumo por operação** (filtros de
  período, origem e operação). A ordem é pelo tempo somado: em cima, onde
  otimizar rende mais.
- **Benchmark de todas as operações:** chama cada operação de leitura (GET)
  de cada serviço cadastrado no manifold, sem alterar dados:

  ```bash
  docker compose exec manifold-api python manage.py medir_desempenho \
    --param budget_id=3 --param project_id=1 --repeticoes 5
  ```

  Operações que pedem um parâmetro não informado são puladas e listadas no
  fim. Opções: `--servico budget-engine`, `--operacao orcamento`,
  `--usuario email`, `--nao-guardar`.
- **Resumo no terminal:**

  ```bash
  docker compose exec manifold-api python manage.py resumo_desempenho --dias 1
  ```

## Como ler

- **Rede navegador ↔ manifold** alta e o resto baixo: latência da
  internet/VPS, não código.
- **Rede entre serviços** alta: os motores chamam o manifold pelo endereço
  público (`https://manifold.<domínio>`), passando por Caddy e TLS; dá para
  trocar por endereço interno (`http://manifold-api:8000`).
- **Banco** alto com muitas consultas: consultas repetidas (N+1) ou falta
  de índice.
- **Python** alto: o código do serviço (cálculo, serialização).

Com chamadas paralelas, a divisão entre rede interna e serviços é
aproximada.

## Remover depois das conclusões

1. `PERF_ENABLED` fora do `.env` e do `deploy/vps/docker-compose.yml`.
2. manifold-api: apagar `apps/perf`, tirar `"apps.perf"` do
   `INSTALLED_APPS`, o bloco "Medição de desempenho" do
   `config/settings/base.py` e a rota `api/perf/` do `config/urls.py`; no
   banco, `DROP TABLE perf_samples, perf_switch`.
3. budget-engine e pricebook-engine: apagar `config/perf_timing.py` e o
   bloco no `config/settings.py`; composition-engine: `app/perf_timing.py`
   e o bloco no `app/main.py`.
4. eng-app: apagar `src/app/core/perf` e tirar `perfInterceptor` do
   `app.config.ts`.

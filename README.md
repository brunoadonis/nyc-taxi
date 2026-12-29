# NYC Taxi • Engenharia de dados

Pipeline local para analisar viagens de Yellow Taxi, Green Taxi, FHV e FHVHV com
dados públicos da [NYC TLC](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page).
O modelo diário permite comparar volume, duração, distância e valores por serviço e zona de embarque.

## [Abrir o dashboard interativo ↗](https://brunoadonis.github.io/nyc-taxi/)

**1.145.970.796 viagens** de janeiro de 2023 a setembro de 2026, em 45 meses com as quatro modalidades.

Explore a demanda por serviço, compare meses com o ano anterior e consulte as
zonas de embarque. Os filtros e a exportação em CSV funcionam no navegador,
sem login. A página exibe o intervalo coberto e a data da publicação dos dados.

A [versão pública](https://brunoadonis.github.io/nyc-taxi/) contém somente
estatísticas agregadas dos meses com as quatro modalidades disponíveis.
[Como os dados são publicados](docs/publicacao.md) · [Medidas DAX](relatorio/medidas.dax)

## Dashboard local

Após a primeira carga, execute na raiz do projeto:

```powershell
.\.venv\Scripts\python dashboard.py
```

O painel abre em [127.0.0.1:8765](http://127.0.0.1:8765/). No VS Code também é
possível usar **Terminal → Executar tarefa → NYC Taxi - Abrir dashboard**.
Encerre com Ctrl+C no terminal. Se a porta estiver ocupada, use `--porta 8766`.

O servidor Python usa DuckDB para consultar os quatro Parquets em `gold/powerbi`
e verifica os totais contra `gold/starSchema/controle.json`. O botão de atualização
consulta a última versão publicada. Mantenha a seleção padrão para acompanhar os
últimos 12 meses disponíveis ou escolha um intervalo específico. O CSV reúne as
zonas do recorte e respeita a busca ativa. Os dados ficam no computador local.

O [guia do relatório](relatorio/README.md) e as [medidas DAX](relatorio/medidas.dax)
também permitem montar uma versão no Power BI.

## Fluxo dos dados

| Etapa | Responsabilidade | Implementação |
|---|---|---|
| Bronze | Preservar os Parquets mensais por serviço | [Extração](extraction.py) |
| Silver | Uniformizar tipos e unidades e sinalizar inconsistências | [PySpark](camadas.py) |
| Gold | Consolidar viagens válidas por dia, serviço e origem | [Transformação](transformation.py) |
| Qualidade | Conciliar originais, rejeições e viagens válidas | [Validação](validar.py) |
| Consumo | Publicar a estrela em Delta, Parquet e PostgreSQL | [Modelo](starSchema.py) · [Carga](carga.py) |

## Primeira execução

Use Windows, PowerShell e Python 3.12. Execute os comandos na raiz do projeto.
O exemplo processa somente Green Taxi para verificar o fluxo com um volume pequeno.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python pipeline.py 2025-12 --tipos green
```

A primeira carga prepara o PostgreSQL local. Para um mês completo, omita o filtro
de serviço. Para verificar pendências após a primeira carga, execute
`.\.venv\Scripts\python atualizar.py --simular`. O modo incremental considera
meses encerrados desde janeiro de 2023. Confira o volume antes de retirar
`--simular`.

O [guia de operação](docs/operacao.md) detalha dependências, testes, atualização
incremental e recuperação de falhas. O agendamento do computador de origem não
acompanha o clone.

## Testes

```powershell
.\.venv\Scripts\python -m unittest discover -s tests -v
```

Os testes usam dados sintéticos e diretórios temporários. Os testes de transformação
iniciam o Spark local. Os dados de execução, o ambiente Python, o banco, os logs
e os backups permanecem fora do Git.

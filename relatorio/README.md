# Consumo no Power BI

Para montar o relatório, use uma única fonte de dados por vez. Se o relatório
já estiver publicado, os leitores precisam apenas de acesso a ele.

- **Parquet** — use os quatro arquivos de `gold/powerbi` gerados após a conclusão do pipeline.
- **PostgreSQL** — use as quatro tabelas do esquema `dw` no banco `taxi`, com uma conta de leitura. A instância de desenvolvimento atende apenas no computador local.

As medidas estão em [medidas.dax](medidas.dax). Os arquivos Delta, a Stage, a
auditoria e os dados físicos do banco ficam com o operador do pipeline.

## Relacionamentos

Use relacionamentos ativos de um para muitos, com filtro da dimensão para a fato.

| Dimensão | Fato |
|---|---|
| dData[idData] | fViagens[idData] |
| dServico[idServico] | fViagens[idServico] |
| dZona[idZona] | fViagens[idZona] |

Marque dData como calendário pela coluna data. Classifique nomeMes por mes e
nomeDia por diaSemana. Para validar a importação, compare a soma de viagens sem
filtros com origem.viagens em `gold/starSchema/controle.json`.

## Interpretação

Cada linha da fato agrega um dia, um serviço e uma zona de embarque. Some
viagens para contar corridas. O código de zona -1 indica origem sem código.
A média de distância usa apenas corridas com distância informada. O total dos
táxis e a tarifa-base de FHVHV têm conceitos diferentes e devem ser exibidos
separadamente. Um campo sem informação deve permanecer em branco.

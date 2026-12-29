# Operação do pipeline

Execute os comandos a partir da raiz do projeto.

## Execução no terminal PowerShell do VS Code

Abra a raiz do projeto. Selecione o interpretador .venv/Scripts/python.exe.
Para montar um ambiente novo com Python 3.12, execute apenas na primeira instalação:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
```

O código é Python. O Spark local usa o runtime Java do jdk4py na própria .venv.
O motor usa quatro núcleos locais e configura 9 GB de heap para o driver.
A ponte Arrow depende de APIs internas do PySpark 3.5.5. Teste antes de atualizar.
Em Windows, os avisos sobre winutils e bibliotecas nativas do Hadoop podem aparecer.
A escrita usa delta-rs via Python.

```powershell
# Perfil dos esquemas e volumes da Bronze
.\.venv\Scripts\python perfil.py

# Exemplo com a Stage já preenchida
.\.venv\Scripts\python transformation.py 2024-01
.\.venv\Scripts\python validar.py 2024-01

# Intervalo inclusivo e categorias específicas
.\.venv\Scripts\python transformation.py 2024-02 2024-03 --tipos yellow green
.\.venv\Scripts\python validar.py 2024-02 2024-03 --tipos yellow green

# Histórico completo disponível na Stage
.\.venv\Scripts\python transformation.py 2023-01 2025-12
.\.venv\Scripts\python validar.py 2023-01 2025-12
```

Para meses ausentes, use extraction.py com o mesmo período antes de transformar.

## Contratos das camadas

- **Bronze** em `stage/<tipo>/<AAAA>/<MM>`. Arquivos originais imutáveis para a transformação.
- **Silver** em `silver/viagens`. Uma linha por registro bruto, com colunas comuns e selecionadas de cada serviço. Mantém os horários locais sem fuso, converte milhas para km e calcula duração em segundos. A duração é a diferença dos relógios locais, sujeita a variação de horário de verão. Não há chave de corrida comum confiável para remover duplicatas automaticamente.
- **Qualidade** em `motivo_rejeicao`. Registra o primeiro problema encontrado, na ordem horário ausente, duração não positiva, embarque fora da competência e distância negativa ou não finita. Distância ausente é permitida. A revisão dos registros sinalizados pode ser feita filtrando esse campo não nulo. As regras são decisões analíticas revisáveis.
- **Gold** em `gold/diario`. Uma linha por tipo, competência, dia de embarque e zona de origem. Apenas registros sem rejeição entram nos indicadores. Some viagens para obter a quantidade de corridas. A duração média em minutos é a soma de duracao_total_seg dividida pela soma de viagens e por 60. Para a distância média use viagens_com_distancia como denominador.
- **Valores** em USD. total_taxi_usd é exclusivo de Yellow e Green. tarifa_base_app_usd é a tarifa-base FHVHV. Não some as duas métricas como faturamento. FHV não fornece esses valores. Nulos indicam ausência de informação. Valores negativos são preservados para análise de ajustes.
- **Auditoria** em `auditoria.jsonl`. Uma entrada por lote concluído, com totais, motivos e versões Delta. validar.py confere os arquivos ativos de ambas as tabelas independentemente do log.

## Reprocessamento

As tabelas Delta particionam por tipo e competência. Use um leitor Delta, pois
ler todos os Parquets recursivamente também pode incluir versões antigas.
Cada reexecução substitui a partição solicitada e preserva as demais. Execute
um processo por vez. Cada tabela tem seu próprio commit. Se houver falha entre
Silver e Gold, reexecute a categoria e o mês afetados e rode validar.py.
Os arquivos antigos podem continuar ocupando disco para manter o histórico.
Para cargas grandes, monitore memória e espaço livre. A execução local transfere
lotes Arrow pelo driver e foi dimensionada para processar um arquivo por vez.

Para rodar os três testes sintéticos sem alterar os dados, execute `.\.venv\Scripts\python -m unittest discover -s tests -p testCamadas.py -v`.

## Diagnóstico de execução no Windows

A mensagem "Carga concluída" indica que todos os lotes solicitados terminaram.
Confira também o código de saída com `$LASTEXITCODE` logo após o comando Python.
O encerramento automático do PySpark pode imprimir avisos de PID depois do comando.
Em caso de interrupção, verifique a primeira exceção do log. Para recuperar um lote:

```powershell
.\.venv\Scripts\python transformation.py 2023-01 --tipos fhvhv *> recuperacao.log
$LASTEXITCODE
.\.venv\Scripts\python validar.py 2023-01
```

Os arquivos FHVHV de janeiro a julho de 2023 têm um único grupo de linhas por mês.
Quando um grupo ultrapassa dois milhões de linhas, o pipeline redistribui os dados
por horário de embarque antes da transferência Arrow. A Stage permanece intacta.

## Modelo estrela diário

Após atualizar e validar a Gold diária, execute no terminal do projeto:

```powershell
.\.venv\Scripts\python starSchema.py
```

O script lê somente arquivos ativos da versão Delta no início da execução.
Ele substitui o modelo completo em gold/starSchema e os quatro arquivos de consumo
em gold/powerbi. Evite atualizar o relatório durante a publicação, pois cada tabela
tem seu próprio commit. Confira gold/starSchema/controle.json após o sucesso.
O cadastro da TLC fica em stage/referencia/taxi_zone_lookup.csv e é reutilizado
nos próximos processamentos. O modelo mantém a descrição atual de cada zona.

### Relacionamentos no Power BI

Importe separadamente os quatro Parquets de gold/powerbi, mantendo os nomes sem
extensão. Use relacionamentos ativos de um para muitos e filtro unidirecional
da dimensão para a fato.

| Lado 1 | Lado muitos |
|---|---|
| dData[idData] | fViagens[idData] |
| dServico[idServico] | fViagens[idServico] |
| dZona[idZona] | fViagens[idZona] |

Marque dData como calendário usando a coluna data. Ordene nomeMes por mes e
nomeDia por diaSemana. Oculte as chaves técnicas nos visuais. Use tipo inteiro
de 64 bits para contagens e durações, decimal fixo para USD e decimal para km.
Crie as medidas de relatorio/medidas.dax individualmente e formate a variação anual como percentual.
Valide o total de viagens sem filtros contra o campo origem.viagens de controle.json.

A fato representa uma combinação de dia, serviço e zona de embarque. Some a
coluna viagens para contar corridas. O código -1 preserva embarques sem zona
informada. Os códigos 264 e 265 permanecem distintos conforme o cadastro oficial.
Use distrito e zona juntos para distinguir nomes repetidos. A análise de destino,
horário, pagamento ou passageiros exige outra agregação sobre a Silver. Não some
a tarifa-base de FHVHV ao total dos táxis como se fossem a mesma métrica.

## PostgreSQL local

No Windows, use o PowerShell na raiz do projeto. O script banco.ps1 usa o
PostgreSQL 16.2 incluído em pgserver na .venv. A instância fica em banco/dados,
escuta somente em 127.0.0.1 na porta 55432 e não instala serviço do Windows.
A credencial administrativa de etl fica em banco/acesso.xml, protegida pelo
Windows para a conta que inicializou o banco. Preserve a pasta banco e não a
publique. Use esta instância para desenvolvimento local.

```powershell
# Atualizar o modelo após a transformação e sincronizar com o banco taxi
.\.venv\Scripts\python starSchema.py
if ($LASTEXITCODE -eq 0) { .\banco.ps1 carga }

# Conferir histórico e consultar dados
.\banco.ps1 consulta 'SELECT * FROM dw.cargas ORDER BY id DESC LIMIT 5'
.\banco.ps1 consulta 'SELECT sum(viagens) FROM dw."fViagens"'
.\banco.ps1 consulta

# Controle da instância
.\banco.ps1 status
.\banco.ps1 parar
.\banco.ps1 iniciar
```

Use \q para sair da consulta interativa. Carga e consulta iniciam o servidor
automaticamente. O modelo.sql contém as chaves primárias, estrangeiras e índices.
A carga.py compara a fotografia completa da estrela com o esquema dw em uma
transação. Insere e atualiza somente linhas novas ou alteradas e remove as
ausentes na origem. As quatro tabelas de dw são réplicas dedicadas ao projeto.
As somas das oito métricas e as contagens são conferidas antes do commit.
A tabela dw.cargas registra as execuções concluídas.

### Nomes do modelo

Os identificadores mistos usam camelCase e exigem aspas duplas no PostgreSQL.
dData, dServico e dZona são dimensões. fViagens contém indicadores diários.
duracaoSeg é a duração somada em segundos e distKm é a distância somada em km.
comDist e comTotal contam as viagens com distância e com valor total de táxi,
respectivamente. taxiUsd, baseAppUsd e gorjetaUsd são somas em dólares.

Os arquivos originais da TLC e os campos internos já persistidos na Silver e
na Gold diária mantêm os nomes de origem. starSchema.py aplica os nomes curtos
na publicação. Para relatórios antigos, atualize caminhos, consultas e medidas.
## Executar o pipeline

Abra a pasta taxi_trip_records no VS Code. Use Terminal > Executar Tarefa >
NYC Taxi - Executar pipeline mensal e informe o mês. Outra opção é o terminal:

```powershell
python pipeline.py 2025-12
python pipeline.py 2025-01 2025-03 --tipos yellow green
```

O período é inclusivo. Sem --tipos, entram as quatro categorias disponíveis
para o período. A extração reutiliza Parquets válidos e busca os ausentes.
A transformação reprocessa os lotes selecionados e a validação confere os totais.
A estrela e a exportação Power BI são refeitas com toda a Gold ativa.
O PostgreSQL sincroniza as diferenças do modelo completo na instância local.

Cada execução gera logs por etapa e resumo.json em logs/. Código zero indica
sucesso. Em falha, confira o log da etapa, corrija a causa e repita o comando.
O pipeline para na primeira falha. Os commits de etapas anteriores permanecem.
A trava impede dois pipelines simultâneos na mesma pasta. Não rode scripts
individuais durante o pipeline. O modo incremental está descrito abaixo.

O arquivo modelo.sql usa PostgreSQL. As extensões da Microsoft para SQL Server e
PostgreSQL usam o mesmo identificador sql no VS Code. Este projeto mantém o
IntelliSense do PostgreSQL e desativa diagnósticos T-SQL no workspace.
As configurações não iniciam uma conexão com o banco no editor.

Teste do orquestrador com falha simulada em diretório temporário:

```powershell
python -m unittest discover -s tests -p testPipeline.py
```


## Atualização incremental

A automação do Codex é local e não acompanha o clone. Para agendar em outra máquina, use a mesma conta do Windows que inicializou o banco.

Para simular a descoberta sem transformar nem publicar, use o primeiro comando.
O segundo executa a carga incremental manualmente.

```powershell
.\.venv\Scripts\python atualizar.py --simular
.\.venv\Scripts\python atualizar.py
```

O script consulta o PostgreSQL local e pode iniciá-lo. Examina cada modalidade
desde janeiro de 2023 até o último mês encerrado. Cruza as partições Delta com
a auditoria e confere o número de grupos e viagens por mês e serviço no banco.
Reutiliza Parquets locais válidos. Para os demais pendentes, consulta o endpoint
via HEAD. HTTP 403 ou 404 fica pendente para nova tentativa. A disponibilidade
não é inferida apenas pelo mês mais recente.

Somente lotes novos ou incompletos entram na extração e transformação.
Após falha na publicação, os lotes já concluídos na Gold seguem para validação
e publicação sem repetir a transformação. A estrela e os arquivos do Power BI
são reconstruídos uma vez por execução com mudanças, usando toda a Gold.
A sincronização SQL compara o modelo completo e só grava as diferenças.
Sem novidades ou pendências de publicação, não há execução Spark nem carga SQL.
Revisões de arquivos já confirmados exigem reprocessamento manual.

Consulte logs/auto*/resumo.json e a subpasta execucao. A trava é compartilhada
com pipeline.py.

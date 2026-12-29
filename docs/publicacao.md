# Publicação no GitHub Pages

O [painel](https://brunoadonis.github.io/nyc-taxi/) funciona em um navegador moderno.
A versão pública não faz consultas ao computador do autor. A base usa os dados da
[NYC TLC](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page) processados
pelo pipeline deste repositório.

## Como funciona

1. Após concluir a carga, execute `.\.venv\Scripts\python publicar.py`.
2. Confira o intervalo e o total de viagens impressos pelo script. O pacote
   `painel/dados.bin` contém JSON compactado com gzip. A publicação inclui os
   meses com as quatro modalidades presentes, sem registros individuais.
3. Revise a alteração de `painel/dados.bin` antes de fazer commit e push na main.
   O workflow [pages.yml](../.github/workflows/pages.yml) publica somente os seis
   arquivos do painel. Em um fork, ajuste os links e configure GitHub Pages
   com GitHub Actions como origem.
4. Abra o site sem login e confira o período no rodapé, o total de viagens e a exportação CSV.

A atualização local agendada e a publicação na internet são etapas separadas.
O site mantém a última versão enviada ao GitHub até a próxima publicação.

## Formato e reconciliação

Cada linha resume um mês, serviço e zona de origem. Os demais campos são
viagens, duração em segundos, distância em metros, contagens com distância
e com total de táxi, valores em centavos de dólar para táxis, tarifa-base
dos aplicativos e gorjetas, seguidos dos volumes de segunda a domingo.
O navegador calcula as médias após os filtros, usando os denominadores
correspondentes. Valores monetários ausentes permanecem nulos.

O exportador confere as linhas e viagens da Gold com o controle local, depois
confere o total selecionado e a soma dos dias por grupo. Nenhum arquivo
Parquet, banco, log, senha ou serviço local precisa ser disponibilizado.

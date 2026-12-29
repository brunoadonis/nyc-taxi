param([ValidateSet("iniciar","parar","carga","status","consulta","inventario")][string]$acao="carga", [string]$sql="")
$ErrorActionPreference="Stop"
$bin=Join-Path $PSScriptRoot ".venv\Lib\site-packages\pgserver\pginstall\bin"
$base=Join-Path $PSScriptRoot "banco"
$dados=Join-Path $base "dados"
$chave=Join-Path $base "acesso.xml"
$ctl=Join-Path $bin "pg_ctl.exe"
$python=Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if ($acao -eq "status") { & $ctl status -D $dados; exit $LASTEXITCODE }
if ($acao -eq "parar") { & $ctl stop -D $dados -m smart -w; exit $LASTEXITCODE }
if (!(Test-Path $base)) { New-Item -ItemType Directory -Path $base | Out-Null }
if (!(Test-Path $chave)) {
    if (Test-Path $dados) { throw "Credencial local ausente." }
    $senha = & $python -c "import secrets;print(secrets.token_urlsafe(36))"
    if ($LASTEXITCODE -ne 0) { throw "Falha ao gerar credencial." }
    $segredo=ConvertTo-SecureString $senha -AsPlainText -Force
    [pscredential]::new("etl",$segredo) | Export-Clixml -Path $chave
}
$acesso=Import-Clixml $chave
if (!(Test-Path (Join-Path $dados 'PG_VERSION'))) {
    $tmp=[IO.Path]::GetTempFileName()
    try {
        [IO.File]::WriteAllText($tmp,$acesso.GetNetworkCredential().Password,[Text.Encoding]::ASCII)
        & "$bin\initdb.exe" -D $dados -U etl "--pwfile=$tmp" --auth=scram-sha-256 --encoding=UTF8 --locale=C
        if ($LASTEXITCODE -ne 0) { throw "Falha no initdb." }
    } finally { Remove-Item -LiteralPath $tmp }
}
& $ctl status -D $dados *> $null
if ($LASTEXITCODE -ne 0) {
    & $ctl start -D $dados -l "$base\postgres.log" -o "-h 127.0.0.1 -p 55432" -w
    if ($LASTEXITCODE -ne 0) { throw "Falha no PostgreSQL. Verifique banco/postgres.log" }
}
if ($acao -eq "iniciar") { Write-Output "PostgreSQL em 127.0.0.1:55432"; exit 0 }
$anterior=$env:PGPASSWORD
try {
    $env:PGPASSWORD=$acesso.GetNetworkCredential().Password
    if ($acao -eq "inventario") {
        $q = 'SELECT s.codigo, f."idData"/100, count(*), sum(f.viagens) FROM dw."fViagens" f JOIN dw."dServico" s USING ("idServico") GROUP BY 1,2'
        $q | & "$bin\psql.exe" -X -qAt -h 127.0.0.1 -p 55432 -U etl -d taxi -v ON_ERROR_STOP=1 -f -
    } elseif ($acao -eq "consulta") {
        $opcoes=@("-X","-h","127.0.0.1","-p","55432","-U","etl","-d","taxi","-v","ON_ERROR_STOP=1")
        if ($sql) { $opcoes+=@("-c",$sql) }
        & "$bin\psql.exe" @opcoes
    } else {
        & $python "$PSScriptRoot\carga.py"
    }
    $codigo=$LASTEXITCODE
} finally {
    $env:PGPASSWORD=$anterior
}
exit $codigo


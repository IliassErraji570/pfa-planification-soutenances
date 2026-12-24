<#
.SYNOPSIS
    Installation reproductible du projet PFA (planification des soutenances) sous Windows.

.DESCRIPTION
    1. Vérifie que Python 3.12 est disponible.
    2. Réutilise l'environnement .venv s'il est compatible (Python 3.12), sinon le crée.
    3. Installe les dépendances figées (requirements.txt) et vérifie qu'elles s'importent.
    4. Vérifie Ollama et la présence du modèle qwen2.5:3b. Le modèle n'est JAMAIS téléchargé
       automatiquement : la commande à lancer est seulement affichée.
    5. Avec -Lancer : démarre l'application Streamlit (http://localhost:8501).

    Aucune donnée n'est modifiée ni supprimée (data/, runs/, results/ ne sont pas touchés).

.PARAMETER VerifierSeulement
    Effectue uniquement les contrôles : ne crée pas .venv et n'installe rien.

.PARAMETER Lancer
    Démarre l'application à la fin, si l'installation est complète.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\installer.ps1
    powershell -ExecutionPolicy Bypass -File .\installer.ps1 -VerifierSeulement
    powershell -ExecutionPolicy Bypass -File .\installer.ps1 -Lancer
#>
[CmdletBinding()]
param(
    [switch]$VerifierSeulement,
    [switch]$Lancer
)

$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot
$VersionAttendue = "3.12"
$ModeleLLM = "qwen2.5:3b"
$UrlOllama = "http://localhost:11434"
$PythonVenv = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
$Probleme = $false

function Write-Etape([string]$Texte) { Write-Host ""; Write-Host "==> $Texte" -ForegroundColor Cyan }
function Write-Ok([string]$Texte) { Write-Host "    [OK] $Texte" -ForegroundColor Green }
function Write-Alerte([string]$Texte) { Write-Host "    [ATTENTION] $Texte" -ForegroundColor Yellow }
function Write-Erreur([string]$Texte) { Write-Host "    [ERREUR] $Texte" -ForegroundColor Red }

function Get-VersionPython([string]$Executable, [string[]]$Arguments = @()) {
    try {
        $sortie = & $Executable @Arguments -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
        if ($LASTEXITCODE -eq 0) { return ($sortie | Select-Object -First 1).Trim() }
    } catch { }
    return $null
}

# ---------------------------------------------------------------- 1. Python 3.12
Write-Etape "Vérification de Python $VersionAttendue"
$PythonSysteme = $null
$ArgsSysteme = @()
if ((Get-Command py -ErrorAction SilentlyContinue) -and ((Get-VersionPython "py" @("-$VersionAttendue")) -eq $VersionAttendue)) {
    $PythonSysteme = "py"; $ArgsSysteme = @("-$VersionAttendue")
} elseif ((Get-Command python -ErrorAction SilentlyContinue) -and ((Get-VersionPython "python") -eq $VersionAttendue)) {
    $PythonSysteme = "python"
}
if ($PythonSysteme) {
    Write-Ok "Python $VersionAttendue trouvé ($PythonSysteme $($ArgsSysteme -join ' '))."
} else {
    Write-Alerte "Python $VersionAttendue introuvable dans le PATH (https://www.python.org/downloads/)."
}

# ---------------------------------------------------------------- 2. Environnement .venv
Write-Etape "Environnement virtuel .venv"
$VenvCompatible = (Test-Path $PythonVenv) -and ((Get-VersionPython $PythonVenv) -eq $VersionAttendue)
if ($VenvCompatible) {
    Write-Ok ".venv existant et compatible (Python $VersionAttendue) : il est réutilisé."
} elseif (Test-Path $PythonVenv) {
    Write-Erreur ".venv existe mais n'utilise pas Python $VersionAttendue. Il n'est pas modifié par ce script."
    Write-Host "    Renommez ou supprimez vous-même le dossier .venv, puis relancez le script."
    $Probleme = $true
} elseif ($VerifierSeulement) {
    Write-Alerte ".venv absent (mode vérification : rien n'est créé)."
    $Probleme = $true
} elseif (-not $PythonSysteme) {
    Write-Erreur "Impossible de créer .venv sans Python $VersionAttendue."
    $Probleme = $true
} else {
    & $PythonSysteme @ArgsSysteme -m venv .venv
    if ($LASTEXITCODE -ne 0) { Write-Erreur "Création de .venv impossible."; exit 1 }
    Write-Ok ".venv créé."
    $VenvCompatible = $true
}

# ---------------------------------------------------------------- 3. Dépendances figées
Write-Etape "Dépendances figées (requirements.txt)"
if ($VenvCompatible -and -not $VerifierSeulement) {
    & $PythonVenv -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) {
        Write-Alerte "pip du venv en échec. Nouvel essai avec le pip global ciblant le venv (certificats Windows)."
        if ($PythonSysteme) { & $PythonSysteme @ArgsSysteme -m pip --python $PythonVenv install -r requirements.txt }
        if ($LASTEXITCODE -ne 0) { Write-Erreur "Installation des dépendances impossible."; $Probleme = $true }
    }
}
if ($VenvCompatible) {
    & $PythonVenv -c "import ortools, streamlit, pandas, pytest; print('ortools', ortools.__version__, '| streamlit', streamlit.__version__)"
    if ($LASTEXITCODE -eq 0) { Write-Ok "Les dépendances s'importent." }
    else { Write-Erreur "Dépendances manquantes : lancez le script sans -VerifierSeulement."; $Probleme = $true }
}

# ---------------------------------------------------------------- 4. Ollama et modèle (aucun téléchargement)
Write-Etape "LLM local : Ollama et $ModeleLLM (facultatif)"
try {
    $tags = Invoke-RestMethod -Uri "$UrlOllama/api/tags" -TimeoutSec 3
    $modeles = @($tags.models | ForEach-Object { $_.name })
    if ($modeles -contains $ModeleLLM) {
        Write-Ok "Ollama répond et le modèle $ModeleLLM est installé."
    } else {
        Write-Alerte "Ollama répond, mais le modèle $ModeleLLM n'est pas installé (aucun téléchargement automatique)."
        Write-Host "    Pour l'installer vous-même : ollama pull $ModeleLLM"
    }
} catch {
    Write-Alerte "Ollama ne répond pas sur $UrlOllama. L'application fonctionne sans LLM (baseline à règles)."
    Write-Host "    Installation : https://ollama.com/download , puis : ollama pull $ModeleLLM"
}

# ---------------------------------------------------------------- 5. Bilan et lancement facultatif
Write-Etape "Bilan"
if ($Probleme) {
    Write-Erreur "Installation incomplète : corrigez les points signalés ci-dessus."
    exit 1
}
Write-Ok "Installation prête."
Write-Host "    Lancer l'application : .\.venv\Scripts\python.exe -m streamlit run app\app.py"
Write-Host "    Lancer les tests     : .\.venv\Scripts\python.exe -m pytest -q -m `"not ollama`""
if ($Lancer -and -not $VerifierSeulement) {
    Write-Etape "Démarrage de l'application (Ctrl+C pour arrêter) : http://localhost:8501"
    & $PythonVenv -m streamlit run app\app.py
}

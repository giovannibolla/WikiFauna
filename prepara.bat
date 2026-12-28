@echo off
rem Da eseguire una volta con internet. Si puo' interrompere e rilanciare: riprende da dove era.
rem Con --da-wikipedia riscarica le voci e ricrea l'indice, invece di usare i dati gia' pronti (circa due ore).
cd /d "%~dp0"
if not exist ".venv\Scripts\pip.exe" (
  py -3.12 -m venv .venv || goto errore
)
echo Installo le librerie...
".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r requirements.txt || goto errore
if "%~1"=="--da-wikipedia" goto wikipedia
echo Scarico modello di ricerca, testi e foto (circa 500 MB)...
".venv\Scripts\python.exe" -X utf8 -u -m wikichat.installa || goto errore
goto fine
:wikipedia
".venv\Scripts\python.exe" -X utf8 -u -m wikichat.installa --solo-modello || goto errore
".venv\Scripts\python.exe" -X utf8 -u -m wikichat.scarica || goto errore
".venv\Scripts\python.exe" -X utf8 -u -m wikichat.indicizza || goto errore
".venv\Scripts\python.exe" -X utf8 -u -m biologia.scarica_dati || goto errore
:fine
echo.
echo Fatto. Da ora WikiAnimal funziona offline: avviala con avvia.bat
pause
exit /b 0
:errore
echo.
echo Qualcosa non ha funzionato. Serve Python 3.12. Rilancia prepara.bat per riprendere.
pause
exit /b 1

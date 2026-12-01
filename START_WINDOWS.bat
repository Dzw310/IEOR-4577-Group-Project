@echo off
cd /d "%~dp0"
call conda activate eventlens
if errorlevel 1 goto fail
python -m pip install -r frontend/requirements.txt
if errorlevel 1 goto fail
python -m streamlit run frontend/app.py --server.address=127.0.0.1 --server.port=8504 --browser.gatherUsageStats=false
goto end
:fail
echo Use Anaconda Prompt. Create Python 3.11 environment: conda create -n eventlens python=3.11 pip -y
pause
:end

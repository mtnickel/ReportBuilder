@echo off
echo Creating virtual environment...
python -m venv venv
call venv\Scripts\activate.bat
echo Installing requirements...
pip install -r requirements.txt
echo.
echo Setup complete. Run run.bat to start the app.
pause

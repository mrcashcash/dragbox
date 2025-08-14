@echo OFF
ECHO "Activating the virtual environment..."

:: Activate the virtual environment
CALL venv\Scripts\activate.bat

ECHO "Running the Python script..."

:: Run your Python script
:: Replace 'your_script.py' with the actual name of your Python file
python main.py

ECHO "Script execution has finished."
PAUSE
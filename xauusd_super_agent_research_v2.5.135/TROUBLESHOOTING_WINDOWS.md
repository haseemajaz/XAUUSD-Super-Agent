# Windows setup and MetaTrader5 troubleshooting

## `ModuleNotFoundError: No module named 'MetaTrader5'`

Run `SETUP_WINDOWS.bat` from the extracted project folder. It creates a local
`.venv`, installs `requirements.txt`, and verifies the MetaTrader5 import.

The launchers then use `.venv\Scripts\python.exe`, preventing the common issue
where `pip` installs into one Python installation but the scanner uses another.

If installation reports “No matching distribution found”:

1. Install 64-bit Python 3.12 from python.org.
2. Confirm Windows and Python are both 64-bit.
3. Delete the project’s `.venv` folder.
4. Run `SETUP_WINDOWS.bat` again.

Manual equivalent:

```bat
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install --upgrade pip setuptools wheel
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -c "import MetaTrader5 as mt5; print(mt5.__version__)"
```

Then open the MetaTrader 5 desktop terminal, log in, make XAUUSD visible in
Market Watch, and run `START_SCANNER.bat`.
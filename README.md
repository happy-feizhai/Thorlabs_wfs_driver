# WavefrontSensor

## Set up the Python environment

From the project root on 64-bit Windows, run `uv sync --locked`. uv creates
`.venv` using Python 3.12 and installs the dependencies in `uv.lock`.
It uses a local `.uv-cache` directory so the commands also work from restricted
terminals.

To run from PyCharm, select `.venv\Scripts\python.exe` as the existing project
interpreter and run `wfs_driver/main.py`.

## Launch WavefrontSensor 0.3

From the project root:

```powershell
uv run --locked python -m wfs_driver.main
```

In the GUI, select **Connect**. The toolbar shows the model reported by the sensor.
Use **Settings** to change the instrument and analysis parameters. Changes are
applied between acquisition calls. The status bar reports SDK errors and the
settings reflect the instrument's readback.

The GUI loads the Thorlabs Windows driver from
`C:\Program Files\IVI Foundation\VISA\Win64\Bin\WFS_64.dll`. Install the
Thorlabs WFS software on any machine where that DLL is missing.

The active app and its Git history are in [wfs_driver](wfs_driver/README.md).

## Test without a sensor

```powershell
uv run --locked python -m pytest -q wfs_driver/tests
uv run --locked --directory wfs-master python -m pytest -q test_vi.py
```

# Peary 2028 v0.6 thermal solver

The solver models the 360-hour mission, terrain shadow, and four gearbox patch heaters. It includes the drivetrain temperature interlock and separate hot, cold, and 40 K survival cases.

[Download the updated standalone solver ZIP](../Peary_v06_Updated_Mobility_Limits.zip) and extract it to run the solver with its inputs and full results.

## Run in Visual Studio on Windows

Use Python 3.12. Open the repository in Visual Studio and change the terminal to this folder.

```powershell
py -m pip install -r requirements.txt
py -m unittest discover
py peary_v06.py --output my_run
py plot_validation.py --results my_run
```

The release verification passed 24 tests and completed 14 transient cases and 11 steady-state cases. For a solver-comparison run add `--method BDF`. To compare controller intervals, use `--step-seconds 30`.

The [geometry workbook](inputs/ROVER_GEOMETRY_Peary_2028_v06.xlsx) and model settings are in `inputs/`. The solver reads the [illumination workbook](../../02-Luner%20Environment/Copy%20of%20Environment%20and%20illumination%20DATAA.xlsx) from the environment folder. Clone or download the entire repository to run this layout.

Review the [engineering calculations](../../04-Engineering-Calculation/Peary_v06/) and [nominal results](../../05-Results/Peary_v06/).

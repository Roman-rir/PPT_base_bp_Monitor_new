# PPT Base BP Monitor

Real-time blood pressure monitoring prototype using ECG and PPG signals from a MAX86150 sensor. The project includes ESP8266 firmware for data collection and Python processing scripts for serial, Wi-Fi, and Raspberry Pi workflows.

## Repository Contents

- `esp_data_collector.cpp` - ESP8266 firmware that reads MAX86150 ECG/PPG data and streams packets over Serial and Wi-Fi TCP.
- `Proccess_local_system.py` - Wi-Fi based local processing script for receiving ESP8266 data, plotting ECG/PPG, estimating PTT, and displaying BP values.
- `Proccess_Pi_system.py` - Raspberry Pi serial processing script.
- `new_Proccess_Pi_system.py` - updated Raspberry Pi serial processing script.
- `ICEFront_2026_submission_sayzar.pdf` - project submission document.

## Hardware

- ESP8266 board
- MAX86150 ECG and PPG sensor module
- Raspberry Pi Zero 2W or local computer
- ECG electrodes and PPG finger/contact setup

## Python Requirements

Install the Python dependencies before running the processing scripts:

```bash
pip install pyserial numpy matplotlib scipy
```

Tkinter is also required. It is usually included with Python on Windows. On Raspberry Pi OS or Debian/Ubuntu, install it with:

```bash
sudo apt install python3-tk
```

## Data Packet Format

The ESP8266 sends a 13-byte packet:

- Start bytes: `0x0A 0xFA`
- Header/data type bytes
- 6 data bytes containing ECG, IR PPG, and red PPG values
- End bytes: `0x00 0x0B`

The Python scripts parse this packet, detect ECG/PPG peaks, calculate pulse transit time, estimate systolic/diastolic blood pressure, and save records to the `bp_records` folder.

## Usage

For Wi-Fi mode:

1. Upload `esp_data_collector.cpp` to the ESP8266 with the MAX86150 library available.
2. Connect the computer to the ESP8266 access point:
   - SSID: `MAX86150_AP`
   - Password: `12345678`
3. Run:

```bash
python Proccess_local_system.py
```

For Raspberry Pi serial mode:

1. Connect the MAX86150/ESP serial output to the Raspberry Pi serial port.
2. Check the serial port setting in `new_Proccess_Pi_system.py` or `Proccess_Pi_system.py`.
3. Run:

```bash
python new_Proccess_Pi_system.py
```

## Notes

The blood pressure values are prototype estimates based on ECG/PPG timing and smoothing logic. They should be calibrated and validated before any clinical or diagnostic use.

# PTT-Based Cuffless Blood Pressure Monitor

An ECG/PPG acquisition and signal-processing prototype built with a MAX86150 sensor, an ESP8266, and a Raspberry Pi Zero 2 W. The ESP8266 streams synchronized ECG and optical pulse channels; Python applications plot the signals, detect waveform features, display estimated blood pressure and heart rate, and log readings to CSV.

This is the pulse-timing implementation from the AIUB capstone **Development of Low-Cost Cuffless Continuous Blood Pressure Monitoring System Using Blood Pressure Trending (BPT) and Pulse Transit Time (PTT) Techniques**. The companion [BPT project](https://github.com/Roman-rir/BPT_Base_Bp_Estimation) uses a MAX32664 sensor-hub algorithm. The two prototypes have separate hardware and processing paths.

[Project paper](ICEFront_2026_submission_sayzar.pdf) ? [Full capstone report](docs/reports/capstone-bpt-ptt.pdf) ? [Pi application](new_Proccess_Pi_system.py)

> Research prototype. The current scripts contain experimental timing logic and model constants; the paper's results should not be treated as reproduced or certified by this code.

## Prototype gallery

<table>
  <tr>
    <th>Integrated prototype</th>
    <th>Internal hardware</th>
  </tr>
  <tr>
    <td align="center"><a href="docs/images/ptt-prototype.png"><img src="docs/images/ptt-prototype.png" width="420" alt="Annotated PTT enclosure with 3.5-inch touchscreen, power switch, charging indicators, and ECG/PPG acquisition module"></a></td>
    <td align="center"><a href="docs/images/ptt-internal-hardware.png"><img src="docs/images/ptt-internal-hardware.png" width="420" alt="PTT internal assembly showing the Raspberry Pi Zero 2 W, ESP8266, MAX86150 board, fan, battery, and power-management module"></a></td>
  </tr>
</table>

The enclosure combines a 3.5-inch touchscreen with ECG touch electrodes and optical PPG acquisition. Inside are the Pi, acquisition controller, rechargeable battery, cooling fan, and power-management hardware.

<p align="center">
  <a href="docs/images/ptt-signal-display.png"><img src="docs/images/ptt-signal-display.png" width="800" alt="Prototype display with ECG R-peak markers, red PPG peaks and troughs, and estimated blood-pressure and heart-rate readouts"></a>
</p>

**Signal-processing view.** The display shows ECG R-peaks and PPG extrema alongside numerical readouts. This is a photograph of the demonstration interface, not a validation plot. All three images are original project assets with their existing annotations retained.

## System architecture

```mermaid
flowchart LR
    Sensor["MAX86150: ECG, IR PPG, red PPG"] --> ESP["ESP8266 acquisition"]
    ESP -->|"13-byte packets over TCP or serial"| Host["Raspberry Pi or computer"]
    Host --> Features["ECG filtering and waveform feature detection"]
    Features --> Estimate["Timing feature and experimental BP model"]
    Estimate --> Display["Matplotlib and Tkinter display"]
    Estimate --> CSV["CSV records"]
```

The work covers sensor integration, binary data transport, real-time plotting, ECG filtering, PPG feature extraction, embedded host integration, and comparison with reference measurements. The paper estimates a prototype cost of approximately **USD 70** at the time of the study.

## Hardware

| Component | Purpose |
| --- | --- |
| MAX86150 module | Integrated ECG and red/infrared PPG acquisition |
| ESP8266 | Reads the sensor over I2C and streams samples over serial and Wi-Fi TCP |
| Raspberry Pi Zero 2 W | Runs the Python processing and display applications |
| 3.5-inch touchscreen | Displays waveforms, detected features, and numerical readings |
| Rechargeable Li-ion battery | Portable power |
| Charging/protection and step-up module | Battery management and supply conversion |
| Cooling fan, switch, USB connections, and enclosure | Packaging, thermal management, and access |

The MAX86150 connects to the acquisition controller through I2C. The Pi applications in this repository receive a packet stream; despite comments mentioning a direct sensor connection, they do not implement an I2C MAX86150 driver on the Pi.

## Processing and model context

The Python applications use a configured sampling rate of `125 Hz`, a ten-second display buffer, a `5-15 Hz` Butterworth ECG bandpass with forward/backward filtering, R-peak detection, and PPG peak/trough detection. The updated Pi application analyzes the red PPG channel, derives heart rate from R-R intervals, smooths pressure estimates, and writes timestamped records under `bp_records/`.

### Paper methodology

The [included manuscript](ICEFront_2026_submission_sayzar.pdf) defines `t1` as the interval from the ECG peak to the PPG foot and `t2` as the interval from the ECG peak to the next PPG upper peak. It calls their difference `PTT = t2 - t1`. This README preserves that project-specific definition rather than equating every ECG/PPG delay with the same physical quantity.

The paper describes a linear systolic-pressure model and a regression for mean arterial pressure:

```text
SBP = a1 * timing_feature + b1
MAP = 0.7292 * SBP + 6.1624
DBP = (3 * MAP - SBP) / 2
```

### Differences in the current implementation

[new_Proccess_Pi_system.py](new_Proccess_Pi_system.py) currently selects `Method3` and uses `SBP = -0.5 * ptt_ms + 164` with a fixed `MBP_normal = 93.33`; it computes `DBP = 1.5 * (MBP_normal - SBP / 3)`. Those coefficients are labeled placeholder/prior values in the code, and the paper's MAP regression is not used by this path.

There are also timing details to resolve before attempting to reproduce the paper: the code assigns `t1` to a PPG peak and `t2` to a trough, while the paper describes the opposite feature order; it creates `ptt_samples` using the configured `125 Hz` rate and a factor of `1000`, then converts it through a function with default `Fs=200_000`. These are implementation differences documented here, not corrected or validated by this documentation update.

## Repository guide

| File or directory | Role |
| --- | --- |
| [esp_data_collector.cpp](esp_data_collector.cpp) | MAX86150 acquisition and serial/TCP packet sender |
| [Proccess_local_system.py](Proccess_local_system.py) | Computer-side Wi-Fi TCP receiver, plotting, and estimation |
| [Proccess_Pi_system.py](Proccess_Pi_system.py) | Earlier Raspberry Pi serial application |
| [new_Proccess_Pi_system.py](new_Proccess_Pi_system.py) | Updated Pi serial application, display window, and CSV logging |
| [docs/images](docs/images) | Prototype, internal-hardware, and signal-display photographs |
| [ICEFront_2026_submission_sayzar.pdf](ICEFront_2026_submission_sayzar.pdf) | PTT manuscript and reported experiments |
| [ICEFront_2026_submission_sayzar.txt](ICEFront_2026_submission_sayzar.txt) | Existing plain-text manuscript copy |
| [docs/reports/capstone-bpt-ptt.pdf](docs/reports/capstone-bpt-ptt.pdf) | Shared 110-page capstone report covering both implementations |

## Setup and data transport

Install the Python dependencies in a virtual environment:

```bash
python -m pip install pyserial numpy matplotlib scipy
```

On Raspberry Pi OS, the GUI also needs Tk support, such as the `python3-tk` package. Use a graphical desktop session for the Matplotlib and Tkinter windows.

Build the ESP8266 acquisition firmware with ESP8266 board support and the MAX86150 library used by the source. The supplied `.cpp` file is UTF-16 encoded; save a UTF-8 sketch/source copy before compiling it with a toolchain that expects UTF-8.

### Wi-Fi mode

1. Upload the acquisition firmware and configure its access-point credentials locally.
2. Connect the computer to that access point.
3. Check `WIFI_IP` and `WIFI_PORT` in [Proccess_local_system.py](Proccess_local_system.py); the defaults are `192.168.4.1` and `5000`.
4. Run `python Proccess_local_system.py`.

### Raspberry Pi serial mode

1. Connect the packet-producing acquisition controller to the Pi's configured serial interface.
2. Set `SERIAL_PORT` for the connection, such as `/dev/serial0` or the appropriate USB serial device.
3. Match both baud rates: the checked-in ESP8266 sender uses **57600**, while the updated Pi receiver defaults to **115200**. Change one side before attempting communication.
4. Confirm the actual sensor sample rate agrees with the scripts' `FS` value; the firmware calls the sensor library's default setup.
5. Run `python new_Proccess_Pi_system.py`.

### Binary packet format

Each sample is 13 bytes. Multi-byte sample values are little-endian.

| Bytes | Contents |
| --- | --- |
| 0-4 | Header: `0A FA 06 00 02` |
| 5-6 | Signed 16-bit ECG sample |
| 7-8 | Unsigned 16-bit infrared PPG sample |
| 9-10 | Unsigned 16-bit red PPG sample |
| 11-12 | Footer: `00 0B` |

The firmware shifts sensor values right by two bits before packing. The updated receiver divides the ECG value by `1000` for its plotted scale; hardware scaling and timing still need to be checked when reproducing a measurement.

## Results reported in the project paper

The PTT manuscript describes **10 volunteers aged 22-25**, with the following aggregate results. Its accuracy column is calculated as `100 - MAPE`.

| Metric | MAPE | Reported accuracy |
| --- | ---: | ---: |
| Systolic pressure | 6.778% | 93.222% |
| Diastolic pressure | 9.097% | 90.903% |
| Mean arterial pressure | 6.024% | 93.976% |
| Heart rate | 3.987% | 96.013% |

A separate uncertainty analysis uses 20 repeated measurements on two participants. The paper reports expanded uncertainties at 95% confidence of up to **10.77 mmHg for systolic** and **6.76 mmHg for diastolic** pressure. These figures are attributed to the included manuscript; this repository does not establish certification or independently reproduce those results.

## Project context and credits

Capstone team: Abrar Asif, Md. Robiul Islam Roman, M. Farhad, and Iftekhar Alam. Supervisor: Dr. Mohammad Hasan Imam, American International University-Bangladesh (AIUB). The report is dated September 2025.

PTT paper title: **Development of a Pulse Transit Time (PTT) based Low-cost Cuffless Continuous Blood Pressure Monitoring Device**. The capstone report provides the shared design context, hardware development, and experiments for BPT and PTT.

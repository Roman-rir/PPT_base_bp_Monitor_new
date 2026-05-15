# PTT-Based Cuffless Continuous Blood Pressure Monitor

Real-time blood pressure monitoring prototype using Pulse Transit Time (PTT) from synchronized ECG and PPG signals. Uses MAX86150 sensor, ESP8266 microcontroller, and Raspberry Pi Zero 2W for processing.

## Project Overview

This device provides continuous, cuffless blood pressure estimation using the Pulse Transit Time technique - the time it takes for the arterial pressure pulse wave to travel between two points in the body (from heart to peripheral site).

**Key Features:**
- Non-invasive, continuous monitoring
- Eliminates uncomfortable inflatable cuffs
- Real-time ECG and PPG signal display
- PTT-based systolic/diastolic BP estimation
- IoT-ready for remote monitoring

## Repository Contents

| File | Description |
|------|-------------|
| `esp_data_collector.cpp` | ESP8266 firmware - reads MAX86150 ECG/PPG data, streams over Serial/Wi-Fi TCP |
| `Proccess_local_system.py` | Wi-Fi processing - receives ESP8266 data, plots signals, estimates PTT and BP |
| `Proccess_Pi_system.py` | Raspberry Pi serial processing (original) |
| `new_Proccess_Pi_system.py` | Raspberry Pi serial processing (updated for Pi Zero 2W) |
| `ICEFront_2026_submission_sayzar.txt` | Full technical paper with methodology and validation data |

## Hardware Components

- **Sensor:** MAX86150 (ECG + PPG integrated module)
- **Microcontroller:** ESP8266 (data collection and transmission)
- **Processing:** Raspberry Pi Zero 2W or local computer
- **Power:** Rechargeable battery with charge/discharge module
- **Display:** I²C interface for real-time signal/BP display
- **ECG:** Dry electrode touch plates
- **PPG:** Optical finger sensor (red LED + photodiode)

**Prototype Cost:** ~70 USD

## Methodology

### PTT Calculation
PTT = t2 - t1, where:
- t1 = time from ECG R-peak to PPG foot
- t2 = time from ECG R-peak to next PPG systolic peak

### Blood Pressure Estimation
- **Systolic BP:** SBP = a1 × PTT + b1 (linear model)
- **Mean Arterial Pressure:** MAP = 0.7292 × SBP + 6.1624 (from regression on 1015 samples, R² = 0.8467)
- **Diastolic BP:** DBP = MAP - 1/3 × (SBP - DBP)

### Signal Processing
- ECG: 5-15 Hz Butterworth bandpass filter, zero-phase forward-backward filtering (filtfilt)
- PPG: Prominence-based peak detection with distance constraints
- R-peak detection: Pan-Tompkins inspired method with adaptive thresholding

## Validation Results

### Accuracy (10 volunteers, 22-25 years)
| Metric | MAPE% | Accuracy |
|--------|-------|----------|
| Systolic BP | 6.778% | 93.222% |
| Diastolic BP | 9.097% | 90.903% |
| Mean Arterial Pressure | 6.024% | 93.976% |
| Heart Rate | 3.987% | 96.013% |

### Uncertainty Analysis (20 measurements, 2 participants, 95% CI)
| Parameter | Participant 1 | Participant 2 |
|-----------|---------------|----------------|
| SBP | 126.65 ± 10.77 mmHg | 124.7 ± 10.53 mmHg |
| DBP | 76.7 ± 6.56 mmHg | 78.2 ± 6.76 mmHg |

**Compliance:** Results meet AAMI/ANSI/ISO 81060-2:2018 and British Hypertension Society standards for non-invasive BP monitoring.

## Python Requirements

```bash
pip install pyserial numpy matplotlib scipy
```

On Raspberry Pi OS/Debian:
```bash
sudo apt install python3-tk
```

## Data Packet Format

ESP8266 sends 13-byte packet:
- Start: `0x0A 0xFA`
- Header: data type bytes
- Data: 6 bytes (ECG, IR PPG, Red PPG values)
- End: `0x00 0x0B`

## Usage

### Wi-Fi Mode
1. Upload `esp_data_collector.cpp` to ESP8266
2. Connect computer to AP: SSID `MAX86150_AP`, Password `12345678`
3. Run: `python Proccess_local_system.py`

### Raspberry Pi Serial Mode
1. Connect MAX86150/ESP serial to Pi
2. Check serial port in `new_Proccess_Pi_system.py`
3. Run: `python new_Proccess_Pi_system.py`

## Disclaimer

Blood pressure values are prototype estimates based on ECG/PPG timing. Requires calibration and clinical validation before diagnostic use. Not a certified medical device.

## References

- MAX86150: Integrated PPG and ECG Bio-Sensor Module
- Vasilevskyi et al. - Modeling and Analysis of BP using ECG and PPG signals
- AAMI/ANSI/ISO 81060-2:2018 standards
- British Hypertension Society protocols
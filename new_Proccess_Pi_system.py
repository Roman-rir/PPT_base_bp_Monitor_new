# V8 Serial PTT for Raspberry Pi Zero 2W - Direct MAX86150 Connection
import serial
import struct
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.animation as animation
from collections import deque
import time
from threading import Thread, Lock
from scipy.signal import find_peaks, butter, filtfilt
import csv
from datetime import datetime
import os
import tkinter as tk
from tkinter import ttk

# =======================
# Serial Configuration (Raspberry Pi)
# =======================
SERIAL_PORT = "/dev/serial0"  # Pi Zero 2W: /dev/serial0, /dev/ttyUSB0, or /dev/ttyACM0
BAUD_RATE = 115200
FS = 125                 # Sampling frequency (Hz)
PACKET_LEN = 13          # 5 header + 6 data + 2 footer
START_BYTES = b'\x0A\xFA'
END_BYTES = b'\x00\x0B'

# Signal Processing
MIN_PEAK_DISTANCE = int(0.25 * FS)   # 250 ms refractory for ECG
PPG_PEAK_PROMINENCE = 100

# Display window
time_window = 10
MAX_DATA_POINTS = int(FS * time_window)

# CSV Recording
CSV_FOLDER = "bp_records"
os.makedirs(CSV_FOLDER, exist_ok=True)
CSV_FILENAME = os.path.join(CSV_FOLDER, f"bp_record_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv")

# =======================
# Shared data buffers
# =======================
ecg_data = deque(maxlen=MAX_DATA_POINTS)
ppg_ir_data = deque(maxlen=MAX_DATA_POINTS)   # IR channel
ppg_red_data = deque(maxlen=MAX_DATA_POINTS)  # Red channel
time_data = deque(maxlen=MAX_DATA_POINTS)

ecg_rpeaks = deque(maxlen=400)   # (t, val)
ppg_peaks = deque(maxlen=400)    # (t, val)
ppg_troughs = deque(maxlen=400)  # (t, val)

rr_intervals = deque(maxlen=50)  # seconds between R peaks

# rolling smoothing for BP
sbp_hist = deque(maxlen=5)
dbp_hist = deque(maxlen=5)

# Use a larger deque to store the last 50 BP estimates for window averaging
bp_window = deque(maxlen=50)  # Stores (sbp, dbp) tuples

buff_lock = Lock()

# =======================
# Tkinter BP Window
# =======================
bp_window_root = None
bp_label = None
hr_label = None
ptt_label = None

def create_bp_window():
    """Create and run the Tkinter BP display window"""
    global bp_window_root, bp_label, hr_label, ptt_label

    bp_window_root = tk.Tk()
    bp_window_root.title("Real-time Blood Pressure Monitor (Pi)")
    bp_window_root.geometry("400x300")
    bp_window_root.configure(bg='black')

    # Main frame
    main_frame = ttk.Frame(bp_window_root, padding="20")
    main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))

    # Title
    title_label = ttk.Label(main_frame, text="Blood Pressure Monitor (Pi)",
                           font=("Arial", 16, "bold"))
    title_label.grid(row=0, column=0, pady=10)

    # BP value display
    bp_label = ttk.Label(main_frame, text="BP: --/-- mmHg",
                        font=("Arial", 24, "bold"), foreground="white", background="red")
    bp_label.grid(row=1, column=0, pady=20)

    # HR value display
    hr_label = ttk.Label(main_frame, text="HR: -- bpm",
                        font=("Arial", 18), foreground="white", background="blue")
    hr_label.grid(row=2, column=0, pady=10)

    # PTT value display
    ptt_label = ttk.Label(main_frame, text="PTT: -- ms",
                         font=("Arial", 14), foreground="white", background="green")
    ptt_label.grid(row=3, column=0, pady=10)

    # Status indicator
    status_label = ttk.Label(main_frame, text="Status: Connected (Serial)",
                            font=("Arial", 12), foreground="green")
    status_label.grid(row=4, column=0, pady=10)

    # Configure grid weights for resizing
    bp_window_root.columnconfigure(0, weight=1)
    bp_window_root.rowconfigure(0, weight=1)
    main_frame.columnconfigure(0, weight=1)

    # Run the Tkinter event loop
    bp_window_root.mainloop()

def update_bp_window(sbp, dbp, hr, ptt):
    """Update the Tkinter window with new BP values"""
    if bp_label and hr_label and ptt_label:
        # Schedule the update on the main thread
        bp_window_root.after(0, lambda: bp_label.config(text=f"BP: {sbp:.1f}/{dbp:.1f} mmHg"))
        bp_window_root.after(0, lambda: hr_label.config(text=f"HR: {hr:.1f} bpm"))
        bp_window_root.after(0, lambda: ptt_label.config(text=f"PTT: {ptt:.1f} ms"))

def run_window():
    """Function to run the Tkinter window in a separate thread"""
    create_bp_window()

# =======================
# Method Selection - Only Method 3
# =======================
SELECTED_METHOD = 3
METHOD_NAME = "Linear SBP + MBP DBP"

# Initialize CSV file
with open(CSV_FILENAME, 'w', newline='') as csvfile:
    writer = csv.writer(csvfile)
    writer.writerow([
        'Timestamp', 'Method', 'SBP', 'DBP', 'HR_inst', 'HR_med',
        'ts_ms', 'ECG_R_peaks', 'PPG_peaks', 'PPG_troughs'
    ])

# =======================
# Plot Setup
# =======================
plt.style.use('ggplot')
fig, (ax1, ax2, ax3) = plt.subplots(3, 1, figsize=(12, 10))
fig.suptitle(f'Real-time BP Estimation from ECG + PPG (Serial/Pi) (Method {SELECTED_METHOD}: {METHOD_NAME})', fontsize=14)

line_ecg, = ax1.plot([], [], '-', linewidth=1, label='ECG')
ecg_scatter = ax1.scatter([], [], c='r', marker='x', label='R-peaks')
ax1.set_ylabel('ECG (mV)')
ax1.legend(loc='upper right')
ax1.grid(True)

line_ppg, = ax2.plot([], [], '-', linewidth=1, label='PPG (Red)')
ppg_scatter = ax2.scatter([], [], c='r', marker='o', label='Peaks')
trough_scatter = ax2.scatter([], [], c='b', marker='o', label='Troughs')
ax2.set_ylabel('PPG (a.u.)')
ax2.legend(loc='upper right')
ax2.grid(True)

bp_text = ax3.text(0.5, 0.75, "Estimated BP: --/-- mmHg",
                   ha='center', va='center', fontsize=16)
ptt_text = ax3.text(0.5, 0.45, "ptt: -- ms",
                    ha='center', va='center', fontsize=12)
hr_text = ax3.text(0.5, 0.20, "HR: -- bpm (inst), -- bpm (med)",
                   ha='center', va='center', fontsize=12)
ax3.axis('off')

for ax in (ax1, ax2):
    ax.set_xlim(0, time_window)

# =======================
# Helpers / Filters
# =======================
def butter_bandpass(lowcut, highcut, fs, order=2):
    nyq = 0.5 * fs
    low = max(0.0001, lowcut / nyq)
    high = min(0.9999, highcut / nyq)
    if low >= high:
        # fallback to a narrower, safe band
        low = 5 / nyq
        high = 15 / nyq
    b, a = butter(order, [low, high], btype='bandpass')
    return b, a

def bandpass_filter_ecg(x, fs):
    # ECG R energy ~5-15 Hz for fs=125; gentle order to avoid ringing
    b, a = butter_bandpass(5, 15, fs, order=2)
    try:
        return filtfilt(b, a, x)
    except Exception:
        return x

def moving_window_integral(x, win_samples):
    if win_samples <= 1:
        return x
    w = np.ones(win_samples) / win_samples
    return np.convolve(x, w, mode='same')

def robust_zscore(x):
    if len(x) == 0:
        return x
    med = np.median(x)
    mad = np.median(np.abs(x - med))
    scale = 1.4826 * mad if mad > 1e-9 else (np.std(x) if np.std(x) > 1e-9 else 1.0)
    return (x - med) / scale, med, scale

def record_to_csv(timestamp, method, sbp, dbp, hr_inst, hr_med, ts_ms):
    """Append a new record to the CSV file."""
    with open(CSV_FILENAME, 'a', newline='') as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow([
            timestamp,
            f"Method {method}: {METHOD_NAME}",
            f"{sbp:.1f}" if sbp is not None else "--",
            f"{dbp:.1f}" if dbp is not None else "--",
            f"{hr_inst:.1f}" if hr_inst is not None else "--",
            f"{hr_med:.1f}" if hr_med is not None else "--",
            f"{ts_ms:.1f}" if ts_ms is not None else "--",
            len(ecg_rpeaks),
            len(ppg_peaks),
            len(ppg_troughs)
        ])

# =======================
# ECG R-Peak Detection
# =======================
def detect_ecg_peaks_strong(ecg_signal, fs):
    """
    Pan-Tompkins-like detector with refinement.
    Returns indices of R-peaks within ecg_signal.
    """
    if len(ecg_signal) < int(1.0 * fs):
        return np.array([], dtype=int)

    ecg_bp = bandpass_filter_ecg(np.asarray(ecg_signal, dtype=float), fs)
    deriv = np.diff(ecg_bp, prepend=ecg_bp[0])
    squared = deriv * deriv
    mwi_win = max(1, int(0.15 * fs))
    mwi = moving_window_integral(squared, mwi_win)

    z, _, _ = robust_zscore(mwi)
    thr = max(0.5, np.percentile(z, 80))
    dist = max(1, int(0.25 * fs))  # 250 ms

    cand, _ = find_peaks(z, height=thr, distance=dist)
    if cand.size == 0:
        return cand

    # refine around bandpassed ECG
    refine = []
    search = max(1, int(0.10 * fs))
    for c in cand:
        i0 = max(0, c - search)
        i1 = min(len(ecg_bp) - 1, c + search)
        local_idx = i0 + int(np.argmax(ecg_bp[i0:i1 + 1]))
        refine.append(local_idx)

    peaks = np.unique(np.asarray(refine, dtype=int))

    z_ecg, _, _ = robust_zscore(ecg_bp)
    amp_gate = 0.8
    peaks = peaks[z_ecg[peaks] > amp_gate]

    if peaks.size > 1:
        keep = [peaks[0]]
        last = peaks[0]
        for p in peaks[1:]:
            if (p - last) >= dist:
                keep.append(p)
                last = p
        peaks = np.array(keep, dtype=int)

    return peaks

# =======================
# PPG feature detection
# =======================
def detect_ppg_features(ppg_signal):
    if len(ppg_signal) < 3:
        return np.array([], dtype=int), np.array([], dtype=int)
    peaks, _ = find_peaks(
        ppg_signal,
        prominence=max(1, PPG_PEAK_PROMINENCE),
        distance=MIN_PEAK_DISTANCE
    )
    troughs, _ = find_peaks(
        -ppg_signal,
        prominence=max(1, PPG_PEAK_PROMINENCE // 2),
        distance=MIN_PEAK_DISTANCE
    )
    return peaks, troughs

# =======================
# BP Estimation Method 3 Only
# =======================
def estimate_bp_from_models(t1, t2, ptt_samples, Fs=200_000):
    """
    `ts` is computed from ptt_samples/Fs (original draft equation).
    NOTE: We still validate `ts` before using results.
    """
    ptt = (ptt_samples / Fs) * 1000.0  # ms

    # Linear coefficients (placeholder/prior)
    a1_sbp, b1_sbp = -0.5, 164

    MBP_normal = 93.33

    # Method 3: Linear SBP + MBP DBP
    SBP1 = a1_sbp * ptt + b1_sbp
    DBP3 = 1.5 * (MBP_normal - (SBP1 / 3))

    return {
        "Method3": (SBP1, DBP3),
        "ts_ms": ptt
    }

# =======================
# Validation & housekeeping
# =======================
def validate_bp(SBP, DBP, ts_ms):
    """Physiological gates to reject artifacts."""
    if not np.isfinite(SBP) or not np.isfinite(DBP) or not np.isfinite(ts_ms):
        return None
    if not (80 <= SBP <= 200):
        return None
    if not (50 <= DBP <= 130):
        return None
    if DBP >= SBP:
        return None
    if not (50 <= ts_ms <= 300):  # ms
        return None
    return SBP, DBP, ts_ms

def prune_features_to_window(now_t):
    tmin = max(0.0, now_t - time_window * 1.2)
    for deq in (ecg_rpeaks, ppg_peaks, ppg_troughs):
        while deq and deq[0][0] < tmin:
            deq.popleft()

# =======================
# BP Estimation Function
# =======================
def estimate_bp():
    """Estimate BP from available ECG and PPG features"""
    if not ecg_rpeaks or not (ppg_peaks or ppg_troughs):
        return None, None, None, None, None

    # Use the most recent ECG R-peak
    ecg_time = ecg_rpeaks[-1][0]

    # Find the first PPG peak and trough after the ECG R-peak
    ppg_peak_time = next((tp for tp, _ in reversed(ppg_peaks) if tp >= ecg_time), None)
    ppg_trough_time = next((tt for tt, _ in reversed(ppg_troughs) if tt >= ecg_time), None)

    if ppg_peak_time is None or ppg_trough_time is None:
        return None, None, None, None, None

    # Calculate pulse transit time
    t1 = ppg_peak_time - ecg_time
    t2 = ppg_trough_time - ecg_time

    if (t2 - t1) <= 0:
        return None, None, None, None, None

    ptt_samples = int((t2 - t1) * FS * 1000)

    # Estimate BP
    results = estimate_bp_from_models(t1, t2, ptt_samples)
    method_key = "Method3"
    sbp, dbp = results[method_key]
    ts_ms = float(results['ts_ms'])

    # Validate results
    valid = validate_bp(float(sbp), float(dbp), float(ts_ms))
    if valid is not None:
        sbp, dbp, ts_ms = valid
        return sbp, dbp, ts_ms, t1, t2

    return None, None, None, None, None

# =======================
# Animation
# =======================
def init():
    line_ecg.set_data([], [])
    line_ppg.set_data([], [])
    ecg_scatter.set_offsets(np.empty((0, 2)))
    ppg_scatter.set_offsets(np.empty((0, 2)))
    trough_scatter.set_offsets(np.empty((0, 2)))
    bp_text.set_text("Estimated BP: --/-- mmHg")
    ptt_text.set_text("ptt: -- ms")
    hr_text.set_text("HR: -- bpm (inst), -- bpm (med)")
    # return all animated artists (texts included) so blit works
    return line_ecg, line_ppg, ecg_scatter, ppg_scatter, trough_scatter, bp_text, ptt_text, hr_text

def update(_frame):
    with buff_lock:
        if not time_data:
            # return same set of artists even when no data (so blit doesn't error)
            return line_ecg, line_ppg, ecg_scatter, ppg_scatter, trough_scatter, bp_text, ptt_text, hr_text
        t = np.array(time_data)
        ecg = np.array(ecg_data)
        ppg = np.array(ppg_red_data)  # Use red channel for PPG analysis

    now_t = t[-1]
    mask = t >= max(0.0, now_t - time_window)
    t_plot = t[mask]
    ecg_plot_raw = ecg[mask]
    ppg_plot = ppg[mask]

    # Robustly filter ECG for plotting and detection
    ecg_plot = bandpass_filter_ecg(ecg_plot_raw, FS)

    if t_plot.size > 0:
        # use absolute time values for plotting so axis limits and scatter align
        x = t_plot
        line_ecg.set_data(x, ecg_plot)
        line_ppg.set_data(x, ppg_plot)

        # --- Improved R-peak detection ---
        ecg_peaks_idx = detect_ecg_peaks_strong(ecg_plot, FS)

        # PPG features
        ppg_peaks_idx, ppg_troughs_idx = detect_ppg_features(ppg_plot)

        # Plot markers (indices -> absolute times)
        if ecg_peaks_idx.size > 0:
            ecg_scatter.set_offsets(np.column_stack((x[ecg_peaks_idx], ecg_plot[ecg_peaks_idx])))
        else:
            ecg_scatter.set_offsets(np.empty((0, 2)))

        if ppg_peaks_idx.size > 0:
            ppg_scatter.set_offsets(np.column_stack((x[ppg_peaks_idx], ppg_plot[ppg_peaks_idx])))
        else:
            ppg_scatter.set_offsets(np.empty((0, 2)))

        if ppg_troughs_idx.size > 0:
            trough_scatter.set_offsets(np.column_stack((x[ppg_troughs_idx], ppg_plot[ppg_troughs_idx])))
        else:
            trough_scatter.set_offsets(np.empty((0, 2)))

        with buff_lock:
            # Convert found indices -> global time coordinates
            for i in ecg_peaks_idx:
                ecg_rpeaks.append((t_plot[i], float(ecg_plot[i])))
                # update RR intervals/HR
                if len(ecg_rpeaks) >= 2:
                    rr = ecg_rpeaks[-1][0] - ecg_rpeaks[-2][0]
                    if 0.3 < rr < 2.5:  # (24-200 bpm)
                        rr_intervals.append(rr)

            # extend with lists (avoid generator edge-cases)
            ppg_peaks.extend([(t_plot[i], float(ppg_plot[i])) for i in ppg_peaks_idx])
            ppg_troughs.extend([(t_plot[i], float(ppg_plot[i])) for i in ppg_troughs_idx])
            prune_features_to_window(now_t)

            # ----- Heart rate text -----
            if len(rr_intervals) > 0:
                inst_hr = 60.0 / rr_intervals[-1]
                med_hr = 60.0 / np.median(list(rr_intervals)[-5:]) if len(rr_intervals) >= 3 else inst_hr
                hr_text.set_text(f"HR: {inst_hr:5.1f} bpm (inst), {med_hr:5.1f} bpm (med)")
            else:
                inst_hr = np.nan
                med_hr = np.nan
                hr_text.set_text("HR: -- bpm (inst), -- bpm (med)")

            # ----- BP estimation -----
            # Try to estimate BP
            sbp, dbp, ts_ms, t1, t2 = estimate_bp()

            if sbp is not None and dbp is not None:
                # Apply smoothing
                sbp_hist.append(sbp)
                dbp_hist.append(dbp)
                sbp_s = float(np.mean(sbp_hist))
                dbp_s = float(np.mean(dbp_hist))

                # Add to BP window for averaging
                bp_window.append((sbp_s, dbp_s))

                # Calculate mean of last 50 BP estimates
                if len(bp_window) >= 50:
                    sbp_values, dbp_values = zip(*list(bp_window)[-50:])
                    sbp_mean = np.mean(sbp_values)
                    dbp_mean = np.mean(dbp_values)
                else:
                    # Not enough values yet, use current value
                    sbp_mean, dbp_mean = sbp_s, dbp_s

                # Update text + console
                bp_text.set_text(f"Estimated BP: {sbp_mean:.1f}/{dbp_mean:.1f} mmHg")
                ptt_text.set_text(f"ptt: {ts_ms:.1f} ms")

                # Update Tkinter window
                if bp_window_root and bp_window_root.winfo_exists():
                    update_bp_window(sbp_mean, dbp_mean, med_hr if np.isfinite(med_hr) else inst_hr, ts_ms)

                # Record to CSV
                record_to_csv(
                    datetime.now().isoformat(),
                    SELECTED_METHOD,
                    sbp_s,
                    dbp_s,
                    inst_hr if np.isfinite(inst_hr) else None,
                    med_hr if np.isfinite(med_hr) else None,
                    ts_ms
                )

                if np.isfinite(med_hr):
                    print(f"[M{SELECTED_METHOD}] SBP: {sbp_mean:.1f}, DBP: {dbp_mean:.1f}, HR: {med_hr:.1f} bpm, ptt={ts_ms:.1f} ms")
                else:
                    print(f"[M{SELECTED_METHOD}] SBP: {sbp_mean:.1f}, DBP: {dbp_mean:.1f}, ptt={ts_ms:.1f} ms")
            else:
                # Keep the last valid BP values if available
                if len(bp_window) > 0:
                    sbp_mean, dbp_mean = bp_window[-1]
                    bp_text.set_text(f"Estimated BP: {sbp_mean:.1f}/{dbp_mean:.1f} mmHg")
                else:
                    bp_text.set_text("Estimated BP: --/-- mmHg")
                    ptt_text.set_text("ptt: -- ms")

        # Auto y-limits after we have plots
        if len(ecg_plot) > 5:
            ax1.set_ylim(np.min(ecg_plot) - 0.1, np.max(ecg_plot) + 0.1)
        if len(ppg_plot) > 5:
            ax2.set_ylim(np.min(ppg_plot) - 100, np.max(ppg_plot) + 100)
        # set x-limits in absolute time to match x (absolute times)
        ax1.set_xlim(max(0.0, now_t - time_window), now_t)
        ax2.set_xlim(max(0.0, now_t - time_window), now_t)

    # Return all animated artists (including texts) so they redraw with blit
    return line_ecg, line_ppg, ecg_scatter, ppg_scatter, trough_scatter, bp_text, ptt_text, hr_text

# =======================
# Serial Data Receiver (Raspberry Pi)
# =======================
def serial_receiver(stop_flag):
    """Receive data from MAX86150 via serial connection on Raspberry Pi"""
    print(f"Connecting to MAX86150 via serial: {SERIAL_PORT} @ {BAUD_RATE} baud")

    while not stop_flag[0]:
        try:
            # Open serial port
            ser = serial.Serial(
                port=SERIAL_PORT,
                baudrate=BAUD_RATE,
                timeout=1.0,
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE
            )
            print(f"Connected to {SERIAL_PORT}")

            buffer = bytearray()
            start_time = time.time()
            reconnect_count = 0

            # Discard any stale data in the buffer
            ser.reset_input_buffer()
            time.sleep(0.1)

            while not stop_flag[0]:
                try:
                    # Read available data from serial
                    if ser.in_waiting > 0:
                        data = ser.read(ser.in_waiting)
                        buffer += data

                    # Process packets
                    while len(buffer) >= PACKET_LEN:
                        start_idx = buffer.find(START_BYTES)
                        if start_idx == -1:
                            # No start sequence found, discard some bytes
                            buffer = buffer[-(PACKET_LEN - 1):] if len(buffer) > PACKET_LEN - 1 else buffer
                            break

                        if len(buffer) < start_idx + PACKET_LEN:
                            # Not enough data for a complete packet
                            break

                        packet = buffer[start_idx:start_idx + PACKET_LEN]
                        buffer = buffer[start_idx + PACKET_LEN:]

                        if packet[-2:] != END_BYTES:
                            continue

                        try:
                            # Parse the packet according to MAX86150 format
                            # Data format: [ECG_L, ECG_H, IR_L, IR_H, RED_L, RED_H]
                            ecg_mv = struct.unpack('<h', packet[5:7])[0] / 1000.0  # Convert to mV
                            ir_val = struct.unpack('<H', packet[7:9])[0]            # IR channel
                            red_val = struct.unpack('<H', packet[9:11])[0]          # Red channel
                        except struct.error:
                            continue

                        timestamp = time.time() - start_time
                        with buff_lock:
                            ecg_data.append(ecg_mv)
                            ppg_ir_data.append(ir_val)
                            ppg_red_data.append(red_val)
                            time_data.append(timestamp)

                except serial.SerialException as e:
                    print(f"Serial exception: {e}")
                    break
                except Exception as e:
                    print(f"Error: {e}")
                    break

                # Small sleep to prevent CPU hogging
                time.sleep(0.001)

            # Close serial port and attempt to reconnect
            ser.close()

            if stop_flag[0]:
                break

            # Exponential backoff for reconnection
            reconnect_count += 1
            wait_time = min(30, 2 ** reconnect_count)
            print(f"Reconnecting in {wait_time} seconds...")
            time.sleep(wait_time)

        except serial.SerialException as e:
            print(f"Serial connection error: {e}")
            if stop_flag[0]:
                break
            time.sleep(5)  # Wait before retrying
        except Exception as e:
            print(f"Connection error: {e}")
            if stop_flag[0]:
                break
            time.sleep(5)

    print("Serial receiver stopping...")

# =======================
# Main
# =======================
if __name__ == "__main__":
    print(f"Selected BP estimation method: {SELECTED_METHOD} ({METHOD_NAME})")
    print(f"Recording data to: {CSV_FILENAME}")
    print(f"Serial port: {SERIAL_PORT} @ {BAUD_RATE} baud")
    print("Ensure MAX86150 sensor is connected to Raspberry Pi serial port")

    # Start Tkinter window in a separate thread
    window_thread = Thread(target=run_window, daemon=True)
    window_thread.start()

    # Wait a moment for the window to initialize
    time.sleep(1)

    stop_flag = [False]
    serial_thread = Thread(target=serial_receiver, args=(stop_flag,), daemon=True)
    serial_thread.start()

    try:
        ani = animation.FuncAnimation(
            fig, update, init_func=init,
            interval=25, blit=True, cache_frame_data=False
        )
        plt.tight_layout()
        plt.show()
    except KeyboardInterrupt:
        pass
    finally:
        stop_flag[0] = True
        serial_thread.join(timeout=2.0)
        print("Exited cleanly.")
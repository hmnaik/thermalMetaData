# Thermal Camera Metadata Analysis

## Overview
This toolkit analyzes ASC metadata files from thermal camera recordings and links them to video frames.

## Quick Start

### Running the Analysis
```bash
# Activate virtual environment
cd D:\MBRP\MetaData
.\venv\Scripts\activate

# Run analysis
python analyze_thermal_metadata.py
```

Or run directly with:
```bash
.\venv\Scripts\python.exe analyze_thermal_metadata.py
```

## Output Files

### CSV Files
1. **metadata_timeline.csv** - Raw chronological log of every parameter change
   - Each row = one logged parameter
   - Columns: line_number, parameter, value, numeric_value

2. **metadata_structured.csv** - Frame-centric view with all metadata
   - Each row = one frame with all associated metadata
   - Use this for linking video frames to metadata
   - Key column: **IR_frameNum** (the frame number)

### Visualizations
1. **1_frame_timing_analysis.png** - Frame/GPS tick relationship (critical for sync)
   - Shows estimated FPS (~28.57 FPS)
   - Frame progression over time
   - Time intervals between frames

2. **2_temperature_scale_analysis.png** - Thermal scale ranges
   - IR_ScaleLow and IR_ScaleHigh over time
   - Dynamic range changes

3. **3_pantilt_analysis.png** - Pan-tilt position tracking
   - Camera orientation over time
   - Note: Pan/Tilt appear constant in your recording (7255/31484)

4. **4_zoom_focus_analysis.png** - Zoom and focus positions
   - Zoom changes from 880 to 65535
   - Focus position tracking

5. **5_gps_analysis.png** - GPS status information
   - Fix status, satellite count, latitude
   - Note: GPS appears to have no fix (GPS_Fix=0, GPS_Lat=0)

### Report
**frame_mapping_report.txt** - Detailed statistics and instructions

## Key Findings from Your Recording

- **Duration**: ~5 minutes (299.96 seconds)
- **Recording Date**: December 6, 2025, starting at 00:09:19
- **Frame Range**: 12023 to 19522 (7,499 frames total)
- **Estimated Frame Rate**: 28.57 FPS (median)
- **Total Metadata Records**: 2,579 unique frame entries
- **GPS Status**: No GPS fix (indoors or GPS not active)
- **Camera Position**: Static pan-tilt (7255, 31484)

## How to Link Video Frames to Metadata

### Method 1: Direct Frame Lookup
```python
import pandas as pd

# Load the structured CSV
df = pd.read_csv('analysis_output/metadata_structured.csv')

# Get metadata for frame 12500
frame_data = df[df['IR_frameNum'] == 12500]
print(frame_data)
```

### Method 2: Find Closest Frame
```python
import pandas as pd
import numpy as np

df = pd.read_csv('analysis_output/metadata_structured.csv')

# Find metadata for frame closest to 12500
target_frame = 12500
df['frame_diff'] = np.abs(df['IR_frameNum'] - target_frame)
closest = df.loc[df['frame_diff'].idxmin()]
print(f"Closest frame: {closest['IR_frameNum']}")
print(closest)
```

### Method 3: Time-based Lookup
```python
import pandas as pd

df = pd.read_csv('analysis_output/metadata_structured.csv')
df['GPS_Time_parsed'] = pd.to_datetime(df['GPS_Time_parsed'])

# Get all frames within a time range
start_time = pd.to_datetime('2025-12-06 00:10:00')
end_time = pd.to_datetime('2025-12-06 00:11:00')

frames_in_range = df[
    (df['GPS_Time_parsed'] >= start_time) &
    (df['GPS_Time_parsed'] <= end_time)
]
print(f"Found {len(frames_in_range)} frames in time range")
```

## Understanding the Parameters

### Frame & Timing
- **IR_frameNum**: Thermal camera frame number (use this as primary key)
- **GPS_tck**: GPS tick in milliseconds (use for timing)
- **GPS_Time**: Human-readable timestamp (YY-MM-DD,HH:MM:SS.mmm)

### Temperature Conversion
- **IR_ItoTscale**: Intensity to Temperature scale
- **IR_TtoImul**: Temperature to Intensity multiplier (200)
- **IR_ItoTadd**: Intensity to Temperature additive (3000)
- **IR_ScaleLow**: Lower bound of thermal scale display
- **IR_ScaleHigh**: Upper bound of thermal scale display

### Camera Settings
- **PanTilt_Pan**: Pan position (horizontal rotation)
- **PanTilt_Tilt**: Tilt position (vertical rotation)
- **IR_ZoomPos**: Zoom position (880 = zoomed out, 65535 = max zoom)
- **IR_FocusPos**: Focus motor position

### GPS Information
- **GPS_Lat**: GPS Latitude (0 = no fix)
- **GPS_SatNum**: Number of GPS satellites (0 in this recording)
- **GPS_Fix**: GPS fix status (0 = no fix, 1 = 2D fix, 2 = 3D fix)

## Example: Overlay Metadata on Video

```python
import cv2
import pandas as pd

# Load metadata
df = pd.read_csv('analysis_output/metadata_structured.csv')

# Open video
video = cv2.VideoCapture('test_ir_884.mp4')

frame_idx = 0
first_thermal_frame = df['IR_frameNum'].min()  # 12023

while video.isOpened():
    ret, frame = video.read()
    if not ret:
        break

    # Calculate thermal frame number
    # Assuming video starts at thermal frame 12023
    thermal_frame_num = first_thermal_frame + frame_idx

    # Get metadata for this frame
    metadata = df[df['IR_frameNum'] == thermal_frame_num]

    if not metadata.empty:
        # Extract values
        gps_time = metadata.iloc[0]['GPS_Time']
        temp_low = metadata.iloc[0]['IR_ScaleLow']
        temp_high = metadata.iloc[0]['IR_ScaleHigh']

        # Overlay on frame
        text = f"Frame: {thermal_frame_num} | Time: {gps_time}"
        text2 = f"Temp Range: {temp_low:.1f} to {temp_high:.1f}"
        cv2.putText(frame, text, (10, 30), cv2.FONT_HERSHEY_SIMPLEX,
                   0.7, (255, 255, 255), 2)
        cv2.putText(frame, text2, (10, 60), cv2.FONT_HERSHEY_SIMPLEX,
                   0.7, (255, 255, 255), 2)

    cv2.imshow('Frame', frame)
    if cv2.waitKey(25) & 0xFF == ord('q'):
        break

    frame_idx += 1

video.release()
cv2.destroyAllWindows()
```

## Dependencies
- pandas
- matplotlib
- seaborn
- numpy

Install with:
```bash
pip install -r requirements.txt
```

## Notes
- The first thermal frame (12023) may not correspond to video frame 0 - you'll need to determine the offset
- Some frames may not have all metadata fields populated
- GPS appears inactive in this recording (all GPS values are 0)
- The camera appears to be in a fixed position (constant pan-tilt values)

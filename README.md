# Thermal Camera Metadata Analysis

## Overview
This toolkit analyzes ASC metadata files from thermal camera recordings and links them to video frames. All scripts now support command-line arguments for easy configuration and portability.

## Quick Start

### All-in-One Processing (Recommended)

Process everything with a single command:
```bash
python process_thermal_video.py video.mp4.asc video.mp4
```

This runs the complete pipeline:
1. Analyzes the ASC metadata file
2. Creates frame-by-frame timeline with interpolated timestamps
3. Generates video with timestamp overlays

**Examples:**
```bash
# Basic usage - outputs to analysis_output/ directory
python process_thermal_video.py test_ir_884.mp4.asc test_ir_884.mp4

# Custom output directory
python process_thermal_video.py video.mp4.asc video.mp4 -o ./my_output

# Custom output video name with preview
python process_thermal_video.py video.mp4.asc video.mp4 --output-video final.mp4 --preview

# Skip visualization plots for faster processing
python process_thermal_video.py video.mp4.asc video.mp4 --skip-visualizations
```

**Options:**
- `-o, --output-dir`: Directory for analysis files and output video (default: analysis_output)
- `--output-video`: Custom path for output video (default: saved in output-dir as <input>_timestamped.mp4)
- `--offset`: Thermal frame offset (auto-detected if not specified)
- `--preview`: Show preview window during processing
- `--skip-visualizations`: Skip generating plots (faster)

**Help:**
```bash
python process_thermal_video.py --help
```

---

### Individual Steps (Advanced)

For more control, you can run each step separately:

#### 1. Analyze Metadata
Extract and analyze thermal camera metadata from ASC files:
```bash
python analyze_thermal_metadata.py input.asc [-o output_dir]
```

**Example:**
```bash
python analyze_thermal_metadata.py test_ir_884.mp4.asc
python analyze_thermal_metadata.py test_ir_884.mp4.asc -o ./my_output
```

**Help:**
```bash
python analyze_thermal_metadata.py --help
```

### 2. Create Frame Timeline
Generate a frame-by-frame timeline with interpolated timestamps:
```bash
python create_frame_timeline.py metadata_structured.csv -v video.mp4 [-o output.csv]
```

**Example:**
```bash
# Auto-detect video properties
python create_frame_timeline.py analysis_output/metadata_structured.csv -v test_ir_884.mp4

# Manual frame count
python create_frame_timeline.py analysis_output/metadata_structured.csv --frames 7498 --offset 12023

# Custom output path
python create_frame_timeline.py analysis_output/metadata_structured.csv -v video.mp4 -o timeline.csv
```

**Help:**
```bash
python create_frame_timeline.py --help
```

### 3. Overlay Timestamps on Video
Add timestamp overlays to your thermal video:
```bash
python overlay_timestamps.py input.mp4 timeline.csv output.mp4 [--preview]
```

**Example:**
```bash
python overlay_timestamps.py test_ir_884.mp4 frame_by_frame_timeline.csv output_timestamped.mp4
python overlay_timestamps.py test_ir_884.mp4 timeline.csv output.mp4 --preview
```

**Help:**
```bash
python overlay_timestamps.py --help
```

## Complete Workflow Examples

### Easy Way (All-in-One)
```bash
# Single command does everything!
python process_thermal_video.py video.mp4.asc video.mp4
```

### Advanced Way (Individual Steps)
```bash
# Step 1: Analyze the ASC metadata file
python analyze_thermal_metadata.py video.mp4.asc -o analysis_output

# Step 2: Create frame-by-frame timeline (auto-detect from video)
python create_frame_timeline.py analysis_output/metadata_structured.csv -v video.mp4 -o analysis_output/timeline.csv

# Step 3: Overlay timestamps on video
python overlay_timestamps.py video.mp4 analysis_output/timeline.csv video_timestamped.mp4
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

## Command-Line Options

All scripts support `--help` for detailed usage information:

```bash
python process_thermal_video.py --help      # All-in-one pipeline
python analyze_thermal_metadata.py --help   # Step 1: Analyze ASC
python create_frame_timeline.py --help      # Step 2: Create timeline
python overlay_timestamps.py --help         # Step 3: Overlay video
```

## How to Link Video Frames to Metadata

The toolkit uses a three-step process:
1. **analyze_thermal_metadata.py** creates `metadata_structured.csv` with metadata indexed by thermal frame
2. **create_frame_timeline.py** generates `frame_by_frame_timeline.csv` with one row per video frame
3. **overlay_timestamps.py** uses the timeline to add overlays to your video

### Python API Examples

If you want to work with the data programmatically:

#### Method 1: Direct Frame Lookup
```python
import pandas as pd

# Load the structured CSV
df = pd.read_csv('metadata_structured.csv')

# Get metadata for frame 12500
frame_data = df[df['IR_frameNum'] == 12500]
print(frame_data)
```

#### Method 2: Find Closest Frame
```python
import pandas as pd
import numpy as np

df = pd.read_csv('metadata_structured.csv')

# Find metadata for frame closest to 12500
target_frame = 12500
df['frame_diff'] = np.abs(df['IR_frameNum'] - target_frame)
closest = df.loc[df['frame_diff'].idxmin()]
print(f"Closest frame: {closest['IR_frameNum']}")
print(closest)
```

#### Method 3: Use Frame Timeline
```python
import pandas as pd

# Load the frame-by-frame timeline
timeline = pd.read_csv('frame_by_frame_timeline.csv')

# Get metadata for video frame 100
frame_data = timeline[timeline['video_frame'] == 100]
print(frame_data[['video_frame', 'thermal_frame', 'interpolated_time_readable']])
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

## Key Features

### All-in-One Processing
- **process_thermal_video.py**: Single command to run the complete pipeline
- Automatically chains all three processing steps
- Auto-detects video properties and thermal frame offset
- Optional preview mode and configurable output paths

### Improved Accessibility
- **Command-line Arguments**: All scripts accept arguments - no need to edit code
- **Auto-detection**: Video properties can be detected automatically
- **Flexible Paths**: Work with any file paths, not hardcoded locations
- **Help Documentation**: Use `--help` flag for detailed usage instructions
- **Better Error Messages**: Clear guidance when files are missing or invalid
- **Portable**: No hardcoded paths - works on any system

### Interpolated Timestamps
The toolkit uses linear interpolation between GPS timestamps to provide smooth, per-frame timing information even when metadata is logged sporadically.

**How it works:**
1. **GPS Tick Interpolation**: Linearly interpolates GPS tick values (millisecond counter) between logged frames
2. **Timestamp Calculation**: Converts interpolated ticks to precise timestamps using a reference point
3. **Metadata Forward Fill**: Propagates camera settings (zoom, temperature scale) until they change

See [INTERPOLATION_LOGIC.md](INTERPOLATION_LOGIC.md) for detailed explanation with examples.

### Modular Design
- Use the all-in-one script for convenience
- Or run individual steps for more control
- Import functions from any script for custom workflows

## Dependencies
- pandas
- matplotlib
- seaborn
- numpy
- opencv-python (cv2)

Install with:
```bash
pip install -r requirements.txt
```

## Notes
- The thermal frame offset is now auto-detected from metadata (minimum IR_frameNum)
- Video frame count can be auto-detected using the `--video-file` option
- Some frames may not have all metadata fields populated
- GPS data depends on recording conditions (may be 0 if indoors or GPS inactive)
- All scripts return proper exit codes (0 for success, 1 for errors)

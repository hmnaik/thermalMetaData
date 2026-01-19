# Thermal Camera Metadata Processing

Compact toolkit for processing IR (thermal) and VIS (visual) camera metadata with frame-level timestamps and GPS synchronization. Designed for batch processing of large video collections (100s of videos).

## Quick Start

```bash
# Install dependencies
pip install -r requirements.txt

# Process single IR video
python process_ir_video.py video.mp4.asc video.mp4

# Process single VIS video
python process_vis_video.py video.mp4.asc video.mp4

# Batch process directory (recommended for large collections)
python batch_process.py data/ --format csv
```

## Why Separate IR and VIS Processing?

**Critical:** IR and VIS videos use fundamentally different frame-to-metadata mapping strategies.

| Aspect | IR (Thermal) | VIS (Visual) |
|--------|--------------|--------------|
| **Frame Numbers** | IR_frameNum aligns with video frames | VIS_frameNum is sparse logging counter |
| **Metadata Coverage** | ~100% of frames logged | ~40% of frames logged |
| **Mapping Strategy** | Frame-number based | Time-based via GPS ticks |
| **Logging Frequency** | Most frames (~2-3 frame gaps) | Sparse (~10fps for 25fps video) |

**Example (test_vis_2.mp4):**
- Video: 1225 frames at 25 fps
- Metadata: 409 VIS_frameNum entries (33% coverage)
- Missing: 816 frames (67%)

**Solution:**
- **IR:** Direct frame mapping (video_frame_0 = IR_frameNum_min)
- **VIS:** Time-based GPS tick mapping (ignore VIS_frameNum, use GPS_tck as ground truth)

## Processing Scripts

### Individual Video Processing

Process single videos with full metadata extraction and optional timestamp overlay.

**process_ir_video.py** - IR (Thermal) videos
```bash
# Basic usage
python process_ir_video.py video.mp4.asc video.mp4

# Options
python process_ir_video.py video.mp4.asc video.mp4 \
  -o ./output \          # Custom output directory
  --no-overlay \         # Skip video overlay (faster)
  --preview              # Show preview while processing
```

**process_vis_video.py** - VIS (Visual) videos
```bash
# Same options as IR
python process_vis_video.py video.mp4.asc video.mp4 [options]
```

**Output files:**
- `ir_metadata.csv` / `vis_metadata.csv` - Full ASC metadata (all fields)
- `ir_timeline.csv` / `vis_timeline.csv` - Compact frame-by-frame timeline
- `*_timestamped.mp4` - Video with timestamp overlay (optional)

### Batch Processing (Recommended for Large Collections)

Process 100s of videos efficiently without generating overlay videos.

```bash
# CSV format (recommended)
python batch_process.py data/ --format csv

# Parquet format (smaller files, requires pyarrow/fastparquet)
python batch_process.py data/ --format parquet

# Both formats
python batch_process.py data/ --format both

# Additional options
python batch_process.py data/ \
  -o processed/ \        # Custom output directory
  --type IR \            # Process only IR videos
  --pattern "flight1*" \ # Filename pattern filter
  --resume \             # Skip already processed videos
  --no-recursive         # Current directory only
```

**Output structure:**
```
data_batch_output/
├── Exp1_L1/
│   ├── test_ir_0.csv         # Compact per-video timeline
│   └── test_ir_1.csv
├── Exp2_L1/
│   ├── test_ir_2.csv
│   └── test_vis_2.csv
├── batch_index.csv           # Master index (all videos)
└── batch_summary.txt         # Processing report
```

**Features:**
- Recursive directory scanning (maintains folder structure)
- Auto-detects IR/VIS from filename
- Detects paired IR/VIS videos (same base name)
- Compact output (70% smaller than full metadata)
- Resume capability for interrupted processing
- Detailed error reporting

## Timeline Format (NEW)

All scripts now produce consistent compact timelines with interpolation tracking.

**IR Timeline Columns:**
```
video_frame, IR_frameNum, timestamp, is_interpolated, elapsed_sec, GPS_tck,
temp_low, temp_high, GPS_lat, GPS_lon, GPS_fix, zoom, focus, pan, tilt
```

**VIS Timeline Columns:**
```
video_frame, timestamp, is_interpolated, elapsed_sec, GPS_tck,
GPS_lat, GPS_lon, GPS_fix, zoom, focus, pan, tilt
```

**Key Fields:**
- `timestamp` - ISO format with millisecond precision (YYYY-MM-DD HH:MM:SS.fff)
- `is_interpolated` - **NEW:** Boolean flag indicating if frame data is interpolated (True) or from actual ASC record (False)
- `elapsed_sec` - Seconds from video start
- `GPS_tck` - GPS tick in milliseconds (ground truth for time mapping)
- `temp_low`, `temp_high` - Temperature range (IR only, critical for thermal analysis)
- `GPS_fix` - GPS quality (0=no fix, 2=2D, 3=3D)

**Interpolation Stats:**
- IR videos: ~36% actual ASC data, ~64% interpolated
- VIS videos: ~0.08% actual, ~99.92% time-interpolated (by design)

## How It Works

### IR Processing (Frame-Based)
1. Parse ASC file → Extract IR_frameNum + metadata
2. Map video frames to IR_frameNum (frame 0 = min IR_frameNum)
3. Mark actual vs interpolated frames (is_interpolated flag)
4. Interpolate GPS ticks linearly between logged frames
5. Convert GPS ticks to timestamps: `timestamp = ref_time + (GPS_tck - ref_tick) / 1000`
6. Forward-fill camera settings (zoom, focus, temperature scale)

### VIS Processing (Time-Based)
1. Parse ASC file → Extract GPS_tck + metadata (ignore VIS_frameNum)
2. Calculate video frame timestamp: `t = frame / fps`
3. Map frame to GPS tick: `GPS_tck = start_tick + (t * 1000)`
4. Mark frames as interpolated (VIS_frameNum ignored)
5. Find nearest metadata by GPS tick
6. Forward-fill camera settings

### Timestamp Interpolation Logic

**GPS_tck is the ground truth for all time calculations.**

**Algorithm:**
1. **Anchor point:** Use first frame with both GPS_Time and GPS_tck as reference
   ```
   ref_time = "2026-01-01 08:35:11.241"
   ref_tick = 836657 ms
   ```

2. **Interpolate GPS ticks:** Linear interpolation fills gaps between logged values
   ```
   Frame 0: GPS_tck = 836657 (actual)
   Frame 1: GPS_tck = 836688 (interpolated)
   Frame 2: GPS_tck = 836719 (interpolated)
   Frame 3: GPS_tck = 836750 (actual)
   ```

3. **Calculate timestamps:** Convert tick offset to time
   ```
   timestamp[frame] = ref_time + (GPS_tck[frame] - ref_tick) / 1000
   ```

**Why GPS_tck instead of GPS_Time?**
- GPS_tck logged ~10x more frequently (every 2-3 frames)
- Numeric format enables precise interpolation
- Monotonic progression (always increases)
- GPS_Time used ONLY as anchor point

**Accuracy:** Better than 1ms precision for frames near logged metadata.

## Loading Results

```python
import pandas as pd

# Load individual processing output
df = pd.read_csv('test_ir_2_output/ir_timeline.csv')

# Load batch processing output
df = pd.read_csv('batch_output/test_ir_2.csv')
# or with parquet (smaller, faster)
df = pd.read_parquet('batch_output/test_ir_2.parquet')

# Load master index
index = pd.read_csv('batch_output/batch_index.csv')

# Find paired videos
paired = index[index['pair_id'].notna()]

# Filter actual ASC data only (no interpolation)
actual_data = df[df['is_interpolated'] == False]

# Filter by GPS quality
good_gps = df[df['GPS_fix'] == 3]  # 3D fix only
```

## GPS Fields

**All videos:**
- `GPS_tck` - Millisecond counter (ground truth time)
- `GPS_Time` - Human-readable timestamp (YY-MM-DD,HH:MM:SS.mmm)
- `GPS_lat` - Latitude in degrees
- `GPS_lon` - Longitude in degrees (derived from GPS_Long in ASC)
- `GPS_fix` - Fix status (0=none, 2=2D, 3=3D)

**Note:** GPS_Long in ASC is renamed to GPS_lon for consistency. Both latitude and longitude are included in all outputs.

## Test Data

```
testdata/
├── test_ir_2.mp4          # Thermal video (1359 frames, 54s)
├── test_ir_2.mp4.asc      # Thermal metadata
├── test_vis_2.mp4         # Visual video (1225 frames, 49s)
└── test_vis_2.mp4.asc     # Visual metadata
```

**Test both processing modes:**
```bash
# Individual processing
python process_ir_video.py testdata/test_ir_2.mp4.asc testdata/test_ir_2.mp4 --no-overlay
python process_vis_video.py testdata/test_vis_2.mp4.asc testdata/test_vis_2.mp4 --no-overlay

# Batch processing
python batch_process.py testdata --format csv
```

## Diagnostic Tools

**diagnose_vis_frames.py** - Analyze VIS frame alignment issues
```bash
python diagnose_vis_frames.py testdata/test_vis_2.mp4 testdata/test_vis_2.mp4.asc
```

Shows why VIS_frameNum can't be used for frame mapping (sparse coverage, duplicates).

## Performance

**Batch processing (testdata/):**
- Speed: ~2 videos/second (1359-1225 frames each)
- Memory: Minimal (one video at a time)
- Parquet: 53KB (IR), 50KB (VIS) - 70% smaller than CSV
- CSV: 178KB (IR), 143KB (VIS)

**Estimated for 100 videos:**
- Processing time: ~50 seconds
- Output size: ~5 MB (Parquet), ~17 MB (CSV)

## Dependencies

```bash
pip install pandas numpy opencv-python pyarrow fastparquet matplotlib seaborn
```

Or use requirements file:
```bash
pip install -r requirements.txt
```

**Required:**
- `pandas`, `numpy` - Data processing
- `opencv-python` - Video processing
- `matplotlib`, `seaborn` - Visualization (diagnostic tools)

**Optional (for batch processing):**
- `pyarrow` - Parquet format support (recommended)
- `fastparquet` - Alternative Parquet engine

## Legacy Files

The following files are kept for reference but superseded by compact scripts:
- `analyze_thermal_metadata.py` - Integrated into process_ir/vis_video.py
- `create_frame_timeline.py` - Integrated into process_ir/vis_video.py
- `overlay_timestamps.py` - Integrated into process_ir/vis_video.py
- `process_thermal_video.py` - Replaced by separate IR/VIS scripts

## Common Use Cases

### 1. Batch Process Large Collection
```bash
# Process all videos, extract compact metadata
python batch_process.py /path/to/videos --format csv

# Review batch summary
cat batch_output/batch_summary.txt

# Check for errors/anomalies
grep -i error batch_output/batch_index.csv
```

### 2. Generate Overlay Video for Specific File
```bash
# After batch processing, create overlay for flagged video
python process_ir_video.py original/video.mp4.asc original/video.mp4
```

### 3. AI/ML Data Preparation
```python
import pandas as pd

# Load compact timeline for training
df = pd.read_parquet('batch_output/video.parquet')

# Use only actual (non-interpolated) data
actual = df[df['is_interpolated'] == False]

# Filter by GPS quality
good_gps = df[df['GPS_fix'] >= 2]  # 2D or 3D fix

# Extract features
features = df[['temp_low', 'temp_high', 'zoom', 'GPS_lat', 'GPS_lon']]
```

### 4. Time Synchronization Between IR and VIS
```python
import pandas as pd

# Load paired videos
ir = pd.read_csv('batch_output/test_ir_2.csv')
vis = pd.read_csv('batch_output/test_vis_2.csv')

# Both use GPS_tck for synchronization
# Find closest VIS frame for each IR frame
import numpy as np
vis['GPS_tck_rounded'] = vis['GPS_tck'].round()
ir['GPS_tck_rounded'] = ir['GPS_tck'].round()

# Merge on GPS tick
synced = ir.merge(vis, on='GPS_tck_rounded', how='inner', suffixes=('_ir', '_vis'))
```

## Notes

- **Folder structure preserved:** Batch output maintains source directory hierarchy
- **Millisecond precision:** Timestamps formatted as YYYY-MM-DD HH:MM:SS.fff
- **Interpolation transparency:** is_interpolated flag shows data provenance
- **GPS_tck critical:** Essential for time mapping and pair synchronization
- **Temperature range (IR):** temp_low/temp_high define thermal display scale
- **Paired recordings:** Videos with same base name captured simultaneously
- **Overlay generation:** Batch processing skips overlays for speed; generate separately for flagged videos

## Troubleshooting

**Error: "Unable to find a usable engine: 'pyarrow', 'fastparquet'"**
- Solution: Install parquet support: `pip install pyarrow fastparquet`
- Or use CSV format: `--format csv`

**Error: "moov atom not found"**
- Video file corrupted, batch processor will log and continue

**Large gaps in interpolation:**
- Check metadata logging frequency in ASC file
- Use is_interpolated flag to filter actual data only

**GPS coordinates all zero:**
- Recording made indoors or before GPS fix acquired
- Check GPS_fix column (0 = no fix)

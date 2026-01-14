# Thermal Camera Metadata Processing

## Overview
Compact toolkit for processing IR (thermal) and VIS (visual) camera metadata and overlaying timestamps on videos.

**Important:** IR and VIS videos use different frame mapping strategies (see [VIS_IR_DIFFERENCE.md](VIS_IR_DIFFERENCE.md)).

## Quick Start

### IR (Thermal) Videos
```bash
python process_ir_video.py testdata/test_ir_2.mp4.asc testdata/test_ir_2.mp4
```

### VIS (Visual) Videos
```bash
python process_vis_video.py testdata/test_vis_2.mp4.asc testdata/test_vis_2.mp4
```

Both automatically create output directory as `<video_name>_output/`

## Why Separate Scripts?

**IR and VIS videos require different processing:**

| Aspect | IR (Thermal) | VIS (Visual) |
|--------|--------------|--------------|
| Frame Mapping | Frame-number based | Time-based |
| IR_frameNum/VIS_frameNum | Aligns with video frames | Sparse logging counter |
| Metadata Coverage | ~100% of frames | ~40% of frames |
| Processing Strategy | Direct frame mapping | GPS tick interpolation |

**Example (test_vis_2.mp4):**
- Video: 1225 frames at 25 fps (49 seconds)
- Metadata: 409 VIS_frameNum entries (9.5 fps logging)
- Missing: 816 frames (67%)

**Solution:** VIS uses GPS ticks as ground truth, ignores VIS_frameNum.

See [VIS_IR_DIFFERENCE.md](VIS_IR_DIFFERENCE.md) for details.

## Usage

### process_ir_video.py
```bash
# Basic
python process_ir_video.py video.mp4.asc video.mp4

# Custom output directory
python process_ir_video.py video.mp4.asc video.mp4 -o ./output

# Skip video overlay (metadata only)
python process_ir_video.py video.mp4.asc video.mp4 --no-overlay

# Show preview while processing
python process_ir_video.py video.mp4.asc video.mp4 --preview
```

### process_vis_video.py
Same options as IR:
```bash
python process_vis_video.py video.mp4.asc video.mp4 [options]
```

## Output Files

### IR Output Directory (`test_ir_2_output/`)
- `ir_metadata.csv` - Structured metadata indexed by IR_frameNum
- `ir_timeline.csv` - Frame-by-frame timeline (one row per video frame)
- `test_ir_2_timestamped.mp4` - Video with timestamp overlay (optional)

### VIS Output Directory (`test_vis_2_output/`)
- `vis_metadata.csv` - Structured metadata (sparse VIS_frameNum)
- `vis_timeline.csv` - Frame-by-frame timeline (time-based mapping)
- `test_vis_2_timestamped.mp4` - Video with timestamp overlay (optional)

## Test Data

```
testdata/
├── test_ir_2.mp4          # Thermal video
├── test_ir_2.mp4.asc      # Thermal metadata
├── test_vis_2.mp4         # Visual video
└── test_vis_2.mp4.asc     # Visual metadata
```

Test both:
```bash
python process_ir_video.py testdata/test_ir_2.mp4.asc testdata/test_ir_2.mp4
python process_vis_video.py testdata/test_vis_2.mp4.asc testdata/test_vis_2.mp4
```

## How It Works

### IR Processing
1. Parse ASC file → Extract IR_frameNum + metadata
2. Map video frames to IR_frameNum (offset = min IR_frameNum)
3. Interpolate GPS ticks between logged frames
4. Convert GPS ticks to timestamps
5. Forward-fill camera settings (zoom, temperature)
6. Overlay timestamps on video

### VIS Processing
1. Parse ASC file → Extract GPS_tck + metadata (ignore VIS_frameNum)
2. Calculate video frame timestamps: `t = frame / fps`
3. Map frame timestamp to GPS tick: `GPS_tick = start_tick + (t * 1000)`
4. Find nearest metadata by GPS tick
5. Interpolate GPS ticks for smooth timing
6. Forward-fill camera settings
7. Overlay timestamps on video

## Key Metadata Fields

### Common (Both IR and VIS)
- `GPS_tck` - GPS tick in milliseconds (ground truth time)
- `GPS_Time` - Timestamp (YY-MM-DD,HH:MM:SS.mmm)
- `GPS_Lat`, `GPS_Lon` - GPS coordinates
- `PanTilt_Pan`, `PanTilt_Tilt` - Camera position

### IR-Specific
- `IR_frameNum` - Thermal frame number (aligns with video)
- `IR_ScaleLow`, `IR_ScaleHigh` - Temperature scale range
- `IR_ZoomPos`, `IR_FocusPos` - Zoom/focus position

### VIS-Specific
- `VIS_frameNum` - Metadata logging counter (sparse, not video frame)
- `VIS_ZoomPos`, `VIS_FocusPos` - Zoom/focus position

## Diagnostic Tools

Check VIS frame alignment:
```bash
python diagnose_vis_frames.py testdata/test_vis_2.mp4 testdata/test_vis_2.mp4.asc
```

## Batch Processing (100s of Videos)

Process large collections efficiently - extracts compact frame-level metadata without generating overlay videos.

### Quick Start
```bash
# Process all videos recursively (default: Parquet format)
python batch_process.py data/

# CSV format
python batch_process.py data/ --format csv

# Both formats
python batch_process.py data/ --format both
```

### Features
- **Recursive scanning** - Finds all .mp4 + .asc pairs in subdirectories
- **Auto-detection** - Identifies IR/VIS from filename
- **Pair detection** - Links IR/VIS videos captured together
- **Compact output** - 70% smaller than full CSV (~50KB vs 180KB per video)
- **Continue on error** - Processes all videos even if some fail
- **Resume capability** - Skip already processed videos with `--resume`

### Output Files

```
data_batch_output/
├── video1_ir.parquet          # Compact metadata (Parquet)
├── video1_vis.parquet
├── video2_ir.parquet
├── batch_index.csv            # Master index (all videos)
└── batch_summary.txt          # Processing report
```

### Compact Metadata Columns

**IR videos:** video_frame, IR_frameNum, timestamp, elapsed_sec, GPS_tck, GPS_lat, GPS_lon, GPS_fix, temp_low, temp_high, zoom, focus, pan, tilt

**VIS videos:** video_frame, timestamp, elapsed_sec, GPS_tck, GPS_lat, GPS_lon, GPS_fix, zoom, focus, pan, tilt

**GPS_tck included** - Essential for time mapping validation

### Usage Examples

```bash
# Basic batch processing
python batch_process.py data/

# Custom output directory
python batch_process.py data/ -o processed/

# Process only IR videos
python batch_process.py data/ --type IR

# Process only VIS videos
python batch_process.py data/ --type VIS

# Pattern matching
python batch_process.py data/ --pattern "flight1*"

# Resume (skip already processed)
python batch_process.py data/ --resume

# Non-recursive (current dir only)
python batch_process.py data/ --no-recursive
```

### Loading Batch Results

```python
import pandas as pd

# Load compact metadata
df = pd.read_parquet('video_ir.parquet')
# or
df = pd.read_csv('video_ir.csv')

# Load master index
index = pd.read_csv('batch_index.csv')

# Find paired videos
paired = index[index['pair_id'].notna()]
```

### Generate Overlay Videos Later

From batch output, select specific videos for detailed analysis:

```bash
# Generate overlay for specific video
python process_ir_video.py original/video_ir.mp4.asc original/video_ir.mp4
python process_vis_video.py original/video_vis.mp4.asc original/video_vis.mp4
```

### Performance

**Test results (testdata/):**
- Parquet: 53KB (IR), 50KB (VIS) - **70% smaller than CSV**
- Speed: ~2 videos/second (1359-1225 frames each)
- Memory: Minimal (processes one video at a time)

**Estimated for 100 videos:**
- ~50 seconds processing time
- ~5 MB total output (Parquet)
- ~17 MB total output (CSV)

## Dependencies
```bash
pip install pandas numpy opencv-python pyarrow
```

Or:
```bash
pip install -r requirements.txt
```

**Note:** `pyarrow` is required for Parquet format in batch processing.

## Notes

- **IR videos:** Frame numbers in metadata match video frames closely
- **VIS videos:** Frame numbers in metadata are sparse - use time-based mapping
- **Paired recordings:** Videos with same name (test_ir_2, test_vis_2) are captured simultaneously
- **GPS ticks:** Ground truth for time synchronization across both video types
- **Overlay video:** Generated by default, use `--no-overlay` to skip

## Legacy Files

The following files are kept for reference but replaced by compact scripts:
- `analyze_thermal_metadata.py` - Now integrated in process_ir/vis_video.py
- `create_frame_timeline.py` - Now integrated in process_ir/vis_video.py
- `overlay_timestamps.py` - Now integrated in process_ir/vis_video.py
- `process_thermal_video.py` - Replaced by separate IR/VIS scripts

## Documentation

- [VIS_IR_DIFFERENCE.md](VIS_IR_DIFFERENCE.md) - Why IR and VIS need different processing
- [INTERPOLATION_LOGIC.md](INTERPOLATION_LOGIC.md) - GPS tick interpolation details (IR)
- [GPS_FIELDS_NOTE.md](GPS_FIELDS_NOTE.md) - GPS field naming conventions

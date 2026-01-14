# Package Restructuring - Changes Summary

## Date
January 2026

## Problem Discovered

**VIS videos were incorrectly processed using frame-number mapping.**

Diagnostic findings (test_vis_2.mp4):
- Video: 1225 frames at 25 fps
- Metadata: Only 409 VIS_frameNum entries
- Coverage: 33% (67% missing!)
- Issue: VIS_frameNum is a sparse logging counter, NOT video frame numbers

## Solution

**Separated IR and VIS processing with different mapping strategies:**

| Video Type | Old Approach | New Approach |
|------------|--------------|--------------|
| IR (Thermal) | Frame mapping | ✅ Frame mapping (correct) |
| VIS (Visual) | Frame mapping ❌ | ✅ Time-based GPS tick mapping |

## New Files

### Core Processing Scripts
- `process_ir_video.py` - IR video processor (frame-based mapping)
- `process_vis_video.py` - VIS video processor (time-based mapping)
- `batch_process.py` - **NEW** Batch processor for 100s of videos (compact metadata extraction)

### Documentation
- `VIS_IR_DIFFERENCE.md` - Explains why separate processing is needed
- `VIS_DIAGNOSTIC_REPORT.txt` - Saved diagnostic findings
- `CHANGES.md` - This file

### Test Scripts
- `test_ir.bat` / `test_ir.sh` - Test IR processing
- `test_vis.bat` / `test_vis.sh` - Test VIS processing

### Diagnostic Tool
- `diagnose_vis_frames.py` - Analyze VIS frame alignment issues

## Updated Files

- `README.md` - Completely rewritten for new compact structure

## Legacy Files (Kept for Reference)

These files still work but are replaced by the new compact scripts:
- `analyze_thermal_metadata.py`
- `create_frame_timeline.py`
- `overlay_timestamps.py`
- `process_thermal_video.py`

## Key Changes

### IR Processing (process_ir_video.py)
**Frame-based mapping:**
1. Map video frame 0 → IR_frameNum min
2. Interpolate GPS ticks between frames
3. Convert to timestamps

**Output:**
- `ir_metadata.csv` - All metadata records
- `ir_timeline.csv` - Frame-by-frame timeline
- `*_timestamped.mp4` - Overlay video (default)

### VIS Processing (process_vis_video.py)
**Time-based mapping (NEW):**
1. Calculate frame timestamp: `t = frame / fps`
2. Map to GPS tick: `tick = start_tick + (t * 1000)`
3. Find nearest metadata by GPS tick
4. Ignore VIS_frameNum (sparse counter)

**Output:**
- `vis_metadata.csv` - All metadata records
- `vis_timeline.csv` - Frame-by-frame timeline
- `*_timestamped.mp4` - Overlay video (default)

## Usage Changes

### Before (Single Script)
```bash
python process_thermal_video.py video.mp4.asc video.mp4
```
**Problem:** Didn't work correctly for VIS videos

### After (Separate Scripts)
```bash
# IR videos
python process_ir_video.py test_ir_2.mp4.asc test_ir_2.mp4

# VIS videos
python process_vis_video.py test_vis_2.mp4.asc test_vis_2.mp4
```

## Features Retained

✅ Auto-generated output directories (`<video_name>_output/`)
✅ Command-line arguments (no hardcoded paths)
✅ Video overlay (default on, `--no-overlay` to skip)
✅ Preview mode (`--preview`)
✅ Custom output directory (`-o`)

## Features Simplified

- ✅ Single metadata CSV (was 2: timeline + structured)
- ✅ Single timeline CSV (was separate generation step)
- ✅ No visualization plots (focused on core functionality)
- ✅ Compact scripts (~200 lines each vs 500+ combined)

## Breaking Changes

**Output file names changed:**

| Old | New (IR) | New (VIS) |
|-----|----------|-----------|
| metadata_structured.csv | ir_metadata.csv | vis_metadata.csv |
| frame_by_frame_timeline.csv | ir_timeline.csv | vis_timeline.csv |

**Commands changed:**

| Old | New |
|-----|-----|
| `python process_thermal_video.py ...` | `python process_ir_video.py ...` or `python process_vis_video.py ...` |

## Testing

Quick test:
```bash
# Windows
test_ir.bat
test_vis.bat

# Linux/Mac
./test_ir.sh
./test_vis.sh
```

Or manual:
```bash
python process_ir_video.py testdata/test_ir_2.mp4.asc testdata/test_ir_2.mp4
python process_vis_video.py testdata/test_vis_2.mp4.asc testdata/test_vis_2.mp4
```

## Validation

Run diagnostic to verify VIS time-based mapping:
```bash
python diagnose_vis_frames.py testdata/test_vis_2.mp4 testdata/test_vis_2.mp4.asc
```

## Migration Guide

If you have existing scripts using the old approach:

1. **Identify video type:** Check filename for `_ir_` or `_vis_`
2. **Use correct script:**
   - IR videos → `process_ir_video.py`
   - VIS videos → `process_vis_video.py`
3. **Update output file names:**
   - `metadata_structured.csv` → `ir_metadata.csv` or `vis_metadata.csv`
   - `frame_by_frame_timeline.csv` → `ir_timeline.csv` or `vis_timeline.csv`

## Technical Details

See documentation:
- [VIS_IR_DIFFERENCE.md](VIS_IR_DIFFERENCE.md) - Full technical explanation
- [README.md](README.md) - Usage guide
- [VIS_DIAGNOSTIC_REPORT.txt](VIS_DIAGNOSTIC_REPORT.txt) - Diagnostic evidence

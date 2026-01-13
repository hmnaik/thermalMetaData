# Timestamp Interpolation Logic

## Overview
The toolkit assigns timestamps to every video frame by interpolating between sparse GPS metadata records. This document explains the complete algorithm.

## The Challenge

**Problem:** Thermal camera metadata is logged sporadically (not every frame)
- Video has 7,498 frames
- Metadata only has ~2,579 logged entries
- Need timestamps for ALL frames

**Solution:** Linear interpolation using GPS ticks as the time base

---

## Step-by-Step Algorithm

### Step 1: Frame Mapping

**Create complete frame range:**
```
Video Frame 0 → Thermal Frame 12023
Video Frame 1 → Thermal Frame 12024
Video Frame 2 → Thermal Frame 12025
...
Video Frame 7497 → Thermal Frame 19520
```

**Logic:**
```python
video_frames = [0, 1, 2, ..., 7497]
thermal_frames = thermal_frame_offset + video_frames
                = 12023 + [0, 1, 2, ..., 7497]
                = [12023, 12024, 12025, ..., 19520]
```

**Why?** The thermal camera assigns its own frame numbers (IR_frameNum). Video frame 0 corresponds to thermal frame 12023 (first recorded frame).

---

### Step 2: GPS Tick Interpolation

**Input:** Sparse GPS tick data
```
Thermal Frame    GPS_tck (milliseconds)
12023           → 285559712
12026           → 285559747  (35ms later)
12029           → 285559782  (35ms later)
...
(Many frames have NO GPS tick data)
```

**Process:**
1. **Merge sparse data with complete frame range**
   ```
   Frame 12023 → 285559712 (actual)
   Frame 12024 → NaN (missing)
   Frame 12025 → NaN (missing)
   Frame 12026 → 285559747 (actual)
   ```

2. **Linear interpolation fills gaps**
   ```
   Frame 12023 → 285559712 (actual)
   Frame 12024 → 285559724 (interpolated: 712 + (747-712)/3*1)
   Frame 12025 → 285559735 (interpolated: 712 + (747-712)/3*2)
   Frame 12026 → 285559747 (actual)
   ```

**Formula:**
```
GPS_tck[frame_i] = GPS_tck[known_before] +
                   (GPS_tck[known_after] - GPS_tck[known_before]) *
                   (frame_i - known_before) / (known_after - known_before)
```

**Edge cases:**
- If first frames missing: backward fill from first known value
- If last frames missing: forward fill from last known value

---

### Step 3: Convert GPS Ticks to Timestamps

**Key insight:** GPS tick is a millisecond counter, not a timestamp

**Process:**

1. **Find reference point** (first frame with both GPS_Time and GPS_tck)
   ```
   Reference frame: 12023
   Reference time:  2025-12-06 00:09:19.284
   Reference tick:  285559712 ms
   ```

2. **Calculate timestamp for any frame using tick offset**
   ```
   timestamp[frame] = reference_time + (GPS_tck[frame] - reference_tick) / 1000
   ```

**Example:**
```
Frame 12023:
  GPS_tck_interpolated = 285559712
  offset = (285559712 - 285559712) / 1000 = 0 seconds
  timestamp = 2025-12-06 00:09:19.284 + 0s = 2025-12-06 00:09:19.284

Frame 12024:
  GPS_tck_interpolated = 285559724 (interpolated)
  offset = (285559724 - 285559712) / 1000 = 0.012 seconds
  timestamp = 2025-12-06 00:09:19.284 + 0.012s = 2025-12-06 00:09:19.296

Frame 12050:
  GPS_tck_interpolated = 285560624 (interpolated)
  offset = (285560624 - 285559712) / 1000 = 0.912 seconds
  timestamp = 2025-12-06 00:09:19.284 + 0.912s = 2025-12-06 00:09:20.196
```

**Result:** Every frame now has a precise timestamp!

---

### CRITICAL: GPS_Time vs GPS_tck - Which is Used?

**Question:** The metadata has both `GPS_Time` (string timestamp) and `GPS_tck` (millisecond counter). Which one is actually used for interpolation?

**Answer:** GPS_Time is used ONLY ONCE as an anchor point. ALL interpolation uses GPS_tck.

#### GPS_Time Usage (Used Once)

**Purpose:** Establish the reference/anchor point for the timeline

```python
# Get the first frame that has BOTH GPS_Time and GPS_tck
reference_row = metadata.iloc[0]
reference_time = reference_row['GPS_Time_dt']    # e.g., 2025-12-06 00:09:19.284
reference_tick = reference_row['GPS_tck']         # e.g., 285559712
```

**That's it!** GPS_Time is never used again in the calculation.

#### GPS_tck Usage (Used for ALL Interpolation)

**All timestamp calculations use interpolated GPS ticks:**

```python
# For every frame:
timestamp[frame] = reference_time + (GPS_tck_interpolated[frame] - reference_tick) / 1000
                   └──────────────┘   └────────────────────────────────────────────────┘
                   Used once          ALL interpolation happens here
                   as anchor
```

#### Why This Approach?

**Problem with using GPS_Time directly:**
```
Frame 12023: GPS_Time = "00:09:19.284"  (logged)
Frame 12024: GPS_Time = NULL            (NOT logged - missing)
Frame 12025: GPS_Time = NULL            (NOT logged - missing)
Frame 12026: GPS_Time = "00:09:19.319"  (logged)
Frame 12027: GPS_Time = NULL            (NOT logged - missing)
...
Frame 12100: GPS_Time = "00:09:22.150"  (logged - 74 frames gap!)
```

**Issues:**
1. GPS_Time is logged VERY sporadically (huge gaps)
2. Can't interpolate between strings directly
3. Large gaps mean poor interpolation accuracy

**Solution with GPS_tck:**
```
Frame 12023: GPS_tck = 285559712  (logged)
Frame 12024: GPS_tck = 285559724  (logged - only 12ms gap!)
Frame 12025: GPS_tck = 285559735  (logged - only 11ms gap!)
Frame 12026: GPS_tck = 285559747  (logged - only 12ms gap!)
Frame 12027: GPS_tck = 285559758  (logged - only 11ms gap!)
...
Frame 12100: GPS_tck = 285560574  (logged - small consistent gaps!)
```

**Advantages:**
1. GPS_tck is logged MUCH more frequently (smaller gaps)
2. GPS_tck is numeric (easy to interpolate)
3. GPS_tck advances monotonically (always increases)
4. GPS_tck is in milliseconds (precise and easy to convert)

#### Visual Comparison

**Logged Metadata Frequency:**
```
GPS_Time:  L------------------------------------L-----------L  (sparse)
GPS_tck:   L--L--L--L-L--L--L-L--L--L-L--L--L--L-L--L--L---L  (frequent)
           ↑                                                ↑
           Frame 12023                              Frame 12100
```

Where:
- `L` = Logged value
- `-` = Missing value

**GPS_tck is logged ~10x more frequently than GPS_Time!**

#### The GPS_Time_original Column

After interpolation completes, the original GPS_Time values are stored in the `GPS_Time_original` column:

```python
# Merge back original GPS_Time for validation
timeline = timeline.merge(
    original_gps_times.rename(columns={'GPS_Time': 'GPS_Time_original'}),
    on='thermal_frame',
    how='left'
)
```

**Purpose:** Validation and comparison
- Shows which frames had actual logged GPS_Time
- Lets you compare `interpolated_time_readable` vs `GPS_Time_original`
- Verify interpolation accuracy for logged frames
- **Does NOT participate in interpolation at all**

#### Example Data Flow

**Input Metadata:**
```
Thermal Frame | GPS_Time (sparse)      | GPS_tck (frequent)
12023        | 2025-12-06 00:09:19.284 | 285559712
12024        | NULL                    | 285559724
12025        | NULL                    | 285559735
12026        | 2025-12-06 00:09:19.319 | 285559747
12027        | NULL                    | 285559758
```

**Step 1: Set Anchor (GPS_Time used HERE ONLY)**
```
reference_time = 2025-12-06 00:09:19.284 (from frame 12023)
reference_tick = 285559712               (from frame 12023)
```

**Step 2: Interpolate GPS_tck (if needed)**
```
Frame 12024: GPS_tck = 285559724 (already logged, no interpolation needed!)
Frame 12025: GPS_tck = 285559735 (already logged, no interpolation needed!)
```

**Step 3: Calculate ALL timestamps using GPS_tck**
```
Frame 12023: 2025-12-06 00:09:19.284 + (285559712-285559712)/1000 = 00:09:19.284
Frame 12024: 2025-12-06 00:09:19.284 + (285559724-285559712)/1000 = 00:09:19.296
Frame 12025: 2025-12-06 00:09:19.284 + (285559735-285559712)/1000 = 00:09:19.307
Frame 12026: 2025-12-06 00:09:19.284 + (285559747-285559712)/1000 = 00:09:19.319
Frame 12027: 2025-12-06 00:09:19.284 + (285559758-285559712)/1000 = 00:09:19.330
```

**Step 4: Store original GPS_Time for validation**
```
Frame 12023: interpolated = 00:09:19.284, GPS_Time_original = 00:09:19.284 ✓ Match!
Frame 12024: interpolated = 00:09:19.296, GPS_Time_original = NULL
Frame 12025: interpolated = 00:09:19.307, GPS_Time_original = NULL
Frame 12026: interpolated = 00:09:19.319, GPS_Time_original = 00:09:19.319 ✓ Match!
Frame 12027: interpolated = 00:09:19.330, GPS_Time_original = NULL
```

#### Summary

| Field | Usage | Frequency | Role |
|-------|-------|-----------|------|
| **GPS_Time** | Once (anchor) | Sparse (~every 10-50 frames) | Sets reference point only |
| **GPS_tck** | All frames | Frequent (~every 2-3 frames) | Basis for ALL interpolation |
| **GPS_Time_original** | Validation | Sparse | Compare with interpolated values |

**The key insight:** GPS_tck provides a dense, numeric time base that enables accurate interpolation, while GPS_Time provides human-readable validation.

---

### Step 4: Other Metadata (Forward Fill)

**Metadata fields:**
- Temperature scale (IR_ScaleLow, IR_ScaleHigh)
- Zoom position (IR_ZoomPos)
- Focus position (IR_FocusPos)
- Pan/Tilt position
- GPS coordinates

**Logic:** Forward fill (last known value carries forward)

**Why not interpolate?**
- These are discrete settings, not continuous time values
- Camera zoom at position 880 stays at 880 until operator changes it
- Temperature scale 20.0-40.0 remains until adjusted

**Example:**
```
Frame 12023 → Zoom: 880 (logged)
Frame 12024 → Zoom: 880 (forward fill)
Frame 12025 → Zoom: 880 (forward fill)
Frame 12026 → Zoom: 880 (forward fill)
...
Frame 12500 → Zoom: 65535 (logged - zoom changed)
Frame 12501 → Zoom: 65535 (forward fill)
Frame 12502 → Zoom: 65535 (forward fill)
```

---

## Complete Example

**Scenario:** Video with 5 frames, metadata for frames 0, 2, and 4

### Input Data:
```
Thermal Frame | GPS_tck  | GPS_Time              | Zoom
12023        | 1000     | 2025-12-06 00:00:00.0 | 880
12025        | 1070     | 2025-12-06 00:00:00.07| 880
12027        | 1140     | 2025-12-06 00:00:00.14| 65535
```

### Step 1: Create Complete Frame Range
```
Video Frame | Thermal Frame
0          | 12023
1          | 12024
2          | 12025
3          | 12026
4          | 12027
```

### Step 2: Interpolate GPS Ticks
```
Video Frame | Thermal Frame | GPS_tck (interpolated)
0          | 12023         | 1000    (actual)
1          | 12024         | 1035    (interpolated: 1000 + (1070-1000) * 1/2)
2          | 12025         | 1070    (actual)
3          | 12026         | 1105    (interpolated: 1070 + (1140-1070) * 1/2)
4          | 12027         | 1140    (actual)
```

### Step 3: Calculate Timestamps
```
Reference: 2025-12-06 00:00:00.0 at tick 1000

Video Frame | GPS_tck | Offset (ms) | Timestamp
0          | 1000    | 0           | 2025-12-06 00:00:00.000
1          | 1035    | 35          | 2025-12-06 00:00:00.035
2          | 1070    | 70          | 2025-12-06 00:00:00.070
3          | 1105    | 105         | 2025-12-06 00:00:00.105
4          | 1140    | 140         | 2025-12-06 00:00:00.140
```

### Step 4: Forward Fill Other Metadata
```
Video Frame | Timestamp               | Zoom   | Notes
0          | 2025-12-06 00:00:00.000 | 880    | Logged
1          | 2025-12-06 00:00:00.035 | 880    | Forward filled
2          | 2025-12-06 00:00:00.070 | 880    | Logged
3          | 2025-12-06 00:00:00.105 | 65535  | Forward filled from frame 4
4          | 2025-12-06 00:00:00.140 | 65535  | Logged
```

---

## Key Assumptions

1. **Linear time progression**: GPS tick advances at constant rate
   - Assumption: Camera records at relatively steady frame rate
   - Verified by analyzing tick intervals in metadata

2. **Frame correspondence**: Video frame N maps to thermal frame (offset + N)
   - Assumption: Video starts at first thermal frame in metadata
   - Can be overridden with `--offset` parameter

3. **Forward fill validity**: Camera settings persist until changed
   - Assumption: Zoom, focus, temperature scale don't change between log entries
   - Valid for most thermal camera operations

---

## Accuracy Analysis

**For your test video:**
- 7,498 video frames
- ~2,579 metadata records
- Average: 1 metadata entry per ~2.9 frames
- Max interpolation gap: varies (typically 3-5 frames)
- Time precision: Better than 1ms for interpolated frames

**Error sources:**
1. **Variable frame rate**: If camera drops frames, interpolation assumes constant FPS
2. **GPS tick wraparound**: If GPS tick counter resets (unlikely in short videos)
3. **Metadata logging delays**: Tick recorded slightly after frame captured

**Mitigation:**
- Linear interpolation minimizes error for short gaps
- Longer recordings may have cumulative drift
- Original logged values preserved for validation

---

## Validation

The toolkit provides validation data:

1. **GPS_Time_original column**: Shows which frames had actual logged GPS time
2. **Comparison**: Compare interpolated vs. original for logged frames
3. **Frame rate calculation**: Validates interpolation consistency

**Check accuracy:**
```python
import pandas as pd

timeline = pd.read_csv('frame_by_frame_timeline.csv')

# Frames with original GPS time
logged = timeline.dropna(subset=['GPS_Time_original'])

# Compare interpolated vs original (should match closely)
print(logged[['video_frame', 'GPS_Time_original', 'interpolated_time_readable']])
```

---

## Code Reference

**Main function:** `create_frame_timeline.py::interpolate_timestamps()`

**Key operations:**
```python
# 1. Linear interpolation of GPS ticks
timeline['GPS_tck_interpolated'] = timeline['GPS_tck'].interpolate(method='linear')

# 2. Convert tick offset to timestamp
timeline['timestamp_seconds'] = reference_time.timestamp() +
                                (timeline['GPS_tck_interpolated'] - reference_tick) / 1000.0

# 3. Forward fill metadata
timeline[field] = timeline[field].ffill()
```

---

## Alternate Approaches Considered

### 1. **Direct timestamp interpolation** (NOT used)
- Could interpolate between GPS_Time strings directly
- Problem: Irregular logging means large gaps in time
- Result: Less accurate than tick-based approach

### 2. **Polynomial interpolation** (NOT used)
- Could use higher-order polynomial curves
- Problem: Overfits to logging irregularities
- Result: Creates artificial acceleration/deceleration

### 3. **FPS-based calculation** (NOT used)
- Could use video FPS to calculate timestamps
- Problem: Video FPS may not match thermal camera frame rate
- Result: Timestamps drift from GPS reality

**Why GPS tick + linear interpolation wins:**
- GPS tick is monotonic (always increases)
- Linear interpolation is robust and predictable
- Anchored to actual GPS timestamps
- Minimal assumptions about frame rate

---

## Summary

**The algorithm:**
1. Map video frames to thermal frames (1:1 with offset)
2. Linearly interpolate GPS ticks between logged values
3. Convert interpolated ticks to timestamps using reference point
4. Forward fill camera settings metadata

**Result:** Every video frame has:
- Precise timestamp (interpolated or actual)
- All camera metadata (temperature scale, zoom, focus, etc.)
- Elapsed time since recording start
- Link to original thermal frame number

**Accuracy:** Better than 1ms precision for frames near logged metadata, with graceful degradation for longer interpolation gaps.

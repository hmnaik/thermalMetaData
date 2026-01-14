# VIS vs IR Processing Difference

## Critical Discovery

**VIS and IR videos require different frame-to-metadata mapping strategies.**

## The Problem

### IR (Thermal) Videos
- IR_frameNum represents actual video frames
- Metadata is logged for most/all frames
- **Frame-based mapping works:** `video_frame_0 = IR_frameNum_min`

### VIS (Visual) Videos
- VIS_frameNum is just a sparse logging counter
- Metadata logged only ~10 times per second (25 fps video, 9.5 fps metadata)
- **Frame-based mapping FAILS:** Video has 1225 frames, metadata only 409 VIS_frameNum entries
- **Time-based mapping required:** Use GPS ticks and video timestamp

## Diagnostic Evidence (test_vis_2.mp4)

```
Video frame count:     1225 frames at 25.00 fps
Metadata frame span:    409 frames (VIS_frameNum: 6140-6548)
Missing frames:         816 frames (67% of video!)

Video duration:        49.00 seconds
GPS tick duration:     49.06 seconds (MATCH!)

Metadata logging rate:  9.52 fps (not 25 fps!)
Duplicate VIS_frameNum: 43 instances
```

## Solution: Separate Processing

### IR Processing (process_ir_video.py)
Uses **frame number mapping**:
1. Map video frames to IR_frameNum directly
2. Interpolate GPS ticks between logged frames
3. Forward-fill camera settings

### VIS Processing (process_vis_video.py)
Uses **time-based mapping**:
1. Calculate video frame timestamp: `t = frame_number / video_fps`
2. Map timestamp to GPS tick: `GPS_tick = start_tick + (t * 1000)`
3. Find nearest metadata by GPS tick (ignore VIS_frameNum)
4. Interpolate GPS ticks for smooth timing
5. Forward-fill camera settings

## Why VIS_frameNum Doesn't Work

VIS_frameNum is a **metadata logging counter**, not a video frame index:
- Logged sporadically (~every 2-3 video frames)
- Has duplicates (same VIS_frameNum with different GPS ticks)
- Doesn't cover all video frames

The GPS tick is the **ground truth** for time synchronization.

## File Naming Convention

Videos captured simultaneously use consistent naming:
- `test_ir_2.mp4` + `test_ir_2.mp4.asc`
- `test_vis_2.mp4` + `test_vis_2.mp4.asc`

Both share the same GPS tick timeline but use different mapping strategies.

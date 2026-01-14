"""
VIS Video Frame Alignment Diagnostic Tool

This script investigates whether VIS video frame numbers align correctly
with the metadata frame numbers (VIS_frameNum) and GPS ticks.

Purpose: Verify the assumption that video frame 0 corresponds to min(VIS_frameNum)
"""

import pandas as pd
import cv2
import argparse
import os
from datetime import datetime, timedelta

def get_video_info(video_path):
    """Get detailed video information"""
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return None

    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fps = cap.get(cv2.CAP_PROP_FPS)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    duration_seconds = frame_count / fps if fps > 0 else 0

    cap.release()

    return {
        'frame_count': frame_count,
        'fps': fps,
        'width': width,
        'height': height,
        'duration_seconds': duration_seconds,
        'duration_readable': str(timedelta(seconds=duration_seconds))
    }

def parse_asc_file(asc_path):
    """Parse ASC file and extract VIS metadata"""
    data_records = []

    with open(asc_path, 'r') as f:
        for line_num, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue

            parts = line.split('=')
            if len(parts) == 2:
                param = parts[0].strip()
                value = parts[1].strip()
                data_records.append({
                    'line_number': line_num,
                    'parameter': param,
                    'value': value
                })

    return data_records

def create_vis_dataframe(data_records):
    """Create structured dataframe from VIS metadata"""
    structured_data = []
    current_entry = {}

    for record in data_records:
        param = record['parameter']
        value = record['value']

        # Store the parameter
        current_entry[param] = value
        current_entry['line_number'] = record['line_number']

        # Create a new entry when we see VIS_frameNum
        if param == 'VIS_frameNum':
            structured_data.append(current_entry.copy())

    df = pd.DataFrame(structured_data)

    # Convert numeric columns
    numeric_columns = [
        'GPS_tck', 'GPS_Lat', 'GPS_Lon', 'GPS_Long', 'GPS_SatNum', 'GPS_Fix',
        'VIS_frameNum', 'VIS_ZoomPos', 'VIS_FocusPos',
        'PanTilt_Pan', 'PanTilt_Tilt', 'line_number'
    ]

    for col in numeric_columns:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors='coerce')

    # Normalize GPS_Long to GPS_Lon
    if 'GPS_Long' in df.columns and 'GPS_Lon' not in df.columns:
        df['GPS_Lon'] = df['GPS_Long']

    return df

def analyze_frame_alignment(video_path, asc_path):
    """Main diagnostic function"""
    print("=" * 80)
    print("VIS VIDEO FRAME ALIGNMENT DIAGNOSTIC")
    print("=" * 80)
    print()

    # Get video info
    print(f"Analyzing video: {video_path}")
    video_info = get_video_info(video_path)

    if video_info is None:
        print("[ERROR] Could not open video file")
        return

    print(f"[OK] Video Information:")
    print(f"    Frame count: {video_info['frame_count']}")
    print(f"    FPS: {video_info['fps']:.2f}")
    print(f"    Resolution: {video_info['width']}x{video_info['height']}")
    print(f"    Duration: {video_info['duration_readable']} ({video_info['duration_seconds']:.2f} seconds)")
    print()

    # Parse ASC metadata
    print(f"Parsing ASC metadata: {asc_path}")
    data_records = parse_asc_file(asc_path)
    print(f"[OK] Parsed {len(data_records)} data records")

    vis_df = create_vis_dataframe(data_records)
    print(f"[OK] Created {len(vis_df)} VIS frame entries")
    print()

    # Analyze VIS_frameNum
    print("=" * 80)
    print("METADATA FRAME ANALYSIS")
    print("=" * 80)
    print()

    vis_frames = vis_df['VIS_frameNum'].dropna()
    min_vis_frame = int(vis_frames.min())
    max_vis_frame = int(vis_frames.max())
    metadata_frame_count = max_vis_frame - min_vis_frame + 1
    unique_frame_count = len(vis_frames.unique())

    print(f"VIS_frameNum range: {min_vis_frame} to {max_vis_frame}")
    print(f"Metadata frame span: {metadata_frame_count} frames")
    print(f"Unique VIS_frameNum values: {unique_frame_count}")
    print(f"Metadata records with VIS_frameNum: {len(vis_frames)}")
    print()

    # Check for duplicates
    duplicate_frames = vis_frames[vis_frames.duplicated()].unique()
    if len(duplicate_frames) > 0:
        print(f"[WARNING] {len(duplicate_frames)} duplicate VIS_frameNum values found!")
        print(f"    Examples: {list(duplicate_frames[:5])}")
        print()

    # Analyze GPS ticks
    print("=" * 80)
    print("GPS TICK ANALYSIS")
    print("=" * 80)
    print()

    gps_ticks = vis_df['GPS_tck'].dropna()
    min_gps_tick = gps_ticks.min()
    max_gps_tick = gps_ticks.max()
    gps_tick_span_ms = max_gps_tick - min_gps_tick
    gps_tick_span_sec = gps_tick_span_ms / 1000.0

    print(f"GPS_tck range: {min_gps_tick:.0f} to {max_gps_tick:.0f}")
    print(f"GPS tick span: {gps_tick_span_ms:.0f} ms ({gps_tick_span_sec:.2f} seconds)")
    print()

    # Compare video duration with GPS tick span
    print("=" * 80)
    print("ALIGNMENT CHECK")
    print("=" * 80)
    print()

    print("STATS: Comparison:")
    print(f"    Video frame count:     {video_info['frame_count']:>10} frames")
    print(f"    Metadata frame span:   {metadata_frame_count:>10} frames")
    print(f"    Unique metadata frames:{unique_frame_count:>10} frames")
    print()

    print(f"    Video duration:        {video_info['duration_seconds']:>10.2f} seconds")
    print(f"    GPS tick duration:     {gps_tick_span_sec:>10.2f} seconds")
    print()

    # Check if they match
    frame_diff = video_info['frame_count'] - metadata_frame_count
    time_diff = video_info['duration_seconds'] - gps_tick_span_sec

    print("CHECK: Alignment Status:")
    if abs(frame_diff) <= 2:
        print(f"    [OK] Frame counts match (difference: {frame_diff} frames)")
    else:
        print(f"    [WARNING] Frame count mismatch! (difference: {frame_diff} frames)")
        print(f"        Video has {abs(frame_diff)} {'more' if frame_diff > 0 else 'fewer'} frames than metadata span")

    if abs(time_diff) <= 0.1:
        print(f"    [OK] Durations match (difference: {time_diff:.3f} seconds)")
    else:
        print(f"    [WARNING] Duration mismatch! (difference: {time_diff:.3f} seconds)")

    print()

    # Hypothesis testing
    print("=" * 80)
    print("FRAME MAPPING HYPOTHESES")
    print("=" * 80)
    print()

    print("Current assumption:")
    print(f"    Video frame 0 -> VIS_frameNum {min_vis_frame}")
    print(f"    Video frame {video_info['frame_count']-1} -> VIS_frameNum {min_vis_frame + video_info['frame_count'] - 1}")
    print()

    if frame_diff > 0:
        print("[WARNING] HYPOTHESIS: Video has MORE frames than metadata")
        print(f"    Possible reasons:")
        print(f"    1. Recording started before metadata logging began")
        print(f"    2. Recording continued after metadata logging stopped")
        print(f"    3. Metadata is incomplete")
        print()

        print(f"    Alternative mapping 1 (metadata starts at video frame {frame_diff}):")
        print(f"        Video frame 0 -> No metadata")
        print(f"        Video frame {frame_diff} -> VIS_frameNum {min_vis_frame}")
        print(f"        Video frame {video_info['frame_count']-1} -> VIS_frameNum {max_vis_frame}")
        print()

    elif frame_diff < 0:
        print("[WARNING] HYPOTHESIS: Video has FEWER frames than metadata")
        print(f"    Possible reasons:")
        print(f"    1. Video was trimmed but metadata wasn't")
        print(f"    2. Metadata includes frames from before/after the video")
        print()
    else:
        print("[OK] Frame counts match - current mapping likely correct")
        print()

    # Show sample frame-to-tick mapping
    print("=" * 80)
    print("SAMPLE FRAME-TO-TICK MAPPING (First 20 frames)")
    print("=" * 80)
    print()

    sample_df = vis_df.sort_values('VIS_frameNum').head(20)
    print(f"{'VIS_frameNum':<15} {'GPS_tck':<15} {'GPS_Time':<25} {'Zoom':<10} {'Focus':<10}")
    print("-" * 80)

    for _, row in sample_df.iterrows():
        vis_frame = f"{row['VIS_frameNum']:.0f}" if pd.notna(row['VIS_frameNum']) else "N/A"
        gps_tick = f"{row['GPS_tck']:.0f}" if pd.notna(row['GPS_tck']) else "N/A"
        gps_time = row.get('GPS_Time', 'N/A') if pd.notna(row.get('GPS_Time')) else "N/A"
        zoom = f"{row['VIS_ZoomPos']:.0f}" if pd.notna(row.get('VIS_ZoomPos')) else "N/A"
        focus = f"{row['VIS_FocusPos']:.0f}" if pd.notna(row.get('VIS_FocusPos')) else "N/A"

        print(f"{vis_frame:<15} {gps_tick:<15} {gps_time:<25} {zoom:<10} {focus:<10}")

    print()

    # Calculate expected vs actual frame rate
    print("=" * 80)
    print("FRAME RATE ANALYSIS")
    print("=" * 80)
    print()

    video_fps = video_info['fps']

    # Calculate FPS from GPS ticks
    if len(vis_df) > 1:
        vis_df_sorted = vis_df.sort_values('VIS_frameNum').reset_index(drop=True)
        frame_diffs = vis_df_sorted['VIS_frameNum'].diff()
        gps_diffs = vis_df_sorted['GPS_tck'].diff()

        # Calculate FPS where we have both values
        valid_mask = (frame_diffs > 0) & (gps_diffs > 0) & (gps_diffs < 1000)  # Filter outliers
        fps_from_metadata = (frame_diffs[valid_mask] / (gps_diffs[valid_mask] / 1000)).median()

        print(f"Video FPS (from container):     {video_fps:.2f} fps")
        print(f"Calculated FPS (from metadata): {fps_from_metadata:.2f} fps")

        fps_diff = abs(video_fps - fps_from_metadata)
        if fps_diff < 0.5:
            print(f"    [OK] Frame rates match (difference: {fps_diff:.2f} fps)")
        else:
            print(f"    [WARNING] Frame rate mismatch (difference: {fps_diff:.2f} fps)")

    print()

    # Recommendations
    print("=" * 80)
    print("RECOMMENDATIONS")
    print("=" * 80)
    print()

    if abs(frame_diff) > 2:
        print("[WARNING] Frame count mismatch detected!")
        print()
        print("Next steps:")
        print("1. Check if video was trimmed or cut")
        print("2. Verify that metadata and video are from the same recording")
        print(f"3. Consider using offset: {min_vis_frame - frame_diff if frame_diff > 0 else min_vis_frame}")
        print("4. Manually inspect first/last frames of video")
    else:
        print("[OK] Frame alignment looks good!")
        print()
        print("The current mapping should be correct:")
        print(f"    video_frame = 0 to {video_info['frame_count']-1}")
        print(f"    VIS_frameNum = {min_vis_frame} to {min_vis_frame + video_info['frame_count'] - 1}")

    print()

def main():
    parser = argparse.ArgumentParser(
        description='Diagnostic tool for VIS video frame alignment',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
This tool helps diagnose frame alignment issues in VIS videos.

Example usage:
  %(prog)s testdata/test_vis_2.mp4 testdata/test_vis_2.mp4.asc
  %(prog)s video.mp4 video.mp4.asc

It will:
- Compare video frame count with metadata frame range
- Analyze GPS tick duration vs video duration
- Show sample frame-to-tick mappings
- Provide recommendations if misalignment is detected
        """
    )

    parser.add_argument(
        'video_file',
        help='Path to the VIS video file'
    )

    parser.add_argument(
        'asc_file',
        help='Path to the ASC metadata file'
    )

    args = parser.parse_args()

    # Validate files
    if not os.path.exists(args.video_file):
        print(f"[ERROR] Video file not found: {args.video_file}")
        return 1

    if not os.path.exists(args.asc_file):
        print(f"[ERROR] ASC file not found: {args.asc_file}")
        return 1

    # Run analysis
    analyze_frame_alignment(args.video_file, args.asc_file)

    return 0

if __name__ == "__main__":
    exit(main())

"""
Create Frame-by-Frame Timeline CSV
Generates a CSV with one row per video frame, with interpolated timestamps
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import os
import argparse
import cv2

def interpolate_timestamps(df, total_video_frames, thermal_frame_offset=12023):
    """
    Create a complete timeline with one entry per video frame
    Interpolates timestamps between GPS readings

    ALGORITHM SUMMARY:
    ------------------
    1. Create complete frame range (video frame 0 to N)
    2. Interpolate GPS_tck linearly between logged values
    3. Use GPS_Time ONCE as anchor, then calculate ALL timestamps from GPS_tck offsets
    4. Forward fill camera metadata (zoom, temperature scale, etc.)

    CRITICAL: GPS_Time is used ONLY ONCE to set the reference anchor point.
              ALL timestamp calculations use interpolated GPS_tck values.
              GPS_Time_original is stored for validation but NOT used in calculations.

    Why this approach?
    - GPS_tck is logged frequently (~every 2-3 frames) and is numeric
    - GPS_Time is logged sporadically (~every 10-50 frames) and is a string
    - Interpolating GPS_tck gives accurate timestamps for all frames

    Parameters:
    -----------
    df : pandas.DataFrame
        Metadata DataFrame with GPS_tck and GPS_Time
    total_video_frames : int
        Total number of frames in the video
    thermal_frame_offset : int
        The thermal frame number corresponding to video frame 0

    Returns:
    --------
    pandas.DataFrame
        Complete timeline with interpolated timestamps for each frame
    """

    print("Creating frame-by-frame timeline with interpolated timestamps...")
    print()

    # Create a complete frame range
    video_frames = np.arange(0, total_video_frames)
    thermal_frames = thermal_frame_offset + video_frames

    # Initialize the output dataframe
    timeline = pd.DataFrame({
        'video_frame': video_frames,
        'thermal_frame': thermal_frames
    })

    # Sort metadata by thermal frame number
    df = df.sort_values('IR_frameNum').reset_index(drop=True)

    # Parse GPS time to datetime
    if 'GPS_Time' in df.columns:
        df['GPS_Time_dt'] = pd.to_datetime(df['GPS_Time'], format='%y-%m-%d,%H:%M:%S.%f', errors='coerce')

    print(f"Total video frames: {total_video_frames}")
    print(f"Thermal frame range: {thermal_frame_offset} to {thermal_frames[-1]}")
    print(f"Metadata records: {len(df)}")
    print()

    # ========================================================================
    # STEP 1: INTERPOLATE GPS TICKS
    # ========================================================================
    # GPS_tck is logged frequently (~every 2-3 frames) and is numeric,
    # making it ideal for interpolation. GPS_Time is logged sporadically
    # (~every 10-50 frames) and is a string, making it unsuitable.
    #
    # Strategy: Interpolate GPS_tck between all frames to create a smooth
    #           time base for timestamp calculation.
    # ========================================================================
    print("Step 1: Interpolating GPS ticks...")

    # Create a mapping of thermal frame to GPS tick from metadata
    # Remove duplicates by keeping first occurrence
    # Example: Frame 12023 -> GPS_tck 285559712
    #          Frame 12024 -> GPS_tck 285559724
    #          Frame 12026 -> GPS_tck 285559747 (frame 12025 missing)
    gps_tick_map = df[['IR_frameNum', 'GPS_tck']].dropna().drop_duplicates(subset=['IR_frameNum'], keep='first')

    # Merge sparse GPS_tck data with complete frame timeline
    # After merge, timeline will have GPS_tck for logged frames, NaN for others
    # Example result:
    #   Frame 12023 -> GPS_tck = 285559712 (logged)
    #   Frame 12024 -> GPS_tck = NaN (missing)
    #   Frame 12025 -> GPS_tck = NaN (missing)
    #   Frame 12026 -> GPS_tck = 285559747 (logged)
    timeline = timeline.merge(
        gps_tick_map.rename(columns={'IR_frameNum': 'thermal_frame'}),
        on='thermal_frame',
        how='left'
    )

    # Linear interpolation fills NaN gaps between logged values
    # Example: Frame 12024 gets (285559712 + 285559747) / 2 ≈ 285559730
    #          Frame 12025 gets similar interpolated value
    # This creates a smooth, monotonically increasing time base
    timeline['GPS_tck_interpolated'] = timeline['GPS_tck'].interpolate(method='linear')

    # Forward fill and backward fill for any remaining NaNs at the edges
    # (if first or last frames don't have logged GPS_tck values)
    timeline['GPS_tck_interpolated'] = timeline['GPS_tck_interpolated'].ffill().bfill()

    print(f"[OK] GPS ticks interpolated")
    print()

    # ========================================================================
    # STEP 2: CONVERT GPS TICKS TO TIMESTAMPS
    # ========================================================================
    # CRITICAL: GPS_Time is used ONLY ONCE to set the reference anchor point.
    #           ALL actual interpolation uses GPS_tck values.
    #
    # Why? GPS_Time is logged sporadically (huge gaps), while GPS_tck is
    #      logged frequently. We use GPS_Time to establish what absolute time
    #      corresponds to a known GPS_tck value, then calculate all other
    #      timestamps by adding the tick offset.
    #
    # Formula: timestamp[frame] = reference_time + (GPS_tck[frame] - reference_tick) / 1000
    #                             └──────────────┘   └────────────────────────────────────┘
    #                             Used once          ALL interpolation happens here
    #                             as anchor
    # ========================================================================
    print("Step 2: Interpolating timestamps using GPS ticks...")

    # Find the first frame that has BOTH GPS_Time and GPS_tck
    # We need both to establish the anchor point
    time_map = df[['IR_frameNum', 'GPS_Time', 'GPS_Time_dt', 'GPS_tck']].dropna(subset=['GPS_Time_dt', 'GPS_tck'])

    if len(time_map) > 0:
        # ====================================================================
        # ANCHOR POINT: GPS_Time is used HERE and ONLY HERE
        # ====================================================================
        # Get the first GPS time as reference anchor
        # Example: Frame 12023 has GPS_Time="2025-12-06 00:09:19.284" and GPS_tck=285559712
        # This establishes: "At GPS tick 285559712, the time was 2025-12-06 00:09:19.284"
        reference_row = time_map.iloc[0]
        reference_time = reference_row['GPS_Time_dt']    # Used once as anchor
        reference_tick = reference_row['GPS_tck']         # Used to calculate offsets

        print(f"    Reference point: {reference_time} at GPS tick {reference_tick}")

        # ====================================================================
        # ALL TIMESTAMP CALCULATIONS: Uses interpolated GPS_tck ONLY
        # ====================================================================
        # Calculate timestamp for EVERY frame based on its GPS_tck offset from reference
        # GPS_tck is in milliseconds, so divide by 1000 to get seconds
        #
        # Example calculations:
        #   Frame 12023: tick=285559712 -> offset=(285559712-285559712)/1000=0.000s -> 00:09:19.284
        #   Frame 12024: tick=285559724 -> offset=(285559724-285559712)/1000=0.012s -> 00:09:19.296
        #   Frame 12025: tick=285559735 -> offset=(285559735-285559712)/1000=0.023s -> 00:09:19.307
        #
        # GPS_Time is NOT used in this calculation - only the interpolated GPS_tck values
        timeline['timestamp_seconds_interpolated'] = reference_time.timestamp() + (
            (timeline['GPS_tck_interpolated'] - reference_tick) / 1000.0
        )

        # Convert Unix timestamp back to datetime object
        timeline['interpolated_datetime'] = pd.to_datetime(timeline['timestamp_seconds_interpolated'], unit='s')

        # Format as string matching original ASC format (YY-MM-DD,HH:MM:SS.mmm)
        timeline['interpolated_time'] = timeline['interpolated_datetime'].dt.strftime('%y-%m-%d,%H:%M:%S.%f').str[:-3]

        # Also create a more readable format (YYYY-MM-DD HH:MM:SS.mmm)
        timeline['interpolated_time_readable'] = timeline['interpolated_datetime'].dt.strftime('%Y-%m-%d %H:%M:%S.%f').str[:-3]

        # ====================================================================
        # VALIDATION: Store original GPS_Time for comparison
        # ====================================================================
        # GPS_Time_original column shows which frames had actual logged GPS_Time
        # This allows validation: compare interpolated_time vs GPS_Time_original
        # for frames that had both. They should match closely!
        #
        # IMPORTANT: This does NOT participate in interpolation at all.
        #            It's stored purely for validation purposes.
        time_original_map = df[['IR_frameNum', 'GPS_Time']].dropna(subset=['GPS_Time'])
        time_original_map = time_original_map.drop_duplicates(subset=['IR_frameNum'], keep='first')
        timeline = timeline.merge(
            time_original_map.rename(columns={'IR_frameNum': 'thermal_frame', 'GPS_Time': 'GPS_Time_original'}),
            on='thermal_frame',
            how='left'
        )

        print(f"[OK] Timestamps interpolated using GPS ticks")
        print(f"    Start time: {timeline['interpolated_time_readable'].iloc[0]}")
        print(f"    End time: {timeline['interpolated_time_readable'].iloc[-1]}")
    else:
        print("[WARNING] No valid GPS timestamps found for interpolation")
        timeline['interpolated_time'] = None
        timeline['interpolated_time_readable'] = None

    print()

    # ========================================================================
    # STEP 3: ADD OTHER METADATA (FORWARD FILL)
    # ========================================================================
    # Camera settings (zoom, temperature scale, focus, etc.) are discrete
    # values that persist until the operator changes them. Unlike time,
    # which flows continuously, these settings stay constant.
    #
    # Strategy: Forward fill - last known value carries forward
    #
    # Example: Zoom position
    #   Frame 12023: Zoom = 880  (logged)
    #   Frame 12024: Zoom = 880  (forward filled from 12023)
    #   Frame 12025: Zoom = 880  (forward filled from 12023)
    #   Frame 12100: Zoom = 65535 (logged - operator zoomed in!)
    #   Frame 12101: Zoom = 65535 (forward filled from 12100)
    #
    # Why not interpolate? These are discrete settings, not continuous values.
    # The camera doesn't gradually zoom from 880 to 65535 - it jumps instantly.
    # ========================================================================
    print("Step 3: Adding other metadata fields...")

    # Camera metadata fields to add
    metadata_fields = [
        'IR_ScaleLow', 'IR_ScaleHigh',    # Temperature scale range
        'IR_ZoomPos', 'IR_FocusPos',      # Zoom and focus positions
        'PanTilt_Pan', 'PanTilt_Tilt',    # Camera pan/tilt angles
        'GPS_Lat', 'GPS_SatNum', 'GPS_Fix', # GPS information
        'IR_ItoTscale', 'IR_TtoImul', 'IR_ItoTadd'  # Temperature conversion params
    ]

    for field in metadata_fields:
        if field in df.columns:
            # Extract logged values for this field
            field_map = df[['IR_frameNum', field]].dropna(subset=[field])
            # Remove duplicates by keeping first occurrence
            field_map = field_map.drop_duplicates(subset=['IR_frameNum'], keep='first')

            # Merge logged values with complete timeline
            # After merge: logged frames have values, others have NaN
            timeline = timeline.merge(
                field_map.rename(columns={'IR_frameNum': 'thermal_frame'}),
                on='thermal_frame',
                how='left',
                suffixes=('', '_new')
            )

            # Forward fill: propagate last known value to subsequent frames
            # Example: If frame 100 has Zoom=880, frames 101-199 get Zoom=880
            #          until frame 200 logs a new Zoom value
            if field + '_new' in timeline.columns:
                timeline[field] = timeline[field + '_new'].ffill()
                timeline.drop(columns=[field + '_new'], inplace=True)
            else:
                timeline[field] = timeline[field].ffill()

    print(f"[OK] Added {len([f for f in metadata_fields if f in timeline.columns])} metadata fields")
    print()

    # Calculate frame time interval (seconds per frame)
    if 'timestamp_seconds_interpolated' in timeline.columns:
        timeline['time_delta_seconds'] = timeline['timestamp_seconds_interpolated'].diff()
        avg_frame_time = timeline['time_delta_seconds'].mean()
        print(f"Average time per frame: {avg_frame_time*1000:.2f} ms")
        print(f"Calculated FPS: {1/avg_frame_time:.2f}")

    print()

    # Calculate elapsed time from start
    if 'timestamp_seconds_interpolated' in timeline.columns:
        start_time = timeline['timestamp_seconds_interpolated'].iloc[0]
        timeline['elapsed_seconds'] = timeline['timestamp_seconds_interpolated'] - start_time
        timeline['elapsed_time_readable'] = timeline['elapsed_seconds'].apply(
            lambda x: f"{int(x//60):02d}:{int(x%60):02d}.{int((x%1)*1000):03d}"
        )

    # Clean up temporary columns
    cols_to_drop = ['timestamp_seconds', 'interpolated_datetime']
    timeline.drop(columns=[c for c in cols_to_drop if c in timeline.columns], inplace=True, errors='ignore')

    return timeline

def generate_statistics(timeline):
    """Generate statistics about the timeline"""
    print("=" * 80)
    print("TIMELINE STATISTICS")
    print("=" * 80)
    print()

    print(f"Total frames: {len(timeline)}")

    if 'interpolated_time_readable' in timeline.columns:
        print(f"Start time: {timeline['interpolated_time_readable'].iloc[0]}")
        print(f"End time: {timeline['interpolated_time_readable'].iloc[-1]}")

    if 'elapsed_seconds' in timeline.columns:
        total_duration = timeline['elapsed_seconds'].iloc[-1]
        print(f"Total duration: {total_duration:.2f} seconds ({total_duration/60:.2f} minutes)")

    if 'time_delta_seconds' in timeline.columns:
        avg_fps = 1 / timeline['time_delta_seconds'].mean()
        print(f"Average FPS (from interpolation): {avg_fps:.2f}")

    print()

    # Temperature range
    if 'IR_ScaleLow' in timeline.columns and 'IR_ScaleHigh' in timeline.columns:
        temp_low_range = (timeline['IR_ScaleLow'].min(), timeline['IR_ScaleLow'].max())
        temp_high_range = (timeline['IR_ScaleHigh'].min(), timeline['IR_ScaleHigh'].max())
        print(f"Temperature scale low range: {temp_low_range[0]:.1f} to {temp_low_range[1]:.1f}")
        print(f"Temperature scale high range: {temp_high_range[0]:.1f} to {temp_high_range[1]:.1f}")

    # Zoom range
    if 'IR_ZoomPos' in timeline.columns:
        zoom_range = (timeline['IR_ZoomPos'].min(), timeline['IR_ZoomPos'].max())
        print(f"Zoom position range: {zoom_range[0]:.0f} to {zoom_range[1]:.0f}")

    print()

def get_video_info(video_path):
    """Get video frame count and properties using OpenCV"""
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return None

    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fps = cap.get(cv2.CAP_PROP_FPS)
    cap.release()

    return {'frame_count': frame_count, 'fps': fps}

def main():
    """Main execution"""
    parser = argparse.ArgumentParser(
        description='Create frame-by-frame timeline with interpolated timestamps',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Example usage:
  %(prog)s metadata_structured.csv -v video.mp4 -o timeline.csv
  %(prog)s metadata_structured.csv --frames 7498 --offset 12023
  %(prog)s metadata_structured.csv -v video.mp4 --offset 12023 -o output.csv

Note: Either provide --video-file for auto-detection, or specify --frames manually.
      The thermal frame offset can be found from the metadata CSV (minimum IR_frameNum).
        """
    )

    parser.add_argument(
        'metadata_csv',
        help='Path to the metadata_structured.csv file'
    )

    parser.add_argument(
        '-v', '--video-file',
        help='Path to video file (for auto-detecting frame count)'
    )

    parser.add_argument(
        '-f', '--frames',
        type=int,
        help='Total number of video frames (if not using --video-file)'
    )

    parser.add_argument(
        '--offset',
        type=int,
        help='Thermal frame offset (frame number at video start). If not provided, uses minimum IR_frameNum from metadata'
    )

    parser.add_argument(
        '-o', '--output',
        default='frame_by_frame_timeline.csv',
        help='Output CSV file path (default: frame_by_frame_timeline.csv)'
    )

    args = parser.parse_args()

    print("=" * 80)
    print("FRAME-BY-FRAME TIMELINE GENERATOR")
    print("=" * 80)
    print()

    # Check if metadata exists
    if not os.path.exists(args.metadata_csv):
        print(f"[ERROR] Metadata CSV not found: {args.metadata_csv}")
        print("Please run analyze_thermal_metadata.py first.")
        return 1

    # Load metadata
    print(f"Loading metadata from: {args.metadata_csv}")
    df = pd.read_csv(args.metadata_csv)
    print(f"[OK] Loaded {len(df)} metadata records")
    print()

    # Determine thermal frame offset
    if args.offset is not None:
        thermal_frame_offset = args.offset
        print(f"Using provided thermal frame offset: {thermal_frame_offset}")
    else:
        thermal_frame_offset = int(df['IR_frameNum'].min())
        print(f"Auto-detected thermal frame offset: {thermal_frame_offset} (minimum IR_frameNum)")
    print()

    # Determine total video frames
    total_video_frames = None

    if args.video_file:
        print(f"Analyzing video file: {args.video_file}")
        if not os.path.exists(args.video_file):
            print(f"[ERROR] Video file not found: {args.video_file}")
            return 1

        video_info = get_video_info(args.video_file)
        if video_info is None:
            print("[ERROR] Could not open video file")
            return 1

        total_video_frames = video_info['frame_count']
        print(f"[OK] Video has {total_video_frames} frames (FPS: {video_info['fps']:.2f})")
        print()
    elif args.frames:
        total_video_frames = args.frames
        print(f"Using provided frame count: {total_video_frames}")
        print()
    else:
        print("[ERROR] Must provide either --video-file or --frames")
        print("Use --help for usage information")
        return 1

    # Create frame-by-frame timeline
    timeline = interpolate_timestamps(df, total_video_frames, thermal_frame_offset)

    # Generate statistics
    generate_statistics(timeline)

    # Save to CSV
    print("=" * 80)
    print("SAVING OUTPUT")
    print("=" * 80)
    print()

    timeline.to_csv(args.output, index=False)
    print(f"[OK] Frame-by-frame timeline saved to:")
    print(f"    {args.output}")

    # Show file size
    file_size_kb = os.path.getsize(args.output) / 1024
    print(f"    File size: {file_size_kb:.2f} KB")
    print()

    # Show sample rows
    print("Sample rows (first 10 frames):")
    print("-" * 80)

    display_cols = ['video_frame', 'thermal_frame', 'interpolated_time_readable',
                   'elapsed_time_readable', 'IR_ScaleLow', 'IR_ScaleHigh']
    display_cols = [c for c in display_cols if c in timeline.columns]

    print(timeline[display_cols].head(10).to_string(index=False))
    print()

    print("=" * 80)
    print("COMPLETE!")
    print("=" * 80)

    return 0

if __name__ == "__main__":
    exit(main())

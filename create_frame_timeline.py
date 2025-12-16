"""
Create Frame-by-Frame Timeline CSV
Generates a CSV with one row per video frame, with interpolated timestamps
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import os

def interpolate_timestamps(df, total_video_frames, thermal_frame_offset=12023):
    """
    Create a complete timeline with one entry per video frame
    Interpolates timestamps between GPS readings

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

    # Method 1: Interpolate GPS tick
    print("Step 1: Interpolating GPS ticks...")

    # Create a mapping of thermal frame to GPS tick from metadata
    # Remove duplicates by keeping first occurrence
    gps_tick_map = df[['IR_frameNum', 'GPS_tck']].dropna().drop_duplicates(subset=['IR_frameNum'], keep='first')

    # Merge with timeline and interpolate
    timeline = timeline.merge(
        gps_tick_map.rename(columns={'IR_frameNum': 'thermal_frame'}),
        on='thermal_frame',
        how='left'
    )

    # Interpolate GPS_tck linearly
    timeline['GPS_tck_interpolated'] = timeline['GPS_tck'].interpolate(method='linear')

    # Forward fill and backward fill for any remaining NaNs at the edges
    timeline['GPS_tck_interpolated'] = timeline['GPS_tck_interpolated'].fillna(method='ffill').fillna(method='bfill')

    print(f"[OK] GPS ticks interpolated")
    print()

    # Method 2: Interpolate timestamps using GPS ticks
    print("Step 2: Interpolating timestamps using GPS ticks...")

    # Get GPS time data - find first valid GPS time and tick
    time_map = df[['IR_frameNum', 'GPS_Time', 'GPS_Time_dt', 'GPS_tck']].dropna(subset=['GPS_Time_dt', 'GPS_tck'])

    if len(time_map) > 0:
        # Get the first GPS time as reference
        reference_row = time_map.iloc[0]
        reference_time = reference_row['GPS_Time_dt']
        reference_tick = reference_row['GPS_tck']

        print(f"    Reference point: {reference_time} at GPS tick {reference_tick}")

        # Calculate timestamp for each frame based on GPS tick offset
        # GPS_tck is in milliseconds
        timeline['timestamp_seconds_interpolated'] = reference_time.timestamp() + (
            (timeline['GPS_tck_interpolated'] - reference_tick) / 1000.0
        )

        # Convert to datetime
        timeline['interpolated_datetime'] = pd.to_datetime(timeline['timestamp_seconds_interpolated'], unit='s')

        # Format as string matching original format
        timeline['interpolated_time'] = timeline['interpolated_datetime'].dt.strftime('%y-%m-%d,%H:%M:%S.%f').str[:-3]

        # Also create a more readable format
        timeline['interpolated_time_readable'] = timeline['interpolated_datetime'].dt.strftime('%Y-%m-%d %H:%M:%S.%f').str[:-3]

        # Keep track of original GPS time for comparison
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

    # Step 3: Add other metadata with forward fill
    print("Step 3: Adding other metadata fields...")

    # Fields to include
    metadata_fields = [
        'IR_ScaleLow', 'IR_ScaleHigh', 'IR_ZoomPos', 'IR_FocusPos',
        'PanTilt_Pan', 'PanTilt_Tilt', 'GPS_Lat', 'GPS_SatNum', 'GPS_Fix',
        'IR_ItoTscale', 'IR_TtoImul', 'IR_ItoTadd'
    ]

    for field in metadata_fields:
        if field in df.columns:
            field_map = df[['IR_frameNum', field]].dropna(subset=[field])
            # Remove duplicates by keeping first occurrence
            field_map = field_map.drop_duplicates(subset=['IR_frameNum'], keep='first')

            timeline = timeline.merge(
                field_map.rename(columns={'IR_frameNum': 'thermal_frame'}),
                on='thermal_frame',
                how='left',
                suffixes=('', '_new')
            )

            # Use forward fill to propagate values
            if field + '_new' in timeline.columns:
                timeline[field] = timeline[field + '_new'].fillna(method='ffill')
                timeline.drop(columns=[field + '_new'], inplace=True)
            else:
                timeline[field] = timeline[field].fillna(method='ffill')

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

def main():
    """Main execution"""

    print("=" * 80)
    print("FRAME-BY-FRAME TIMELINE GENERATOR")
    print("=" * 80)
    print()

    # Configuration
    metadata_csv = r"D:\MBRP\MetaData\analysis_output\metadata_structured.csv"
    output_csv = r"D:\MBRP\MetaData\analysis_output\frame_by_frame_timeline.csv"

    # Video parameters (from video analysis)
    total_video_frames = 7498
    thermal_frame_offset = 12023

    # Check if metadata exists
    if not os.path.exists(metadata_csv):
        print(f"[ERROR] Metadata CSV not found: {metadata_csv}")
        print("Please run analyze_thermal_metadata.py first.")
        return

    # Load metadata
    print(f"Loading metadata from: {metadata_csv}")
    df = pd.read_csv(metadata_csv)
    print(f"[OK] Loaded {len(df)} metadata records")
    print()

    # Create frame-by-frame timeline
    timeline = interpolate_timestamps(df, total_video_frames, thermal_frame_offset)

    # Generate statistics
    generate_statistics(timeline)

    # Save to CSV
    print("=" * 80)
    print("SAVING OUTPUT")
    print("=" * 80)
    print()

    timeline.to_csv(output_csv, index=False)
    print(f"[OK] Frame-by-frame timeline saved to:")
    print(f"    {output_csv}")

    # Show file size
    file_size_kb = os.path.getsize(output_csv) / 1024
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

if __name__ == "__main__":
    main()

"""
Process VIS (Visual) Video with Metadata - Complete Pipeline
Uses time-based mapping (GPS ticks are ground truth, VIS_frameNum is sparse)
"""

import os
import cv2
import pandas as pd
import numpy as np
import argparse
from datetime import datetime

def parse_asc_metadata(asc_path):
    """Parse ASC file and create structured dataframe"""
    data_records = []
    with open(asc_path, 'r') as f:
        for line_num, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            parts = line.split('=')
            if len(parts) == 2:
                data_records.append({
                    'line_number': line_num,
                    'parameter': parts[0].strip(),
                    'value': parts[1].strip()
                })

    # Create structured dataframe (use VIS_frameNum just as a record marker)
    structured_data = []
    current_entry = {}

    for record in data_records:
        param = record['parameter']
        current_entry[param] = record['value']
        current_entry['line_number'] = record['line_number']

        if param == 'VIS_frameNum':
            structured_data.append(current_entry.copy())

    df = pd.DataFrame(structured_data)

    # Convert numeric columns
    numeric_cols = ['GPS_tck', 'GPS_Lat', 'GPS_Long', 'GPS_SatNum', 'GPS_Fix',
                    'VIS_frameNum', 'VIS_ZoomPos', 'VIS_FocusPos',
                    'PanTilt_Pan', 'PanTilt_Tilt', 'line_number']

    for col in numeric_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors='coerce')

    if 'GPS_Long' in df.columns:
        df['GPS_Lon'] = df['GPS_Long']

    if 'GPS_Time' in df.columns:
        df['GPS_Time_dt'] = pd.to_datetime(df['GPS_Time'], format='%y-%m-%d,%H:%M:%S.%f', errors='coerce')

    return df

def create_frame_timeline(metadata_df, total_frames, video_fps):
    """Create compact frame-by-frame timeline using TIME-based mapping (not frame numbers)"""

    # Create complete frame range with timestamps
    video_frames = np.arange(0, total_frames)
    frame_timestamps = video_frames / video_fps  # Time in seconds from start

    timeline = pd.DataFrame({
        'video_frame': video_frames,
        'frame_timestamp_sec': frame_timestamps
    })

    # Get GPS tick range from metadata
    metadata_df = metadata_df.sort_values('GPS_tck').reset_index(drop=True)
    min_gps_tick = metadata_df['GPS_tck'].min()
    max_gps_tick = metadata_df['GPS_tck'].max()

    # Map video timestamps to GPS ticks (time-based, all frames use interpolated ticks)
    timeline['GPS_tck'] = min_gps_tick + (frame_timestamps * 1000)  # Convert to milliseconds

    # Create a mapping of GPS tick to metadata values
    metadata_df_clean = metadata_df.dropna(subset=['GPS_tck']).drop_duplicates(subset=['GPS_tck'], keep='first')

    # For each video frame, find nearest metadata by GPS tick
    timeline['GPS_tck_nearest'] = timeline['GPS_tck'].apply(
        lambda x: metadata_df_clean.iloc[(metadata_df_clean['GPS_tck'] - x).abs().argsort()[:1]]['GPS_tck'].values[0]
        if len(metadata_df_clean) > 0 else np.nan
    )

    # Mark frames with direct metadata match vs interpolated
    # Frames are "not interpolated" only if GPS_tck is very close to actual metadata tick
    timeline['is_interpolated'] = ~timeline['GPS_tck'].isin(metadata_df_clean['GPS_tck'])

    # Merge with metadata based on nearest GPS tick
    metadata_for_merge = metadata_df_clean.rename(columns={'GPS_tck': 'GPS_tck_nearest'})
    timeline = timeline.merge(metadata_for_merge, on='GPS_tck_nearest', how='left')

    # Convert GPS ticks to actual timestamps
    time_map = metadata_df[['GPS_Time_dt', 'GPS_tck']].dropna(subset=['GPS_Time_dt', 'GPS_tck'])

    if len(time_map) > 0:
        reference_row = time_map.iloc[0]
        reference_time = reference_row['GPS_Time_dt']
        reference_tick = reference_row['GPS_tck']

        timestamp_seconds = reference_time.timestamp() + (timeline['GPS_tck'] - reference_tick) / 1000.0
        timeline['timestamp'] = pd.to_datetime(timestamp_seconds, unit='s')

        # Calculate elapsed time
        start_time = timestamp_seconds.iloc[0]
        timeline['elapsed_sec'] = timestamp_seconds - start_time

    # Rename metadata fields to compact names and forward/backward fill
    metadata_fields = {
        'VIS_ZoomPos': 'zoom',
        'VIS_FocusPos': 'focus',
        'PanTilt_Pan': 'pan',
        'PanTilt_Tilt': 'tilt',
        'GPS_Lat': 'GPS_lat',
        'GPS_Lon': 'GPS_lon',
        'GPS_Fix': 'GPS_fix'
    }

    for old_field, new_field in metadata_fields.items():
        if old_field in timeline.columns:
            timeline[new_field] = timeline[old_field].bfill().ffill()
            if old_field != new_field:
                timeline.drop(columns=[old_field], inplace=True)

    # Clean up temporary columns
    timeline.drop(columns=['GPS_tck_nearest', 'frame_timestamp_sec', 'line_number', 'VIS_frameNum', 'GPS_Long', 'GPS_Time', 'GPS_Time_dt', 'GPS_SatNum'],
                  errors='ignore', inplace=True)

    # Select and order final columns (compact format for VIS)
    final_cols = ['video_frame', 'timestamp', 'is_interpolated', 'elapsed_sec', 'GPS_tck',
                  'GPS_lat', 'GPS_lon', 'GPS_fix', 'zoom', 'focus', 'pan', 'tilt']

    return timeline[[col for col in final_cols if col in timeline.columns]]

def overlay_video(input_path, timeline_df, output_path, show_preview=False):
    """Overlay timestamp on video"""
    cap = cv2.VideoCapture(input_path)
    if not cap.isOpened():
        print("[ERROR] Could not open video")
        return False

    fps = cap.get(cv2.CAP_PROP_FPS)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    out = cv2.VideoWriter(output_path, fourcc, fps, (width, height))

    if not out.isOpened():
        print("[ERROR] Could not create output video")
        cap.release()
        return False

    print(f"Processing {total_frames} frames...")

    frame_idx = 0
    progress_interval = max(1, total_frames // 20)

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        if frame_idx < len(timeline_df):
            row = timeline_df.iloc[frame_idx]

            # Get metadata (using new compact column names)
            timestamp_dt = row.get('timestamp', pd.NaT)
            timestamp = timestamp_dt.strftime('%Y-%m-%d %H:%M:%S.%f')[:-3] if pd.notna(timestamp_dt) else 'N/A'
            elapsed_sec = row.get('elapsed_sec', 0)
            elapsed = f"{int(elapsed_sec//60):02d}:{int(elapsed_sec%60):02d}.{int((elapsed_sec%1)*1000):03d}" if pd.notna(elapsed_sec) else 'N/A'
            zoom = row.get('zoom', np.nan)
            focus = row.get('focus', np.nan)

            # Overlay text
            font = cv2.FONT_HERSHEY_SIMPLEX
            y = 30

            # Frame info
            cv2.rectangle(frame, (5, y-25), (400, y+5), (0,0,0), -1)
            cv2.putText(frame, f"Video Frame: {frame_idx}", (10, y), font, 0.6, (255,255,0), 2)
            y += 40

            # Timestamp
            cv2.rectangle(frame, (5, y-25), (550, y+5), (0,0,0), -1)
            cv2.putText(frame, f"Time: {timestamp}", (10, y), font, 0.6, (0,255,255), 2)
            y += 40

            # Elapsed
            cv2.rectangle(frame, (5, y-25), (350, y+5), (0,0,0), -1)
            cv2.putText(frame, f"Elapsed: {elapsed}", (10, y), font, 0.6, (0,255,0), 2)
            y += 40

            # Zoom & Focus
            if pd.notna(zoom):
                cv2.rectangle(frame, (5, y-25), (300, y+5), (0,0,0), -1)
                cv2.putText(frame, f"Zoom: {zoom:.0f}", (10, y), font, 0.5, (200,200,200), 1)
                y += 30

            if pd.notna(focus):
                cv2.rectangle(frame, (5, y-25), (300, y+5), (0,0,0), -1)
                cv2.putText(frame, f"Focus: {focus:.0f}", (10, y), font, 0.5, (200,200,200), 1)

            # Large time display (bottom right)
            if timestamp != 'N/A':
                time_only = timestamp.split()[1] if len(timestamp.split()) > 1 else timestamp
                cv2.rectangle(frame, (width-310, height-70), (width-5, height-5), (0,0,0), -1)
                cv2.putText(frame, time_only, (width-300, height-40), font, 0.8, (255,255,255), 2)
                cv2.putText(frame, f"[{elapsed}]", (width-300, height-15), font, 0.6, (150,255,150), 1)

        out.write(frame)

        if show_preview:
            preview = cv2.resize(frame, (1280, int(1280*height/width))) if width > 1280 else frame
            cv2.imshow('Preview (Q=quit)', preview)
            if cv2.waitKey(1) & 0xFF == ord('q'):
                break

        if frame_idx % progress_interval == 0:
            print(f"  {100*frame_idx/total_frames:.1f}% ({frame_idx}/{total_frames})")

        frame_idx += 1

    cap.release()
    out.release()
    if show_preview:
        cv2.destroyAllWindows()

    return True

def main():
    parser = argparse.ArgumentParser(description='Process VIS (visual) video with metadata (TIME-BASED MAPPING)')
    parser.add_argument('asc_file', help='ASC metadata file')
    parser.add_argument('video_file', help='VIS video file')
    parser.add_argument('-o', '--output-dir', help='Output directory (default: auto-generated)')
    parser.add_argument('--no-overlay', action='store_true', help='Skip video overlay generation')
    parser.add_argument('--preview', action='store_true', help='Show preview while processing')

    args = parser.parse_args()

    if not os.path.exists(args.asc_file):
        print(f"[ERROR] ASC file not found: {args.asc_file}")
        return 1

    if not os.path.exists(args.video_file):
        print(f"[ERROR] Video file not found: {args.video_file}")
        return 1

    # Auto-generate output directory
    if args.output_dir is None:
        video_dir = os.path.dirname(os.path.abspath(args.video_file))
        video_name = os.path.splitext(os.path.basename(args.video_file))[0]
        args.output_dir = os.path.join(video_dir, f"{video_name}_output")

    os.makedirs(args.output_dir, exist_ok=True)

    print("=" * 80)
    print("VIS (VISUAL) VIDEO PROCESSING - TIME-BASED MAPPING")
    print("=" * 80)
    print(f"Video:  {args.video_file}")
    print(f"ASC:    {args.asc_file}")
    print(f"Output: {args.output_dir}")
    print()

    # Parse metadata
    print("Parsing ASC metadata...")
    metadata_df = parse_asc_metadata(args.asc_file)
    print(f"  Found {len(metadata_df)} metadata records")
    print(f"  (VIS_frameNum is sparse - using GPS tick time-based mapping)")

    # Save metadata CSV
    metadata_csv = os.path.join(args.output_dir, 'vis_metadata.csv')
    metadata_df.to_csv(metadata_csv, index=False)
    print(f"  Saved: {os.path.basename(metadata_csv)}")
    print()

    # Get video info
    print("Analyzing video...")
    cap = cv2.VideoCapture(args.video_file)
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fps = cap.get(cv2.CAP_PROP_FPS)
    cap.release()
    print(f"  {total_frames} frames at {fps:.2f} fps")
    print(f"  Duration: {total_frames/fps:.2f} seconds")
    print()

    # Create timeline
    print("Creating frame timeline (time-based mapping)...")
    timeline_df = create_frame_timeline(metadata_df, total_frames, fps)

    # Save timeline with millisecond-formatted timestamps
    timeline_csv = os.path.join(args.output_dir, 'vis_timeline.csv')
    timeline_to_save = timeline_df.copy()
    if 'timestamp' in timeline_to_save.columns:
        timeline_to_save['timestamp'] = timeline_to_save['timestamp'].dt.strftime('%Y-%m-%d %H:%M:%S.%f').str[:-3]
    timeline_to_save.to_csv(timeline_csv, index=False)
    print(f"  Saved: {os.path.basename(timeline_csv)} ({len(timeline_df)} frames)")
    print()

    # Overlay video
    if not args.no_overlay:
        print("Generating overlay video...")
        output_video = os.path.join(args.output_dir, f"{os.path.splitext(os.path.basename(args.video_file))[0]}_timestamped.mp4")
        success = overlay_video(args.video_file, timeline_df, output_video, args.preview)
        if success:
            size_mb = os.path.getsize(output_video) / (1024*1024)
            print(f"  Saved: {os.path.basename(output_video)} ({size_mb:.1f} MB)")
        print()

    print("=" * 80)
    print("COMPLETE!")
    print("=" * 80)
    print(f"Output: {args.output_dir}/")
    print(f"  - vis_metadata.csv")
    print(f"  - vis_timeline.csv")
    if not args.no_overlay:
        print(f"  - {os.path.splitext(os.path.basename(args.video_file))[0]}_timestamped.mp4")

    return 0

if __name__ == "__main__":
    exit(main())

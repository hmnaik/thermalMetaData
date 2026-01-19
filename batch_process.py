"""
Batch Process IR/VIS Videos - Extract Compact Frame-Level Metadata
Recursively scans directories, processes all video+ASC pairs, outputs compact files
"""

import os
import cv2
import pandas as pd
import numpy as np
import argparse
from datetime import datetime
import time
from pathlib import Path

def find_video_pairs(root_dir, pattern=None, recursive=True):
    """Find all .mp4 files with matching .asc files"""
    videos = []

    if recursive:
        pattern_str = f"**/{pattern}" if pattern else "**/*.mp4"
        mp4_files = list(Path(root_dir).rglob("*.mp4") if not pattern else Path(root_dir).rglob(pattern_str))
    else:
        pattern_str = pattern if pattern else "*.mp4"
        mp4_files = list(Path(root_dir).glob(pattern_str))

    for mp4_path in mp4_files:
        asc_path = Path(str(mp4_path) + ".asc")
        if asc_path.exists():
            # Detect type from filename
            name_lower = mp4_path.stem.lower()
            if '_ir_' in name_lower or name_lower.startswith('ir_') or name_lower.endswith('_ir'):
                video_type = 'IR'
            elif '_vis_' in name_lower or name_lower.startswith('vis_') or name_lower.endswith('_vis'):
                video_type = 'VIS'
            else:
                video_type = 'UNKNOWN'

            videos.append({
                'video_path': str(mp4_path),
                'asc_path': str(asc_path),
                'name': mp4_path.stem,
                'type': video_type,
                'relative_path': str(mp4_path.relative_to(root_dir))
            })

    return videos

def detect_pairs(videos):
    """Detect IR/VIS pairs based on base name"""
    # Group by base name (remove _ir_ or _vis_)
    base_names = {}
    for vid in videos:
        base = vid['name'].replace('_ir_', '_X_').replace('_vis_', '_X_')
        base = base.replace('_ir', '_X').replace('_vis', '_X')

        if base not in base_names:
            base_names[base] = []
        base_names[base].append(vid)

    # Find pairs
    for base, vids in base_names.items():
        if len(vids) == 2:
            ir_vid = next((v for v in vids if v['type'] == 'IR'), None)
            vis_vid = next((v for v in vids if v['type'] == 'VIS'), None)

            if ir_vid and vis_vid:
                pair_id = base.replace('_X_', '_').replace('_X', '')
                ir_vid['pair_id'] = pair_id
                ir_vid['paired_video'] = vis_vid['name']
                vis_vid['pair_id'] = pair_id
                vis_vid['paired_video'] = ir_vid['name']

    return videos

def parse_asc_metadata(asc_path, video_type):
    """Parse ASC file - lightweight version"""
    data_records = []
    with open(asc_path, 'r') as f:
        for line_num, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            parts = line.split('=')
            if len(parts) == 2:
                data_records.append({
                    'parameter': parts[0].strip(),
                    'value': parts[1].strip()
                })

    # Create structured dataframe
    structured_data = []
    current_entry = {}
    frame_field = 'IR_frameNum' if video_type == 'IR' else 'VIS_frameNum'

    for record in data_records:
        param = record['parameter']
        current_entry[param] = record['value']

        if param == frame_field:
            structured_data.append(current_entry.copy())

    df = pd.DataFrame(structured_data)

    # Convert numeric columns
    numeric_cols = ['GPS_tck', 'GPS_Lat', 'GPS_Long', 'GPS_SatNum', 'GPS_Fix',
                    'IR_frameNum', 'IR_ScaleLow', 'IR_ScaleHigh', 'IR_ZoomPos', 'IR_FocusPos',
                    'VIS_frameNum', 'VIS_ZoomPos', 'VIS_FocusPos',
                    'PanTilt_Pan', 'PanTilt_Tilt']

    for col in numeric_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors='coerce')

    if 'GPS_Long' in df.columns:
        df['GPS_Lon'] = df['GPS_Long']

    if 'GPS_Time' in df.columns:
        df['GPS_Time_dt'] = pd.to_datetime(df['GPS_Time'], format='%y-%m-%d,%H:%M:%S.%f', errors='coerce')

    return df

def create_compact_ir_timeline(metadata_df, total_frames, frame_offset):
    """Create compact IR timeline - essential columns only"""
    video_frames = np.arange(0, total_frames)
    ir_frames = frame_offset + video_frames

    timeline = pd.DataFrame({
        'video_frame': video_frames,
        'IR_frameNum': ir_frames
    })

    metadata_df = metadata_df.sort_values('IR_frameNum').reset_index(drop=True)

    # Map GPS ticks and mark interpolation
    gps_tick_map = metadata_df[['IR_frameNum', 'GPS_tck']].dropna().drop_duplicates(subset=['IR_frameNum'], keep='first')
    timeline = timeline.merge(gps_tick_map, on='IR_frameNum', how='left')

    # Mark which frames have actual ASC data (not interpolated)
    timeline['is_interpolated'] = timeline['GPS_tck'].isna()

    # Interpolate GPS ticks for frames without data
    timeline['GPS_tck'] = timeline['GPS_tck'].interpolate(method='linear').bfill().ffill()

    # Convert to timestamps
    time_map = metadata_df[['IR_frameNum', 'GPS_Time_dt', 'GPS_tck']].dropna(subset=['GPS_Time_dt', 'GPS_tck'])

    if len(time_map) > 0:
        reference_row = time_map.iloc[0]
        reference_time = reference_row['GPS_Time_dt']
        reference_tick = reference_row['GPS_tck']

        timeline['timestamp_seconds'] = reference_time.timestamp() + (timeline['GPS_tck'] - reference_tick) / 1000.0
        timeline['timestamp'] = pd.to_datetime(timeline['timestamp_seconds'], unit='s')

        start_time = timeline['timestamp_seconds'].iloc[0]
        timeline['elapsed_sec'] = timeline['timestamp_seconds'] - start_time

    # Add essential metadata fields with bfill/ffill
    essential_fields = ['IR_ScaleLow', 'IR_ScaleHigh', 'IR_ZoomPos', 'IR_FocusPos',
                       'PanTilt_Pan', 'PanTilt_Tilt', 'GPS_Lat', 'GPS_Lon', 'GPS_Fix']

    for field in essential_fields:
        if field in metadata_df.columns:
            field_map = metadata_df[['IR_frameNum', field]].dropna(subset=[field]).drop_duplicates(subset=['IR_frameNum'], keep='first')
            timeline = timeline.merge(field_map, on='IR_frameNum', how='left')
            timeline[field] = timeline[field].bfill().ffill()

    # Rename for compact output
    rename_map = {
        'IR_ScaleLow': 'temp_low',
        'IR_ScaleHigh': 'temp_high',
        'IR_ZoomPos': 'zoom',
        'IR_FocusPos': 'focus',
        'PanTilt_Pan': 'pan',
        'PanTilt_Tilt': 'tilt',
        'GPS_Lat': 'GPS_lat',
        'GPS_Lon': 'GPS_lon',
        'GPS_Fix': 'GPS_fix'
    }
    timeline.rename(columns=rename_map, inplace=True)

    # Select final columns (timestamp stays as datetime, is_interpolated added)
    final_cols = ['video_frame', 'IR_frameNum', 'timestamp', 'is_interpolated', 'elapsed_sec', 'GPS_tck',
                  'temp_low', 'temp_high', 'GPS_lat', 'GPS_lon', 'GPS_fix',
                  'zoom', 'focus', 'pan', 'tilt']

    return timeline[[col for col in final_cols if col in timeline.columns]]

def create_compact_vis_timeline(metadata_df, total_frames, video_fps):
    """Create compact VIS timeline - time-based mapping"""
    video_frames = np.arange(0, total_frames)
    frame_timestamps = video_frames / video_fps

    timeline = pd.DataFrame({
        'video_frame': video_frames,
        'frame_timestamp_sec': frame_timestamps
    })

    metadata_df = metadata_df.sort_values('GPS_tck').reset_index(drop=True)
    min_gps_tick = metadata_df['GPS_tck'].min()

    # Map video timestamps to GPS ticks (time-based, all frames use calculated ticks)
    timeline['GPS_tck'] = min_gps_tick + (frame_timestamps * 1000)

    # Find nearest metadata by GPS tick
    metadata_clean = metadata_df.dropna(subset=['GPS_tck']).drop_duplicates(subset=['GPS_tck'], keep='first')

    # Mark frames with direct metadata match vs interpolated
    timeline['is_interpolated'] = ~timeline['GPS_tck'].isin(metadata_clean['GPS_tck'])

    timeline['GPS_tck_nearest'] = timeline['GPS_tck'].apply(
        lambda x: metadata_clean.iloc[(metadata_clean['GPS_tck'] - x).abs().argsort()[:1]]['GPS_tck'].values[0]
        if len(metadata_clean) > 0 else np.nan
    )

    # Merge with metadata
    metadata_for_merge = metadata_clean.rename(columns={'GPS_tck': 'GPS_tck_nearest'})
    timeline = timeline.merge(metadata_for_merge, on='GPS_tck_nearest', how='left')

    # Convert GPS ticks to timestamps
    time_map = metadata_df[['GPS_Time_dt', 'GPS_tck']].dropna(subset=['GPS_Time_dt', 'GPS_tck'])

    if len(time_map) > 0:
        reference_row = time_map.iloc[0]
        reference_time = reference_row['GPS_Time_dt']
        reference_tick = reference_row['GPS_tck']

        timeline['timestamp_seconds'] = reference_time.timestamp() + (timeline['GPS_tck'] - reference_tick) / 1000.0
        timeline['timestamp'] = pd.to_datetime(timeline['timestamp_seconds'], unit='s')

        start_time = timeline['timestamp_seconds'].iloc[0]
        timeline['elapsed_sec'] = timeline['timestamp_seconds'] - start_time

    # Forward/backward fill metadata
    metadata_fields = ['VIS_ZoomPos', 'VIS_FocusPos', 'PanTilt_Pan', 'PanTilt_Tilt',
                      'GPS_Lat', 'GPS_Lon', 'GPS_Fix']

    for field in metadata_fields:
        if field in timeline.columns:
            timeline[field] = timeline[field].bfill().ffill()

    # Rename for compact output
    rename_map = {
        'VIS_ZoomPos': 'zoom',
        'VIS_FocusPos': 'focus',
        'PanTilt_Pan': 'pan',
        'PanTilt_Tilt': 'tilt',
        'GPS_Lat': 'GPS_lat',
        'GPS_Lon': 'GPS_lon',
        'GPS_Fix': 'GPS_fix'
    }
    timeline.rename(columns=rename_map, inplace=True)

    # Select final columns (timestamp stays as datetime, is_interpolated added)
    final_cols = ['video_frame', 'timestamp', 'is_interpolated', 'elapsed_sec', 'GPS_tck',
                  'GPS_lat', 'GPS_lon', 'GPS_fix', 'zoom', 'focus', 'pan', 'tilt']

    timeline = timeline[[col for col in final_cols if col in timeline.columns]]
    timeline.drop(columns=['GPS_tck_nearest', 'frame_timestamp_sec'], errors='ignore', inplace=True)

    return timeline

def process_single_video(video_info, output_dir, output_format, resume=False):
    """Process a single video and return result info"""
    result = {
        'video_name': video_info['name'],
        'type': video_info['type'],
        'pair_id': video_info.get('pair_id', ''),
        'paired_video': video_info.get('paired_video', ''),
        'status': 'error',
        'error_msg': '',
        'relative_path': video_info.get('relative_path', '')
    }

    try:
        # Maintain folder structure using relative path
        rel_path = Path(video_info['relative_path']).parent
        output_subdir = os.path.join(output_dir, str(rel_path))
        os.makedirs(output_subdir, exist_ok=True)

        output_base = os.path.join(output_subdir, video_info['name'])
        output_files = []

        if 'parquet' in output_format:
            output_files.append(output_base + '.parquet')
        if 'csv' in output_format:
            output_files.append(output_base + '.csv')

        if resume and all(os.path.exists(f) for f in output_files):
            result['status'] = 'skipped'
            return result

        # Get video info
        cap = cv2.VideoCapture(video_info['video_path'])
        if not cap.isOpened():
            result['error_msg'] = 'Video read error'
            return result

        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        fps = cap.get(cv2.CAP_PROP_FPS)
        cap.release()

        result['frames'] = total_frames
        result['duration_sec'] = total_frames / fps if fps > 0 else 0
        result['fps'] = fps

        # Parse metadata
        metadata_df = parse_asc_metadata(video_info['asc_path'], video_info['type'])

        if len(metadata_df) == 0:
            result['error_msg'] = 'ASC parse failed - no data'
            return result

        # Create compact timeline
        if video_info['type'] == 'IR':
            frame_offset = int(metadata_df['IR_frameNum'].min())
            timeline = create_compact_ir_timeline(metadata_df, total_frames, frame_offset)
        elif video_info['type'] == 'VIS':
            timeline = create_compact_vis_timeline(metadata_df, total_frames, fps)
        else:
            result['error_msg'] = 'Unknown video type'
            return result

        # Extract timing info with millisecond precision
        if 'timestamp' in timeline.columns:
            result['start_time'] = timeline['timestamp'].iloc[0].strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]
            result['end_time'] = timeline['timestamp'].iloc[-1].strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]

        # GPS validation
        if 'GPS_fix' in timeline.columns:
            gps_valid = timeline['GPS_fix'].notna().sum()
            gps_fix_pct = (timeline[timeline['GPS_fix'] > 0].shape[0] / len(timeline)) * 100
            result['GPS_valid'] = 'yes' if gps_fix_pct > 50 else 'no'
            result['GPS_fix_pct'] = gps_fix_pct

            if gps_fix_pct < 50:
                result['status'] = 'warning'
                result['error_msg'] = f'Low GPS coverage ({gps_fix_pct:.1f}%)'

        # Save output
        for fmt in output_format:
            output_file = output_base + ('.' + fmt)
            if fmt == 'parquet':
                timeline.to_parquet(output_file, index=False)
            elif fmt == 'csv':
                # Format timestamps to millisecond precision (3 decimal places)
                timeline_csv = timeline.copy()
                if 'timestamp' in timeline_csv.columns:
                    timeline_csv['timestamp'] = timeline_csv['timestamp'].dt.strftime('%Y-%m-%d %H:%M:%S.%f').str[:-3]
                timeline_csv.to_csv(output_file, index=False)

            file_size_mb = os.path.getsize(output_file) / (1024 * 1024)
            # Store relative path from output_dir
            result['output_file'] = str(Path(output_file).relative_to(output_dir))
            result['file_size_mb'] = file_size_mb

        if result['status'] != 'warning':
            result['status'] = 'success'

    except Exception as e:
        result['error_msg'] = str(e)
        result['status'] = 'error'

    return result

def main():
    parser = argparse.ArgumentParser(description='Batch process IR/VIS videos - extract compact metadata')
    parser.add_argument('input_dir', help='Root directory to scan (recursive)')
    parser.add_argument('-o', '--output-dir', help='Output directory (default: <input_dir>_batch_output)')
    parser.add_argument('--format', choices=['parquet', 'csv', 'both'], default='parquet',
                       help='Output format (default: parquet)')
    parser.add_argument('--type', choices=['IR', 'VIS'], help='Process only IR or VIS videos')
    parser.add_argument('--pattern', help='Filename pattern (e.g., "flight1*")')
    parser.add_argument('--no-recursive', action='store_true', help='Disable recursive scanning')
    parser.add_argument('--resume', action='store_true', help='Skip already processed videos')
    parser.add_argument('--verbose', action='store_true', help='Verbose output')

    args = parser.parse_args()

    # Setup
    input_dir = os.path.abspath(args.input_dir)

    if args.output_dir:
        output_dir = os.path.abspath(args.output_dir)
    else:
        output_dir = input_dir + '_batch_output'

    os.makedirs(output_dir, exist_ok=True)

    output_format = ['parquet', 'csv'] if args.format == 'both' else [args.format]

    # Scan for videos
    print("=" * 80)
    print("BATCH PROCESSING - COMPACT METADATA EXTRACTION")
    print("=" * 80)
    print(f"Input:  {input_dir}")
    print(f"Output: {output_dir}")
    print(f"Format: {', '.join(output_format)}")
    print(f"Recursive: {'Yes' if not args.no_recursive else 'No'}")
    if args.resume:
        print("Resume: Yes (skipping existing)")
    print()

    print("Scanning for videos...")
    start_time = time.time()

    videos = find_video_pairs(input_dir, args.pattern, not args.no_recursive)

    if args.type:
        videos = [v for v in videos if v['type'] == args.type]

    videos = detect_pairs(videos)

    # Statistics
    ir_count = sum(1 for v in videos if v['type'] == 'IR')
    vis_count = sum(1 for v in videos if v['type'] == 'VIS')
    paired_count = sum(1 for v in videos if 'pair_id' in v)

    print(f"Found: {len(videos)} videos")
    print(f"  IR:     {ir_count}")
    print(f"  VIS:    {vis_count}")
    print(f"  Paired: {paired_count // 2} sets")
    print()

    if len(videos) == 0:
        print("[WARNING] No videos found!")
        return 1

    # Process videos
    print("=" * 80)
    print("PROCESSING")
    print("=" * 80)

    results = []
    success_count = 0
    warning_count = 0
    error_count = 0
    skipped_count = 0

    for idx, video in enumerate(videos, 1):
        print(f"[{idx}/{len(videos)}] {video['name']:<50}", end=' ')

        result = process_single_video(video, output_dir, output_format, args.resume)
        results.append(result)

        if result['status'] == 'success':
            success_count += 1
            print(f"OK ({result.get('frames', 0)} frames)")
        elif result['status'] == 'warning':
            warning_count += 1
            print(f"WARNING ({result['error_msg']})")
        elif result['status'] == 'skipped':
            skipped_count += 1
            print("SKIPPED")
        else:
            error_count += 1
            print(f"ERROR ({result['error_msg']})")

    # Save batch index
    print()
    print("Saving batch index...")
    index_df = pd.DataFrame(results)
    index_csv = os.path.join(output_dir, 'batch_index.csv')
    index_df.to_csv(index_csv, index=False)
    print(f"  Saved: {index_csv}")

    # Generate summary
    end_time = time.time()
    duration = end_time - start_time

    summary_path = os.path.join(output_dir, 'batch_summary.txt')
    with open(summary_path, 'w') as f:
        f.write("=" * 80 + "\n")
        f.write("BATCH PROCESSING SUMMARY\n")
        f.write("=" * 80 + "\n")
        f.write(f"Start time:    {datetime.fromtimestamp(start_time).strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"End time:      {datetime.fromtimestamp(end_time).strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"Duration:      {int(duration//60)}m {int(duration%60)}s\n\n")

        f.write(f"Input directory:  {input_dir}\n")
        f.write(f"Output directory: {output_dir}\n")
        f.write(f"Recursive scan:   {'Yes' if not args.no_recursive else 'No'}\n\n")

        f.write("=" * 80 + "\n")
        f.write("DISCOVERY\n")
        f.write("=" * 80 + "\n")
        f.write(f"Total videos found:  {len(videos)}\n")
        f.write(f"  IR videos:         {ir_count}\n")
        f.write(f"  VIS videos:        {vis_count}\n")
        f.write(f"  Paired sets:       {paired_count // 2}\n\n")

        f.write("=" * 80 + "\n")
        f.write("PROCESSING RESULTS\n")
        f.write("=" * 80 + "\n")
        f.write(f"Successfully processed:  {success_count} ({100*success_count/len(videos):.1f}%)\n")
        f.write(f"Warnings:                {warning_count} ({100*warning_count/len(videos):.1f}%)\n")
        f.write(f"Errors:                  {error_count} ({100*error_count/len(videos):.1f}%)\n")
        if args.resume:
            f.write(f"Skipped (--resume):      {skipped_count}\n")
        f.write("\n")

        # Total stats
        total_frames = index_df[index_df['status'].isin(['success', 'warning'])]['frames'].sum()
        total_duration = index_df[index_df['status'].isin(['success', 'warning'])]['duration_sec'].sum()

        f.write("=" * 80 + "\n")
        f.write("OUTPUT STATISTICS\n")
        f.write("=" * 80 + "\n")
        f.write(f"Total frames processed:  {total_frames:,} frames\n")
        f.write(f"Total video duration:    {int(total_duration//3600)}h {int((total_duration%3600)//60)}m {int(total_duration%60)}s\n")
        f.write(f"Output format:           {', '.join(output_format)}\n")

        if 'file_size_mb' in index_df.columns:
            total_size = index_df[index_df['status'].isin(['success', 'warning'])]['file_size_mb'].sum()
            f.write(f"Total output size:       {total_size:.1f} MB\n")
            f.write(f"Average file size:       {total_size/max(success_count+warning_count,1):.1f} KB\n")
        f.write("\n")

        # GPS coverage
        gps_valid = index_df[index_df['GPS_valid'] == 'yes'].shape[0]
        f.write("=" * 80 + "\n")
        f.write("GPS COVERAGE\n")
        f.write("=" * 80 + "\n")
        f.write(f"Videos with GPS fix:     {gps_valid} ({100*gps_valid/len(videos):.1f}%)\n\n")

        # Errors/Warnings
        if error_count > 0 or warning_count > 0:
            f.write("=" * 80 + "\n")
            f.write("ISSUES\n")
            f.write("=" * 80 + "\n")
            for result in results:
                if result['status'] in ['error', 'warning']:
                    f.write(f"  {result['status'].upper()}: {result['video_name']} ({result['error_msg']})\n")
            f.write("\n")

        f.write("=" * 80 + "\n")
        f.write("FILES\n")
        f.write("=" * 80 + "\n")
        f.write(f"Master index: {os.path.basename(index_csv)}\n")
        f.write(f"This summary: {os.path.basename(summary_path)}\n\n")

        f.write("=" * 80 + "\n")
        f.write("NEXT STEPS\n")
        f.write("=" * 80 + "\n")
        f.write("1. Review batch_index.csv for overview\n")
        f.write("2. Load compact files for AI/ML:\n\n")
        f.write("   import pandas as pd\n")
        f.write(f"   df = pd.read_{'parquet' if 'parquet' in output_format else 'csv'}('video_name.{'parquet' if 'parquet' in output_format else 'csv'}')\n\n")
        f.write("3. Generate overlay videos for specific files:\n\n")
        f.write("   python process_ir_video.py video.mp4.asc video.mp4\n")
        f.write("   python process_vis_video.py video.mp4.asc video.mp4\n")
        f.write("=" * 80 + "\n")

    print(f"  Saved: {summary_path}")
    print()

    # Final summary
    print("=" * 80)
    print("COMPLETE!")
    print("=" * 80)
    print(f"Processed: {success_count + warning_count}/{len(videos)} videos")
    print(f"Success:   {success_count}")
    print(f"Warnings:  {warning_count}")
    print(f"Errors:    {error_count}")
    if args.resume:
        print(f"Skipped:   {skipped_count}")
    print(f"Duration:  {int(duration//60)}m {int(duration%60)}s")
    print()
    print(f"Output: {output_dir}/")
    print(f"  - batch_index.csv ({len(results)} videos)")
    print(f"  - batch_summary.txt")
    print(f"  - {success_count + warning_count} compact files")

    return 0

if __name__ == "__main__":
    exit(main())

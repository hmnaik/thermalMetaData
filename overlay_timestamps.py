"""
Overlay Timestamps on Thermal Video
Maps metadata from ASC file to video frames and overlays timestamp information
"""

import cv2
import pandas as pd
import numpy as np
from datetime import datetime
import os

def load_metadata(csv_path):
    """Load the structured metadata CSV"""
    df = pd.read_csv(csv_path)

    # Parse GPS time if not already parsed
    if 'GPS_Time_parsed' in df.columns:
        df['GPS_Time_parsed'] = pd.to_datetime(df['GPS_Time_parsed'], errors='coerce')

    # Sort by frame number for efficient lookup
    df = df.sort_values('IR_frameNum').reset_index(drop=True)

    return df

def find_closest_metadata(df, thermal_frame_num):
    """
    Find metadata for the closest thermal frame number
    Uses binary search for efficiency
    """
    # Find the closest frame
    idx = (df['IR_frameNum'] - thermal_frame_num).abs().idxmin()
    return df.iloc[idx]

def overlay_text_with_background(frame, text, position, font_scale=0.7,
                                  thickness=2, bg_color=(0, 0, 0),
                                  text_color=(255, 255, 255), padding=5):
    """
    Draw text with a background rectangle for better visibility
    """
    font = cv2.FONT_HERSHEY_SIMPLEX

    # Get text size
    (text_width, text_height), baseline = cv2.getTextSize(text, font, font_scale, thickness)

    x, y = position

    # Draw background rectangle
    cv2.rectangle(frame,
                  (x - padding, y - text_height - padding),
                  (x + text_width + padding, y + baseline + padding),
                  bg_color,
                  -1)  # Filled rectangle

    # Draw text
    cv2.putText(frame, text, (x, y), font, font_scale, text_color, thickness)

    return y + text_height + baseline + padding * 2

def process_video(input_video_path, metadata_csv_path, output_video_path,
                  thermal_frame_offset=12023, show_preview=False):
    """
    Process video and overlay timestamps from metadata

    Parameters:
    -----------
    input_video_path : str
        Path to input video file
    metadata_csv_path : str
        Path to metadata CSV file
    output_video_path : str
        Path to output video file
    thermal_frame_offset : int
        The thermal frame number that corresponds to video frame 0
        Default: 12023 (first thermal frame in the metadata)
    show_preview : bool
        Whether to show a preview window while processing
    """

    print("=" * 80)
    print("THERMAL VIDEO TIMESTAMP OVERLAY")
    print("=" * 80)
    print()

    # Load metadata
    print("Loading metadata...")
    metadata_df = load_metadata(metadata_csv_path)
    print(f"[OK] Loaded {len(metadata_df)} metadata records")
    print(f"    Thermal frame range: {metadata_df['IR_frameNum'].min():.0f} to {metadata_df['IR_frameNum'].max():.0f}")
    print()

    # Open input video
    print(f"Opening video: {input_video_path}")
    cap = cv2.VideoCapture(input_video_path)

    if not cap.isOpened():
        print("[ERROR] Could not open video file!")
        return

    # Get video properties
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fps = cap.get(cv2.CAP_PROP_FPS)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    print(f"[OK] Video properties:")
    print(f"    Total frames: {total_frames}")
    print(f"    FPS: {fps}")
    print(f"    Resolution: {width}x{height}")
    print(f"    Duration: {total_frames/fps:.2f} seconds")
    print()

    # Setup video writer
    print(f"Creating output video: {output_video_path}")
    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    out = cv2.VideoWriter(output_video_path, fourcc, fps, (width, height))

    if not out.isOpened():
        print("[ERROR] Could not create output video file!")
        cap.release()
        return

    print("[OK] Output video writer initialized")
    print()
    print(f"Processing {total_frames} frames...")
    print(f"Using thermal frame offset: {thermal_frame_offset}")
    print("(Video frame 0 = Thermal frame {})".format(thermal_frame_offset))
    print()

    # Process frames
    frame_idx = 0
    frames_with_metadata = 0
    last_valid_metadata = None

    # Progress tracking
    progress_interval = max(1, total_frames // 20)  # Update progress 20 times

    while True:
        ret, frame = cap.read()

        if not ret:
            break

        # Calculate corresponding thermal frame number
        thermal_frame_num = thermal_frame_offset + frame_idx

        # Get metadata for this frame
        try:
            metadata = find_closest_metadata(metadata_df, thermal_frame_num)
            frames_with_metadata += 1
            last_valid_metadata = metadata
        except:
            metadata = last_valid_metadata  # Use last valid metadata if lookup fails

        # Prepare overlay information
        if metadata is not None:
            # Extract key information
            actual_thermal_frame = metadata['IR_frameNum']
            gps_time = metadata['GPS_Time'] if pd.notna(metadata['GPS_Time']) else "N/A"
            gps_tick = metadata['GPS_tck'] if pd.notna(metadata['GPS_tck']) else 0
            temp_low = metadata['IR_ScaleLow'] if pd.notna(metadata['IR_ScaleLow']) else 0
            temp_high = metadata['IR_ScaleHigh'] if pd.notna(metadata['IR_ScaleHigh']) else 0
            zoom = metadata['IR_ZoomPos'] if pd.notna(metadata['IR_ZoomPos']) else 0

            # Create overlay text
            y_pos = 30

            # Line 1: Frame numbers
            text1 = f"Video Frame: {frame_idx} | Thermal Frame: {actual_thermal_frame:.0f}"
            y_pos = overlay_text_with_background(frame, text1, (10, y_pos),
                                                  font_scale=0.6, thickness=2,
                                                  bg_color=(0, 0, 0), text_color=(255, 255, 0))

            # Line 2: GPS Time
            text2 = f"Time: {gps_time}"
            y_pos = overlay_text_with_background(frame, text2, (10, y_pos),
                                                  font_scale=0.6, thickness=2,
                                                  bg_color=(0, 0, 0), text_color=(0, 255, 255))

            # Line 3: Temperature scale
            text3 = f"Temp Range: {temp_low:.1f} to {temp_high:.1f}"
            y_pos = overlay_text_with_background(frame, text3, (10, y_pos),
                                                  font_scale=0.6, thickness=2,
                                                  bg_color=(0, 0, 0), text_color=(0, 255, 0))

            # Line 4: GPS Tick
            text4 = f"GPS Tick: {gps_tick:.0f} ms"
            y_pos = overlay_text_with_background(frame, text4, (10, y_pos),
                                                  font_scale=0.5, thickness=1,
                                                  bg_color=(0, 0, 0), text_color=(200, 200, 200))

            # Line 5: Zoom position
            text5 = f"Zoom: {zoom:.0f}"
            overlay_text_with_background(frame, text5, (10, y_pos),
                                        font_scale=0.5, thickness=1,
                                        bg_color=(0, 0, 0), text_color=(200, 200, 200))

            # Add a timestamp in the corner (bottom right)
            if gps_time != "N/A":
                # Just the time part
                time_only = gps_time.split(',')[1] if ',' in gps_time else gps_time
                overlay_text_with_background(frame, time_only,
                                           (width - 250, height - 20),
                                           font_scale=1.0, thickness=2,
                                           bg_color=(0, 0, 0), text_color=(255, 255, 255))

        # Write frame to output
        out.write(frame)

        # Show preview if requested
        if show_preview:
            # Resize for preview if frame is too large
            preview_width = 1280
            if width > preview_width:
                scale = preview_width / width
                preview_frame = cv2.resize(frame, None, fx=scale, fy=scale)
            else:
                preview_frame = frame

            cv2.imshow('Processing Preview (Press Q to quit)', preview_frame)

            # Check for quit key
            if cv2.waitKey(1) & 0xFF == ord('q'):
                print("\n[WARNING] Processing interrupted by user")
                break

        # Progress update
        if frame_idx % progress_interval == 0:
            progress = (frame_idx / total_frames) * 100
            print(f"Progress: {progress:.1f}% ({frame_idx}/{total_frames} frames)")

        frame_idx += 1

    # Cleanup
    cap.release()
    out.release()
    if show_preview:
        cv2.destroyAllWindows()

    print()
    print("=" * 80)
    print("PROCESSING COMPLETE!")
    print("=" * 80)
    print(f"Processed frames: {frame_idx}")
    print(f"Frames with metadata: {frames_with_metadata}")
    print(f"Output saved to: {output_video_path}")
    print()

    # Check output file size
    if os.path.exists(output_video_path):
        file_size_mb = os.path.getsize(output_video_path) / (1024 * 1024)
        print(f"Output file size: {file_size_mb:.2f} MB")

def main():
    """Main execution"""

    # Configuration
    input_video = r"D:\MBRP\MetaData\test_ir_884.mp4"
    metadata_csv = r"D:\MBRP\MetaData\analysis_output\metadata_structured.csv"
    output_video = r"D:\MBRP\MetaData\test_ir_884_timestamped.mp4"

    # Thermal frame offset
    # This is the thermal frame number that corresponds to video frame 0
    # Based on the analysis, the first thermal frame is 12023
    thermal_frame_offset = 12023

    # Show preview window while processing? (Set to False for faster processing)
    show_preview = False

    # Check if files exist
    if not os.path.exists(input_video):
        print(f"[ERROR] Input video not found: {input_video}")
        return

    if not os.path.exists(metadata_csv):
        print(f"[ERROR] Metadata CSV not found: {metadata_csv}")
        print("Please run analyze_thermal_metadata.py first to generate the CSV file.")
        return

    # Process the video
    process_video(
        input_video_path=input_video,
        metadata_csv_path=metadata_csv,
        output_video_path=output_video,
        thermal_frame_offset=thermal_frame_offset,
        show_preview=show_preview
    )

if __name__ == "__main__":
    main()

"""
Overlay Interpolated Timestamps on Thermal Video
Uses the frame-by-frame timeline CSV with interpolated timestamps for smooth time display
"""

import cv2
import pandas as pd
import os
import argparse

def overlay_text_with_background(frame, text, position, font_scale=0.7,
                                  thickness=2, bg_color=(0, 0, 0),
                                  text_color=(255, 255, 255), padding=5):
    """Draw text with a background rectangle for better visibility"""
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

def process_video_v2(input_video_path, timeline_csv_path, output_video_path, show_preview=False):
    """
    Process video and overlay interpolated timestamps from frame-by-frame timeline

    Parameters:
    -----------
    input_video_path : str
        Path to input video file
    timeline_csv_path : str
        Path to frame-by-frame timeline CSV file
    output_video_path : str
        Path to output video file
    show_preview : bool
        Whether to show a preview window while processing
    """

    print("=" * 80)
    print("THERMAL VIDEO TIMESTAMP OVERLAY V2")
    print("(With Interpolated Per-Frame Timestamps)")
    print("=" * 80)
    print()

    # Load timeline
    print("Loading frame-by-frame timeline...")
    timeline_df = pd.read_csv(timeline_csv_path)
    print(f"[OK] Loaded {len(timeline_df)} frame entries")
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
    print(f"Processing {total_frames} frames with interpolated timestamps...")
    print()

    # Process frames
    frame_idx = 0
    progress_interval = max(1, total_frames // 20)  # Update progress 20 times

    while True:
        ret, frame = cap.read()

        if not ret:
            break

        # Get timeline data for this frame
        if frame_idx < len(timeline_df):
            frame_data = timeline_df.iloc[frame_idx]

            # Extract information
            thermal_frame = frame_data['thermal_frame']
            interpolated_time = frame_data['interpolated_time_readable'] if pd.notna(frame_data['interpolated_time_readable']) else "N/A"
            elapsed_time = frame_data['elapsed_time_readable'] if pd.notna(frame_data['elapsed_time_readable']) else "N/A"
            temp_low = frame_data['IR_ScaleLow'] if pd.notna(frame_data['IR_ScaleLow']) else 0
            temp_high = frame_data['IR_ScaleHigh'] if pd.notna(frame_data['IR_ScaleHigh']) else 0
            zoom = frame_data['IR_ZoomPos'] if pd.notna(frame_data['IR_ZoomPos']) else 0
            gps_tick = frame_data['GPS_tck_interpolated'] if pd.notna(frame_data['GPS_tck_interpolated']) else 0

            # Original GPS time if available
            gps_time_original = frame_data['GPS_Time_original'] if 'GPS_Time_original' in frame_data and pd.notna(frame_data['GPS_Time_original']) else None

            # Create overlay text
            y_pos = 30

            # Line 1: Frame numbers
            text1 = f"Video Frame: {frame_idx} | Thermal Frame: {thermal_frame:.0f}"
            y_pos = overlay_text_with_background(frame, text1, (10, y_pos),
                                                  font_scale=0.6, thickness=2,
                                                  bg_color=(0, 0, 0), text_color=(255, 255, 0))

            # Line 2: Interpolated timestamp (main display)
            text2 = f"Time: {interpolated_time}"
            y_pos = overlay_text_with_background(frame, text2, (10, y_pos),
                                                  font_scale=0.6, thickness=2,
                                                  bg_color=(0, 0, 0), text_color=(0, 255, 255))

            # Line 3: Elapsed time
            text3 = f"Elapsed: {elapsed_time}"
            y_pos = overlay_text_with_background(frame, text3, (10, y_pos),
                                                  font_scale=0.6, thickness=2,
                                                  bg_color=(0, 0, 0), text_color=(0, 255, 0))

            # Line 4: Temperature scale
            text4 = f"Temp Range: {temp_low:.1f} to {temp_high:.1f}"
            y_pos = overlay_text_with_background(frame, text4, (10, y_pos),
                                                  font_scale=0.5, thickness=1,
                                                  bg_color=(0, 0, 0), text_color=(200, 200, 200))

            # Line 5: GPS Tick and Zoom
            text5 = f"GPS Tick: {gps_tick:.0f} ms | Zoom: {zoom:.0f}"
            overlay_text_with_background(frame, text5, (10, y_pos),
                                        font_scale=0.5, thickness=1,
                                        bg_color=(0, 0, 0), text_color=(200, 200, 200))

            # Add interpolated time in the corner (bottom right) - large format
            if interpolated_time != "N/A":
                # Extract just the time part (HH:MM:SS.mmm)
                if len(interpolated_time.split()) > 1:
                    time_only = interpolated_time.split()[1]  # Get time part
                else:
                    time_only = interpolated_time

                overlay_text_with_background(frame, time_only,
                                           (width - 300, height - 60),
                                           font_scale=0.8, thickness=2,
                                           bg_color=(0, 0, 0), text_color=(255, 255, 255))

                # Add elapsed time below it
                overlay_text_with_background(frame, f"[{elapsed_time}]",
                                           (width - 300, height - 20),
                                           font_scale=0.6, thickness=1,
                                           bg_color=(0, 0, 0), text_color=(150, 255, 150))

            # If there's an original GPS time logged for this frame, show it
            if gps_time_original:
                overlay_text_with_background(frame, f"GPS: {gps_time_original}",
                                           (width - 300, 30),
                                           font_scale=0.4, thickness=1,
                                           bg_color=(50, 50, 0), text_color=(255, 255, 0))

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
    print(f"Output saved to: {output_video_path}")
    print()

    # Check output file size
    if os.path.exists(output_video_path):
        file_size_mb = os.path.getsize(output_video_path) / (1024 * 1024)
        print(f"Output file size: {file_size_mb:.2f} MB")

def main():
    """Main execution"""
    parser = argparse.ArgumentParser(
        description='Overlay interpolated timestamps on thermal video',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Example usage:
  %(prog)s input.mp4 timeline.csv output.mp4
  %(prog)s input.mp4 timeline.csv output.mp4 --preview
  %(prog)s input.mp4 frame_by_frame_timeline.csv timestamped.mp4

Note: The timeline CSV should be generated by create_frame_timeline.py first.
        """
    )

    parser.add_argument(
        'input_video',
        help='Path to input video file'
    )

    parser.add_argument(
        'timeline_csv',
        help='Path to frame-by-frame timeline CSV file'
    )

    parser.add_argument(
        'output_video',
        help='Path to output video file'
    )

    parser.add_argument(
        '--preview',
        action='store_true',
        help='Show preview window while processing (press Q to quit)'
    )

    args = parser.parse_args()

    # Check if files exist
    if not os.path.exists(args.input_video):
        print(f"[ERROR] Input video not found: {args.input_video}")
        return 1

    if not os.path.exists(args.timeline_csv):
        print(f"[ERROR] Timeline CSV not found: {args.timeline_csv}")
        print("Please run create_frame_timeline.py first to generate the timeline CSV.")
        return 1

    # Process the video
    process_video_v2(
        input_video_path=args.input_video,
        timeline_csv_path=args.timeline_csv,
        output_video_path=args.output_video,
        show_preview=args.preview
    )

    return 0

if __name__ == "__main__":
    exit(main())

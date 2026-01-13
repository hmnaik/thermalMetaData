"""
Thermal Camera Metadata Analyzer
Reads ASC metadata file from thermal camera and converts to CSV with visualizations
"""

import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from datetime import datetime
import numpy as np
import os
import argparse

def parse_asc_file(filepath):
    """
    Parse the ASC metadata file from thermal camera
    Returns a list of dictionaries with parsed data
    """
    data_records = []
    line_num = 0

    with open(filepath, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if '=' in line and line:
                # Split by = to get key=value
                key, value = line.split('=', 1)
                key = key.strip()
                value = value.strip()

                # Store each line as a separate record with line number
                record = {
                    'line_number': line_num,
                    'parameter': key,
                    'value': value
                }
                data_records.append(record)

            line_num += 1

    return data_records

def create_structured_dataframe(data_records):
    """
    Convert parsed records into a structured DataFrame
    Each row represents a time point with all available parameters
    """
    # First, create a simple DataFrame
    df = pd.DataFrame(data_records)

    # Pivot to get parameters as columns
    # Group by line_number to handle multiple parameters per line
    structured_data = []
    current_entry = {}

    for idx, row in df.iterrows():
        param = row['parameter']
        value = row['value']

        # Add parameter to current entry
        current_entry[param] = value
        current_entry['line_number'] = row['line_number']

        # Create a new entry whenever we see IR_frameNum (key timestamp indicator)
        if param == 'IR_frameNum':
            structured_data.append(current_entry.copy())

    # Create DataFrame
    structured_df = pd.DataFrame(structured_data)

    # Convert numeric columns
    numeric_columns = ['GPS_tck', 'IR_frameNum', 'IR_ItoTscale', 'IR_TtoImul',
                      'IR_ItoTadd', 'IR_ScaleLow', 'IR_ScaleHigh',
                      'PanTilt_Pan', 'PanTilt_Tilt', 'GPS_Lat', 'GPS_SatNum',
                      'GPS_Fix', 'IR_ZoomPos', 'IR_FocusPos', 'line_number']

    for col in numeric_columns:
        if col in structured_df.columns:
            structured_df[col] = pd.to_numeric(structured_df[col], errors='coerce')

    # Parse GPS_Time if available
    if 'GPS_Time' in structured_df.columns:
        structured_df['GPS_Time_parsed'] = pd.to_datetime(
            structured_df['GPS_Time'],
            format='%y-%m-%d,%H:%M:%S.%f',
            errors='coerce'
        )

    return structured_df

def create_simple_timeline(data_records):
    """
    Create a simple timeline DataFrame where each row is a logged event
    """
    df = pd.DataFrame(data_records)

    # Convert numeric values where possible
    def try_numeric(val):
        try:
            return float(val)
        except:
            return val

    df['numeric_value'] = df['value'].apply(try_numeric)

    return df

def export_to_csv(df, output_path):
    """Export DataFrame to CSV"""
    df.to_csv(output_path, index=False)
    print(f"[OK] CSV exported to: {output_path}")
    return output_path

def create_visualizations(structured_df, timeline_df, output_dir):
    """
    Create comprehensive visualizations of the thermal camera metadata
    """
    # Set style
    sns.set_style("whitegrid")
    plt.rcParams['figure.figsize'] = (15, 10)

    # Create output directory if it doesn't exist
    os.makedirs(output_dir, exist_ok=True)

    # Figure 1: Frame Number vs GPS Tick (KEY for video-metadata linking)
    if 'GPS_tck' in structured_df.columns and 'IR_frameNum' in structured_df.columns:
        plt.figure(figsize=(15, 8))

        plt.subplot(2, 2, 1)
        valid_data = structured_df.dropna(subset=['GPS_tck', 'IR_frameNum'])
        plt.scatter(valid_data['GPS_tck'], valid_data['IR_frameNum'], alpha=0.5, s=10)
        plt.xlabel('GPS Tick')
        plt.ylabel('IR Frame Number')
        plt.title('Frame Number vs GPS Tick\n(Key for Video-Metadata Sync)')
        plt.grid(True, alpha=0.3)

        # Calculate frame rate
        if len(valid_data) > 1:
            gps_diff = valid_data['GPS_tck'].diff()
            frame_diff = valid_data['IR_frameNum'].diff()
            # Filter out large jumps
            valid_rates = frame_diff[gps_diff < 1000] / (gps_diff[gps_diff < 1000] / 1000)  # frames per second
            avg_fps = valid_rates.median()
            plt.text(0.02, 0.98, f'Estimated FPS: {avg_fps:.2f}',
                    transform=plt.gca().transAxes,
                    verticalalignment='top',
                    bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.5))

        # Subplot 2: Frame progression over time
        plt.subplot(2, 2, 2)
        plt.plot(valid_data.index, valid_data['IR_frameNum'], linewidth=1)
        plt.xlabel('Record Index')
        plt.ylabel('IR Frame Number')
        plt.title('Frame Number Progression')
        plt.grid(True, alpha=0.3)

        # Subplot 3: GPS Tick progression
        plt.subplot(2, 2, 3)
        plt.plot(valid_data.index, valid_data['GPS_tck'], linewidth=1, color='green')
        plt.xlabel('Record Index')
        plt.ylabel('GPS Tick')
        plt.title('GPS Tick Progression')
        plt.grid(True, alpha=0.3)

        # Subplot 4: Time between frames
        plt.subplot(2, 2, 4)
        frame_intervals = valid_data['IR_frameNum'].diff()
        gps_intervals = valid_data['GPS_tck'].diff()
        plt.hist(gps_intervals.dropna(), bins=50, alpha=0.7, color='blue', edgecolor='black')
        plt.xlabel('GPS Tick Interval')
        plt.ylabel('Frequency')
        plt.title('Distribution of Time Intervals Between Records')
        plt.grid(True, alpha=0.3)

        plt.tight_layout()
        plt.savefig(os.path.join(output_dir, '1_frame_timing_analysis.png'), dpi=150)
        print(f"[OK] Saved: 1_frame_timing_analysis.png")
        plt.close()

    # Figure 2: Temperature Scale Analysis
    if 'IR_ScaleLow' in structured_df.columns or 'IR_ScaleHigh' in structured_df.columns:
        plt.figure(figsize=(15, 6))

        plt.subplot(1, 2, 1)
        if 'IR_ScaleLow' in structured_df.columns:
            valid_low = structured_df['IR_ScaleLow'].dropna()
            plt.plot(valid_low.index, valid_low.values, label='Scale Low', linewidth=1.5)
        if 'IR_ScaleHigh' in structured_df.columns:
            valid_high = structured_df['IR_ScaleHigh'].dropna()
            plt.plot(valid_high.index, valid_high.values, label='Scale High', linewidth=1.5)
        plt.xlabel('Record Index')
        plt.ylabel('Temperature Scale Value')
        plt.title('Thermal Scale Ranges Over Time')
        plt.legend()
        plt.grid(True, alpha=0.3)

        plt.subplot(1, 2, 2)
        if 'IR_ScaleLow' in structured_df.columns and 'IR_ScaleHigh' in structured_df.columns:
            temp_range = structured_df['IR_ScaleHigh'] - structured_df['IR_ScaleLow']
            valid_range = temp_range.dropna()
            plt.plot(valid_range.index, valid_range.values, color='red', linewidth=1.5)
            plt.xlabel('Record Index')
            plt.ylabel('Temperature Range')
            plt.title('Dynamic Range of Thermal Scale')
            plt.grid(True, alpha=0.3)

        plt.tight_layout()
        plt.savefig(os.path.join(output_dir, '2_temperature_scale_analysis.png'), dpi=150)
        print(f"[OK] Saved: 2_temperature_scale_analysis.png")
        plt.close()

    # Figure 3: Pan-Tilt Position Analysis
    if 'PanTilt_Pan' in structured_df.columns or 'PanTilt_Tilt' in structured_df.columns:
        plt.figure(figsize=(15, 6))

        plt.subplot(1, 2, 1)
        if 'PanTilt_Pan' in structured_df.columns:
            valid_pan = structured_df['PanTilt_Pan'].dropna()
            plt.plot(valid_pan.index, valid_pan.values, label='Pan', linewidth=1.5)
        if 'PanTilt_Tilt' in structured_df.columns:
            valid_tilt = structured_df['PanTilt_Tilt'].dropna()
            plt.plot(valid_tilt.index, valid_tilt.values, label='Tilt', linewidth=1.5)
        plt.xlabel('Record Index')
        plt.ylabel('Position Value')
        plt.title('Pan-Tilt Position Over Time')
        plt.legend()
        plt.grid(True, alpha=0.3)

        plt.subplot(1, 2, 2)
        if 'PanTilt_Pan' in structured_df.columns and 'PanTilt_Tilt' in structured_df.columns:
            valid_pantilt = structured_df.dropna(subset=['PanTilt_Pan', 'PanTilt_Tilt'])
            plt.scatter(valid_pantilt['PanTilt_Pan'], valid_pantilt['PanTilt_Tilt'],
                       alpha=0.5, s=20, c=valid_pantilt.index, cmap='viridis')
            plt.xlabel('Pan Position')
            plt.ylabel('Tilt Position')
            plt.title('Pan-Tilt Position Map (colored by time)')
            plt.colorbar(label='Record Index (Time)')
            plt.grid(True, alpha=0.3)

        plt.tight_layout()
        plt.savefig(os.path.join(output_dir, '3_pantilt_analysis.png'), dpi=150)
        print(f"[OK] Saved: 3_pantilt_analysis.png")
        plt.close()

    # Figure 4: Zoom and Focus Analysis
    if 'IR_ZoomPos' in structured_df.columns or 'IR_FocusPos' in structured_df.columns:
        plt.figure(figsize=(15, 6))

        plt.subplot(1, 2, 1)
        if 'IR_ZoomPos' in structured_df.columns:
            valid_zoom = structured_df['IR_ZoomPos'].dropna()
            plt.plot(valid_zoom.index, valid_zoom.values, linewidth=1.5, color='purple')
            plt.xlabel('Record Index')
            plt.ylabel('Zoom Position')
            plt.title('Zoom Position Over Time')
            plt.grid(True, alpha=0.3)

        plt.subplot(1, 2, 2)
        if 'IR_FocusPos' in structured_df.columns:
            valid_focus = structured_df['IR_FocusPos'].dropna()
            plt.plot(valid_focus.index, valid_focus.values, linewidth=1.5, color='orange')
            plt.xlabel('Record Index')
            plt.ylabel('Focus Position')
            plt.title('Focus Position Over Time')
            plt.grid(True, alpha=0.3)

        plt.tight_layout()
        plt.savefig(os.path.join(output_dir, '4_zoom_focus_analysis.png'), dpi=150)
        print(f"[OK] Saved: 4_zoom_focus_analysis.png")
        plt.close()

    # Figure 5: GPS Information
    plt.figure(figsize=(15, 6))

    plt.subplot(1, 3, 1)
    if 'GPS_Fix' in structured_df.columns:
        valid_fix = structured_df['GPS_Fix'].dropna()
        plt.plot(valid_fix.index, valid_fix.values, linewidth=1.5)
        plt.xlabel('Record Index')
        plt.ylabel('GPS Fix Status')
        plt.title('GPS Fix Status Over Time')
        plt.grid(True, alpha=0.3)

    plt.subplot(1, 3, 2)
    if 'GPS_SatNum' in structured_df.columns:
        valid_sat = structured_df['GPS_SatNum'].dropna()
        plt.plot(valid_sat.index, valid_sat.values, linewidth=1.5, color='green')
        plt.xlabel('Record Index')
        plt.ylabel('Number of Satellites')
        plt.title('GPS Satellite Count')
        plt.grid(True, alpha=0.3)

    plt.subplot(1, 3, 3)
    if 'GPS_Lat' in structured_df.columns:
        valid_lat = structured_df['GPS_Lat'].dropna()
        plt.plot(valid_lat.index, valid_lat.values, linewidth=1.5, color='red')
        plt.xlabel('Record Index')
        plt.ylabel('Latitude')
        plt.title('GPS Latitude')
        plt.grid(True, alpha=0.3)

    plt.tight_layout()
    plt.savefig(os.path.join(output_dir, '5_gps_analysis.png'), dpi=150)
    print(f"[OK] Saved: 5_gps_analysis.png")
    plt.close()

def create_frame_mapping_report(structured_df, output_dir):
    """
    Create a detailed report for video frame to metadata mapping
    """
    report_path = os.path.join(output_dir, 'frame_mapping_report.txt')

    with open(report_path, 'w') as f:
        f.write("=" * 80 + "\n")
        f.write("THERMAL CAMERA METADATA - FRAME MAPPING REPORT\n")
        f.write("=" * 80 + "\n\n")

        # Basic statistics
        if 'IR_frameNum' in structured_df.columns:
            frame_nums = structured_df['IR_frameNum'].dropna()
            f.write(f"Total metadata records: {len(structured_df)}\n")
            f.write(f"Total unique frames: {frame_nums.nunique()}\n")
            f.write(f"Frame range: {frame_nums.min():.0f} to {frame_nums.max():.0f}\n")
            f.write(f"Total frames covered: {frame_nums.max() - frame_nums.min():.0f}\n\n")

        # GPS Tick information
        if 'GPS_tck' in structured_df.columns:
            gps_ticks = structured_df['GPS_tck'].dropna()
            f.write(f"GPS tick range: {gps_ticks.min():.0f} to {gps_ticks.max():.0f}\n")
            f.write(f"Total GPS duration: {(gps_ticks.max() - gps_ticks.min()) / 1000:.2f} seconds\n\n")

        # Frame rate estimation
        if 'GPS_tck' in structured_df.columns and 'IR_frameNum' in structured_df.columns:
            valid_data = structured_df.dropna(subset=['GPS_tck', 'IR_frameNum']).copy()
            if len(valid_data) > 1:
                valid_data = valid_data.sort_values('GPS_tck')
                gps_diff = valid_data['GPS_tck'].diff()
                frame_diff = valid_data['IR_frameNum'].diff()

                # Calculate frame rate (frames per second)
                valid_rates = frame_diff[gps_diff < 1000] / (gps_diff[gps_diff < 1000] / 1000)

                f.write("FRAME RATE STATISTICS:\n")
                f.write(f"  Mean FPS: {valid_rates.mean():.2f}\n")
                f.write(f"  Median FPS: {valid_rates.median():.2f}\n")
                f.write(f"  Std Dev: {valid_rates.std():.2f}\n\n")

        # GPS Time information
        if 'GPS_Time' in structured_df.columns:
            gps_times = structured_df['GPS_Time'].dropna()
            f.write(f"GPS time entries: {len(gps_times)}\n")
            if len(gps_times) > 0:
                f.write(f"First GPS time: {gps_times.iloc[0]}\n")
                f.write(f"Last GPS time: {gps_times.iloc[-1]}\n\n")

        # Camera settings summary
        f.write("CAMERA SETTINGS RANGES:\n")
        for col in ['IR_ZoomPos', 'IR_FocusPos', 'IR_ScaleLow', 'IR_ScaleHigh',
                   'PanTilt_Pan', 'PanTilt_Tilt']:
            if col in structured_df.columns:
                values = structured_df[col].dropna()
                if len(values) > 0:
                    f.write(f"  {col}: {values.min():.2f} to {values.max():.2f}\n")

        f.write("\n" + "=" * 80 + "\n")
        f.write("HOW TO LINK VIDEO FRAMES TO METADATA:\n")
        f.write("=" * 80 + "\n")
        f.write("1. Use 'IR_frameNum' as the primary key to link metadata to video frames\n")
        f.write("2. GPS_tck provides timing information (in milliseconds)\n")
        f.write("3. Each row in the CSV corresponds to a logged event\n")
        f.write("4. To get metadata for a specific video frame N:\n")
        f.write("   - Filter the CSV where IR_frameNum == N or is closest to N\n")
        f.write("   - You can interpolate metadata between recorded frames if needed\n\n")

    print(f"[OK] Saved: frame_mapping_report.txt")
    return report_path

def main():
    """Main execution function"""
    parser = argparse.ArgumentParser(
        description='Analyze thermal camera ASC metadata file and generate visualizations',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Example usage:
  %(prog)s input.asc
  %(prog)s input.asc -o ./output
  %(prog)s input.asc --output-dir ./my_results
        """
    )

    parser.add_argument(
        'input_file',
        help='Path to the ASC metadata file (e.g., video.mp4.asc)'
    )

    parser.add_argument(
        '-o', '--output-dir',
        default='analysis_output',
        help='Output directory for analysis results (default: analysis_output)'
    )

    args = parser.parse_args()

    input_file = args.input_file
    output_dir = args.output_dir

    print("=" * 80)
    print("THERMAL CAMERA METADATA ANALYZER")
    print("=" * 80)
    print()

    # Check if input file exists
    if not os.path.exists(input_file):
        print(f"[ERROR] Input file not found: {input_file}")
        print("Please provide a valid ASC metadata file path.")
        return 1

    print(f"Input file: {input_file}")
    print(f"Output directory: {output_dir}\n")

    # Create output directory
    os.makedirs(output_dir, exist_ok=True)

    # Step 1: Parse the file
    print("Step 1: Parsing ASC file...")
    try:
        data_records = parse_asc_file(input_file)
        print(f"[OK] Parsed {len(data_records)} data records\n")
    except Exception as e:
        print(f"[ERROR] Failed to parse ASC file: {e}")
        return 1

    # Step 2: Create DataFrames
    print("Step 2: Creating structured DataFrames...")
    timeline_df = create_simple_timeline(data_records)
    structured_df = create_structured_dataframe(data_records)
    print(f"[OK] Created timeline with {len(timeline_df)} entries")
    print(f"[OK] Created structured data with {len(structured_df)} records\n")

    # Display column information
    print("Available parameters:")
    for col in structured_df.columns:
        non_null = structured_df[col].notna().sum()
        print(f"  - {col}: {non_null} values")
    print()

    # Step 3: Export to CSV
    print("Step 3: Exporting to CSV...")
    csv_path_timeline = export_to_csv(timeline_df,
                                      os.path.join(output_dir, 'metadata_timeline.csv'))
    csv_path_structured = export_to_csv(structured_df,
                                        os.path.join(output_dir, 'metadata_structured.csv'))
    print()

    # Step 4: Create visualizations
    print("Step 4: Creating visualizations...")
    create_visualizations(structured_df, timeline_df, output_dir)
    print()

    # Step 5: Create frame mapping report
    print("Step 5: Creating frame mapping report...")
    create_frame_mapping_report(structured_df, output_dir)
    print()

    print("=" * 80)
    print("ANALYSIS COMPLETE!")
    print("=" * 80)
    print(f"\nAll outputs saved to: {output_dir}")
    print("\nGenerated files:")
    print("  - metadata_timeline.csv (raw timeline of all events)")
    print("  - metadata_structured.csv (structured data by frame)")
    print("  - frame_mapping_report.txt (detailed analysis report)")
    print("  - 1_frame_timing_analysis.png")
    print("  - 2_temperature_scale_analysis.png")
    print("  - 3_pantilt_analysis.png")
    print("  - 4_zoom_focus_analysis.png")
    print("  - 5_gps_analysis.png")

    return 0

if __name__ == "__main__":
    exit(main())

# GPS Fields - Missing Longitude

## Issue

The code currently only processes `GPS_Lat` (latitude) but not `GPS_Lon` or `GPS_Long` (longitude).

**Expected:** GPS coordinates come in latitude/longitude pairs
**Current:** Only latitude is processed

## Why?

There are two possible reasons:

### 1. Thermal Camera ASC Format Limitation
The thermal camera's ASC metadata file format may only log latitude and not longitude. This would be unusual but possible if:
- The camera firmware has a bug/limitation
- The GPS module only logs partial data
- The ASC format specification doesn't include longitude

### 2. GPS Had No Fix (Test Data Issue)
In your test recording:
- `GPS_Fix = 0` (no GPS fix)
- `GPS_Lat = 0` (no valid latitude)
- `GPS_SatNum = 0` (no satellites)

When GPS has no fix, coordinates aren't valid anyway. The test may have been:
- Recorded indoors (no satellite visibility)
- Recorded before GPS acquired signal
- Recorded with GPS disabled

## How to Check

### Option 1: Inspect the ASC File
Look at your actual ASC file to see what GPS fields exist:

```bash
grep -i "gps" your_video.mp4.asc | head -20
```

Look for fields like:
- `GPS_Lon=` or `GPS_Long=` (longitude)
- `GPS_Lat=` (latitude - we know this exists)
- `GPS_Alt=` (altitude)
- `GPS_Speed=` (speed)
- `GPS_Track=` (heading/track)

### Option 2: Check Camera Documentation
Consult the thermal camera's documentation to see what GPS fields are logged in the ASC format.

## If GPS_Lon Exists in ASC File

If you find that longitude IS logged in the ASC file, we need to add it to the code:

### 1. Update analyze_thermal_metadata.py

**Add GPS_Lon to numeric columns:**
```python
numeric_columns = ['GPS_tck', 'IR_frameNum', 'IR_ItoTscale', 'IR_TtoImul',
                  'IR_ItoTadd', 'IR_ScaleLow', 'IR_ScaleHigh',
                  'PanTilt_Pan', 'PanTilt_Tilt', 'GPS_Lat', 'GPS_Lon', 'GPS_SatNum',
                  'GPS_Fix', 'IR_ZoomPos', 'IR_FocusPos', 'line_number']
```

**Add GPS longitude plot:**
```python
plt.subplot(1, 4, 4)
if 'GPS_Lon' in structured_df.columns:
    valid_lon = structured_df['GPS_Lon'].dropna()
    plt.plot(valid_lon.index, valid_lon.values, linewidth=1.5, color='blue')
    plt.xlabel('Record Index')
    plt.ylabel('Longitude')
    plt.title('GPS Longitude')
    plt.grid(True, alpha=0.3)
```

### 2. Update create_frame_timeline.py

**Add GPS_Lon to metadata fields:**
```python
metadata_fields = [
    'IR_ScaleLow', 'IR_ScaleHigh',
    'IR_ZoomPos', 'IR_FocusPos',
    'PanTilt_Pan', 'PanTilt_Tilt',
    'GPS_Lat', 'GPS_Lon', 'GPS_SatNum', 'GPS_Fix',  # Added GPS_Lon
    'IR_ItoTscale', 'IR_TtoImul', 'IR_ItoTadd'
]
```

### 3. Update Documentation

**README.md - add GPS_Lon:**
```markdown
### GPS Information
- **GPS_Lat**: GPS Latitude (0 = no fix)
- **GPS_Lon**: GPS Longitude (0 = no fix)
- **GPS_SatNum**: Number of GPS satellites
- **GPS_Fix**: GPS fix status (0 = no fix, 1 = 2D fix, 2 = 3D fix)
```

## Other Potential GPS Fields

If the ASC file includes other GPS data, consider adding:

- **GPS_Alt** / **GPS_Altitude**: Altitude (meters above sea level)
- **GPS_Speed**: Ground speed (km/h or m/s)
- **GPS_Track** / **GPS_Heading**: Direction of travel (degrees)
- **GPS_HDOP**: Horizontal dilution of precision (accuracy indicator)
- **GPS_VDOP**: Vertical dilution of precision

## Current GPS Fields in Code

| Field | Type | Description | Used For |
|-------|------|-------------|----------|
| **GPS_tck** | Numeric | GPS tick counter (milliseconds) | Time interpolation |
| **GPS_Time** | String | Human-readable timestamp | Reference anchor |
| **GPS_Lat** | Numeric | Latitude (degrees) | Position tracking |
| **GPS_SatNum** | Numeric | Number of satellites | GPS quality indicator |
| **GPS_Fix** | Numeric | Fix status (0/1/2) | GPS validity indicator |

**Missing:** GPS_Lon (longitude) - would complete the coordinate pair

## Recommendation

1. **Check your ASC file** for GPS_Lon or GPS_Long fields
2. **If found**, add it to the code using the updates above
3. **If not found**, this is a limitation of the thermal camera's logging format
4. **For outdoor recordings** with GPS fix, longitude should be present (if the camera logs it)

## Test Recording Note

Your test recording had no GPS fix (indoors), so even if GPS_Lon exists in the ASC format, it would be 0 or NULL in this specific file. Try with an outdoor recording to see if longitude appears when GPS has a valid fix.

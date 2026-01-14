#!/bin/bash
echo "Testing IR (Thermal) Video Processing"
echo ""
python process_ir_video.py testdata/test_ir_2.mp4.asc testdata/test_ir_2.mp4
echo ""
echo "Done! Check testdata/test_ir_2_output/"

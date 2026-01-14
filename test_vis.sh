#!/bin/bash
echo "Testing VIS (Visual) Video Processing"
echo ""
python process_vis_video.py testdata/test_vis_2.mp4.asc testdata/test_vis_2.mp4
echo ""
echo "Done! Check testdata/test_vis_2_output/"

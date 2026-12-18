# Tianji Marvin CCS 696

## Head camera mount and ZED 2i

`marvin_ccs_696_head_mount` is a black PLA torso clamp with a cradle that
points the camera 40° downward. The `zed_2i` package models the Stereolabs
ZED 2i stereo camera with wide-angle 2.1 mm lenses. Use the matching pair
of frames for your mounting datum:

| Mount frame | ZED 2i frame | Datum |
| --- | --- | --- |
| `seat` | `rear_mount` | Centre of the rear 153.4 × 14 mm M3 pattern |
| `camera_mount` | `camera_center` | Above the bottom thread, **not** midway between the lenses |

## Pedestal

`marvin_ccs_696_pedestal` is a fixed cylindrical pedestal. Its narrow
column supports the metal base mount without a cart deck or apron.

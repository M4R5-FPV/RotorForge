"""Public Whoop canopy API."""
from . import parameters as m, canopy_teardrop as teardrop
from .canopy_structure import (seat, spacer_base, point, camera_outline,
                               _axis_cyl, _local_box, camera_parts, camera_envelope)

mount_points=m.canopy_mount_posts
insertion_clearance=teardrop.insertion_clearance
layout=teardrop.layout

def build(p):
    if p.canopy_style=='None':return None
    if p.canopy_style!=m.SPLIT_CANOPY:raise ValueError('Unsupported canopy style.')
    return teardrop.build(p)

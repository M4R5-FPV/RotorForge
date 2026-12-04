"""Native whoop canopy style dispatcher; common camera coordinate system."""
from . import parameters as m
from . import canopy_sculpted as sculpted
from . import canopy_open as opened

spacer_base = sculpted.spacer_base
seat = sculpted.seat
spacer_radius = sculpted.spacer_radius
mounting_spacer = sculpted.mounting_spacer
point = sculpted.point
_local_box = sculpted._local_box
_axis_cyl = sculpted._axis_cyl
shell_sections = sculpted.shell_sections
camera_outline = sculpted.camera_outline
camera_parts = sculpted.camera_parts
camera_envelope = sculpted.camera_envelope
mount_points = sculpted.mount_points

def _style(p):
    return opened if p.canopy_style == m.OPEN_CANOPY else sculpted

def insertion_clearance(p):
    return _style(p).insertion_clearance(p)

def build(p):
    if p.canopy_style == 'None':return None
    base=_style(p).build(p)
    if not p.canopy_antenna:return base
    from . import canopy_antenna
    return canopy_antenna.attach(p,base)

def layout(p):
    radius,y,paths=_style(p).layout(p)
    if p.canopy_style != 'None' and p.canopy_antenna:
        from . import canopy_antenna
        paths=paths+canopy_antenna.outline(p)
    return radius,y,paths

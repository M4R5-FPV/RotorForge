"""Native whoop canopy style dispatcher; common camera coordinate system."""
from . import parameters as m
from . import canopy_sculpted as sculpted
from . import canopy_open as opened
from . import canopy_arch as truss
from . import canopy_tripod as tripod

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
def mount_points(p):return m.canopy_mount_posts(p)

def _style(p):
    return {m.OPEN_CANOPY: opened, m.TRUSS_CANOPY: truss, m.TRIPOD_CANOPY: tripod}.get(p.canopy_style, sculpted)

def insertion_clearance(p):
    return _style(p).insertion_clearance(p)

def build(p):
    if p.canopy_style == 'None':return None
    base=_style(p).build(p)
    if m.antenna_enabled(p):
        from . import canopy_antenna
        base=canopy_antenna.attach(p,base)
    if p.canopy_style==m.ARCH_CANOPY:
        base=truss.press_fit(p,base)
    elif m.lens_retention(p) and p.canopy_style!=m.TRIPOD_CANOPY:
        from . import canopy_lens
        base=canopy_lens.press_fit(p,base)
    return base

def layout(p):
    radius,y,paths=_style(p).layout(p)
    if m.lens_retention(p) and p.canopy_style not in (m.ARCH_CANOPY,m.TRIPOD_CANOPY):
        from . import canopy_lens
        paths=paths+canopy_lens.outline(p)
    if m.antenna_enabled(p):
        from . import canopy_antenna
        paths=paths+canopy_antenna.outline(p)
    return radius,y,paths

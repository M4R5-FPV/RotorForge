"""Volume-weighted printed-part mass and centroid (FreeCAD solids only)."""
import math
from typing import NamedTuple, Optional


class PrintedMass(NamedTuple):
    frame_g: float
    accessories_g: float
    total_g: float
    centre_mm: Optional[tuple]


def printed_mass_properties(body, holders, density):
    """Use each solid's centroid, never the outer compound's CenterOfMass.

    All printed parts currently share one density. Separate accessories are
    counted once; integrated accessories already belong to the body. The
    input shapes are the validated, assembled geometry, not export transforms
    or reference models.
    """
    def contributions(shape):
        out=[]
        for solid in shape.Solids:
            volume=solid.Volume
            if volume>0:out.append((volume,solid.CenterOfMass))
        return out

    frame = contributions(body)
    accessories = [item for shape in holders.values() for item in contributions(shape)]
    items = frame + accessories
    frame_volume = math.fsum(v for v, _ in frame)
    accessory_volume = math.fsum(v for v, _ in accessories)
    total_volume = math.fsum((frame_volume, accessory_volume))
    centre = (tuple(math.fsum(v * getattr(c, axis) for v, c in items) / total_volume
                    for axis in ('x', 'y', 'z')) if total_volume > 0 else None)
    factor = density / 1000  # mm³ × g/cm³ → g
    return PrintedMass(frame_volume * factor, accessory_volume * factor,
                       total_volume * factor, centre)


class PrintedGeometry(NamedTuple):
    frame_mm3: float
    canopy_mm3: float
    holder_mm3: float
    centre_mm: Optional[tuple]

    def masses(self,density):
        factor=density/1000
        return tuple(v*factor for v in self[:3])


def printed_geometry(body,holders):
    """One traversal of validated solids; cache unscaled volume and CG."""
    totals=[0.,0.,0.];weighted=[0.,0.,0.]
    for index,shape in [(0,body)]+[(1 if k in ('WhoopCanopy','WhoopCradle') else 2,s) for k,s in holders.items()]:
        for solid in shape.Solids:
            v=solid.Volume
            if v<=0:continue
            totals[index]+=v
            c=solid.CenterOfMass
            for i,axis in enumerate(('x','y','z')):weighted[i]+=v*getattr(c,axis)
    total=math.fsum(totals)
    return PrintedGeometry(*totals,tuple(w/total for w in weighted) if total>0 else None)


class EquippedMass(NamedTuple):
    frame_g: Optional[float]
    canopy_g: Optional[float]
    holder_g: Optional[float]
    printed_g: Optional[float]
    equipment_g: float
    dry_g: Optional[float]
    battery_g: float
    auw_g: Optional[float]
    equipment: tuple


def printed_component_masses(p, body, holders=None):
    """The three printed weights, reusable while the validated CAD is unchanged."""
    def mass(shape):
        volumes=(s.Volume for s in shape.Solids)
        return math.fsum(v for v in volumes if v>0)*p.density/1000
    holders=holders or {}
    return (mass(body),
            math.fsum(mass(s) for k,s in holders.items() if k in ('WhoopCanopy','WhoopCradle')),
            math.fsum(mass(s) for k,s in holders.items() if k not in ('WhoopCanopy','WhoopCradle')))


def equipped_mass_properties(p, body=None, holders=None, *, printed_masses=None):
    """Equipment estimates and exact printed volumes; None means not calculated.

    Weight is independent of reference visibility/detail. Battery mass is independent
    of the optional printed holder; zero means no battery. The AIO includes its
    integrated electronics, so only a separate VTX should be entered separately.
    """
    from . import parameters as model
    n=len(model.motors(p));camera=p.canopy_style!='None'
    top=model.top_fastening(p)
    entries=(('Motors',n,p.mass_motor),('Propellers',n,p.mass_prop),
             ('AIO',1,p.mass_aio),('Camera',int(camera),p.mass_camera),
             ('Separate VTX',1,p.mass_vtx),
             ('Motor screws',sum(len(model.holes(p,key)) for key in model.motors(p)),p.mass_motor_screw),
             ('AIO fastener sets',0 if top else len(model.aio_posts(p)),p.mass_aio_fastener),
             ('Canopy / holder-only fasteners',0 if top else len(model.shared_fastener_posts(p))-len(model.aio_posts(p)),p.mass_canopy_fastener),
             ('Top AIO screw and grommet',len(model.aio_posts(p)) if top else 0,p.mass_top_aio),
             ('Top canopy-only screw',len(model.top_fastener_posts(p))-len(model.aio_posts(p)) if top else 0,p.mass_top_canopy),
             ('Separate holder screws',len(model.battery_mounts(p)) if model.separate_holder_screws(p) else 0,p.mass_holder_screw),
             ('Camera screws',2*len(model.camera_hole_offsets(p))*int(model.camera_side_fastening(p)),p.mass_camera_screw),
             ('Other / wiring',1,p.mass_other))
    equipment=math.fsum(count*mass for _,count,mass in entries)
    if body is None and printed_masses is None:
        return EquippedMass(None,None,None,None,equipment,None,p.mass_battery,None,entries)
    frame,canopy,holder=printed_component_masses(p,body,holders) if printed_masses is None else printed_masses
    printed=math.fsum((frame,canopy,holder));dry=math.fsum((printed,equipment))
    return EquippedMass(frame,canopy,holder,printed,equipment,dry,p.mass_battery,dry+p.mass_battery,entries)

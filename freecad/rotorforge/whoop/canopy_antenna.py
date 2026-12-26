"""Inclined centreline bore through the vented shell's rear panel."""
import math
from . import geometry as g


def exit_point(d):
    z=d.floor+d.p.canopy_antenna_height
    rows=list(d.rows())
    r=d.p.canopy_antenna_bore/2
    if z-r<d.top+.8 or z+r>rows[-1][0][2]-d.wall-.8:
        raise ValueError('Move the VTX hole away from the crown or mounting flange.')
    for lower,upper in zip(rows,rows[1:]):
        _,a,z0=lower[4]
        _,b,z1=upper[4]
        if z0<=z<=z1:
            return d.x,a+(b-a)*(z-z0)/(z1-z0),z
    raise ValueError('Rear antenna hole is outside the shell.')


def direction(p):
    a=math.radians(p.canopy_antenna_angle)
    return (0,-math.cos(a),math.sin(a))


def bore(d):
    V,P=g._api()
    axis=V(*direction(d.p))
    depth=2.5*d.wall+d.p.canopy_antenna_bore/2+1
    return P.makeCylinder(d.p.canopy_antenna_bore/2,depth+6,V(*exit_point(d))-axis*depth,axis)


def outline(d):
    x,y,z=exit_point(d)
    r=d.p.canopy_antenna_bore/2
    _,negcos,sin=direction(d.p)
    rows=list(d.rows())
    path=[]
    for i in range(41):
        a=math.tau*i/40
        for lo,hi in zip(rows,rows[1:]):
            _,y0,z0=lo[4]
            _,y1,z1=hi[4]
            slope=(y1-y0)/(z1-z0)
            # Intersect the bore generator with this facet of the rear wall.
            dz=(r*math.sin(a)-sin*(y0-y+slope*(z-z0)))/(-negcos+sin*slope)
            if z0<=z+dz<=z1:
                path.append((x+r*math.cos(a),y0+slope*(z+dz-z0),z+dz))
                break
    return path

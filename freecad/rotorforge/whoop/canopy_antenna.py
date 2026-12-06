"""Rear antenna interfaces: through-hole in shell, direct sleeve on truss."""
import math
from . import geometry as g, parameters as m
from . import canopy_open as opened, canopy_sculpted as sculpted, canopy_arch as truss
from .canopy_structure import mount_points, seat, camera_envelope, aio_access


def sleeve(p):
    return p.canopy_style in (m.OPEN_CANOPY,m.TRUSS_CANOPY)


def span(p):
    return p.canopy_antenna_length if sleeve(p) else 6.0


def rear_bridge(p):
    """New antenna crossmember on the existing rear roof slope.

    Return the surface centre, uphill tangent, inward depth and half-width.
    The crossmember spans the two panels and follows their slope; its width
    is increased only as necessary to retain material behind the cable bore.
    """
    if p.canopy_style == m.TRUSS_CANOPY:
        x,y,z=truss.rear_anchor(p); w=max(p.canopy_wall,p.canopy_strip_h)
        r=p.canopy_antenna_bore/2+p.canopy_antenna_wall
        return (x,y,z),(1.,0.),max(w,.85),max(r+.35,p.canopy_rail*.62)
    outer,*_=opened._outline(p);q0,q1=outer[7],outer[6]
    dy,dz=q1[0]-q0[0],q1[1]-q0[1];length=math.hypot(dy,dz)
    uy,uz=dy/length,dz/length
    a,b,w,t=opened.dims(p)
    web=max(1.7,w*1.9,p.canopy_rail*.62)+(1-p.canopy_vent_scale)*w*.75
    r=p.canopy_antenna_bore/2+p.canopy_antenna_wall
    # The tube inclines approximately along the roof normal. Leave a
    # continuous rear ligament even at the maximum permitted tilt.
    angle=math.radians(p.canopy_antenna_angle)
    projection=max(.65,uy*math.cos(angle)+uz*math.sin(angle))
    half=max(web*.8,r/projection+.25)
    # Prefer the rear-slope location from the existing design. Move uphill
    # only as much as needed for a vertical screwdriver path to each AIO
    # fastener. Include the sleeve and tie shoulders in the projected envelope.
    x=p.aio_x+p.camera_x;depth=web*.75
    sn,cs=math.sin(angle),math.cos(angle)
    driver=p.post_hole*.86+.12 if m.top_fastening(p) else p.canopy_tab_d/2+.1
    def clear_rectangle(x0,x1,y0,y1):
        for sx,sy in mount_points(p).values():
            dx=max(x0-sx,0.,sx-x1);dy=max(y0-sy,0.,sy-y1)
            if math.hypot(dx,dy)<driver+.08:return False
        return True
    def candidate(f):
        h=min(half,length*(1-f)*.94)
        y=q0[0]+f*dy;z=q0[1]+f*dz
        return (x,y,z),(uy,uz),depth,h
    def clear(item):
        (_,y,z),_,_,h=item
        width=a+t*.65
        if not clear_rectangle(x-width,x+width,y-h*uy+.03*uz,y+h*uy+depth*uz):return False
        # Cylinder is trimmed at the underside of the crossbar. Bound its
        # projected footprint including the oblique lower end.
        proj=uy*cs+uz*sn
        normal_rad=abs(uy*sn-uz*cs)*r
        low=max(-(r*sn/cs+3.),(-depth*.8-(.15*uz-.20*uy)-normal_rad)/proj)
        if not clear_rectangle(x-r,x+r,y-.15-span(p)*sn-r*cs,y-.15-low*sn+r*cs):return False
        if p.canopy_antenna_zip_tie:
            lo,hi,b=_groove(p);rr=r+p.canopy_antenna_zip_depth
            for u,v in ((lo-b,lo),(hi,hi+b)):
                if not clear_rectangle(x-rr,x+rr,y-.15-v*sn-rr*cs,y-.15-u*sn+rr*cs):return False
        return True
    for i in range(37):
        item=candidate(.58+i*.01)
        if clear(item):return item
    # Keep previews usable for impossible combinations. The final solid
    # check below remains authoritative and rejects genuine obstruction.
    return candidate(.94)


def _bridge_points(p):
    (x,y,z),(uy,uz),depth,half=rear_bridge(p)
    # Offset a little inside the roof to avoid protruding above the cage.
    a,b,w,t=opened.dims(p)
    width=truss.rear_half_width(p) if p.canopy_style==m.ARCH_CANOPY else a+t*.65
    return [(x+sx*width,y+u*uy+h*uz,z+u*uz-h*uy)
            for sx in (-1,1) for u,h in ((-half,.03),(half,.03),(half,depth),(-half,depth))]


def _bridge_solid(p):
    V,P=g._api();pts=[V(*q) for q in _bridge_points(p)];width=pts[4].x-pts[0].x
    return P.Face(P.makePolygon(pts[:4]+[pts[0]])).extrude(V(width,0,0))


def placement(p):
    a=math.radians(p.canopy_antenna_angle);d=(0.,-math.sin(a),math.cos(a))
    rad=p.canopy_antenna_bore/2
    if sleeve(p):
        anchor,_,_,_=rear_bridge(p)
        x,y,z=anchor
        bottom=(x,y-.15,z-.20)
        L=span(p);mid=tuple(u+v*L/2 for u,v in zip(bottom,d))
        return anchor,mid,d,rad+p.canopy_antenna_wall
    # Position is expressed as a percentage of the rear shell height.
    # Interpolate the rear meridian for position. The closed antenna
    # leans rearward from vertical by the selected camera tilt.
    rows=sculpted.shell_sections(p)
    z=rows[0][0]+(rows[-1][0]-rows[0][0])*p.canopy_antenna_position/100.
    rear=[(h,profile[24][1]) for h,profile in rows]
    def slope(i):
        a,b=rear[max(0,i-1)],rear[min(len(rear)-1,i+1)]
        return (b[1]-a[1])/(b[0]-a[0])
    for i,((z0,y0),(z1,y1)) in enumerate(zip(rear,rear[1:])):
        if z<=z1 or i==len(rear)-2:
            h=z1-z0;f=max(0.,min(1.,(z-z0)/h));f2=f*f;f3=f2*f
            s0,s1=slope(i),slope(i+1)
            y=(2*f3-3*f2+1)*y0+(f3-2*f2+f)*h*s0+(-2*f3+3*f2)*y1+(f3-f2)*h*s1
            break
    a=math.radians(p.camera_tilt);d=(0.,-math.sin(a),math.cos(a))
    anchor=(rows[-1][1][24][0],y,z)
    return anchor,anchor,d,rad


def _axis_angle(d):
    return math.degrees(math.atan2(-d[1],d[2]))


def _groove(p):
    # Two raised retaining shoulders form a recessed tie track without
    # reducing the nominal sleeve wall thickness.
    L=span(p);w=p.canopy_antenna_zip_width
    return L-.5-w, L-.5, .5


def outline(p):
    if not m.antenna_enabled(p):return []
    anchor,mid,d,r=placement(p);a=math.radians(_axis_angle(d));L=span(p)
    def ring(h,rad):
        return [(mid[0]+rad*math.cos(i*math.tau/32),mid[1]+h*d[1]+rad*math.sin(i*math.tau/32)*math.cos(a),mid[2]+h*d[2]+rad*math.sin(i*math.tau/32)*math.sin(a)) for i in range(33)]
    if not sleeve(p):return [ring(0,r)]
    rings=[ring(-L/2,r),ring(L/2,r)]
    pts=_bridge_points(p)
    paths=rings+[[rings[0][i],rings[1][i]] for i in (0,8,16,24)]
    paths+= [pts[:4]+[pts[0]],pts[4:]+[pts[4]]]+[[pts[i],pts[i+4]] for i in range(4)]
    if p.canopy_antenna_zip_tie:
        lo,hi,b=_groove(p)
        paths.extend(ring(h-L/2,r+p.canopy_antenna_zip_depth) for h in (lo-b,lo,hi,hi+b))
    return paths


def _axial_bounds(shape,center,angle):
    """Measure a solid along the antenna axis, without altering the input."""
    V,_=g._api();local=shape.copy()
    local.rotate(center,V(1,0,0),-angle)
    # The ordinary OCC bounding box can include spline control points well
    # outside the trimmed face. Use the tighter geometry-only box when the
    # native FreeCAD API provides it, not a display tessellation.
    optimal=getattr(local,'optimalBoundingBox',None)
    box=optimal(False,False) if callable(optimal) else local.BoundBox
    return box.ZMin-center.z,box.ZMax-center.z


def _local_interval(intervals,lower,upper):
    """Select only the first wall entered from the outside of the shell."""
    if not intervals:raise ValueError('Rear antenna axis misses the shell.')
    ordered=sorted(intervals,key=lambda t:t[1],reverse=True)
    lo,hi=ordered[0]
    margin=.12
    if lo<=lower+margin or hi>=upper-margin:
        raise ValueError('Rear antenna passage does not cross the shell completely. Adjust angle or diameter.')
    if len(ordered)>1:
        next_hi=ordered[1][1]
        if next_hi>=lo-.04:
            raise ValueError('Rear antenna bore intersects adjacent shell material. Adjust angle or diameter.')
        margin=min(margin,(lo-next_hi)*.45)
    return lo-margin,hi+.12


def _search_bounds(box,center,d):
    """Conservative axial extent of the entire canopy, plus working margin."""
    low=high=0.
    for k,c,v in zip('XYZ',center,d):
        a=(getattr(box,k+'Min')-c)*v
        b=(getattr(box,k+'Max')-c)*v
        low+=min(a,b);high+=max(a,b)
    return low-1.,high+1.


def _closed_bore(p,base):
    """Remove only the first connected wall material within the bore.

    Search the complete solid, so neither end can clip a shell intersection.
    Select the outermost component of the intersection, not every piece of
    shell in the cylinder. Cutting that exact component also works when the
    axial projections of two disjoint walls overlap at an oblique angle.
    """
    V,P=g._api();_,mid,d,rad=placement(p);center=V(*mid);axis=V(*d)
    low,high=_search_bounds(base.BoundBox,mid,d)
    search=P.makeCylinder(rad,high-low,center+axis*low,axis)
    material=base.common(search)
    pieces=[s for s in material.Solids if s.Volume>1e-7]
    if not pieces:raise ValueError('Rear antenna axis misses the shell.')
    ordered=sorted(((_axial_bounds(s,center,_axis_angle(d)),s) for s in pieces),
                   key=lambda item:item[0][1],reverse=True)
    (lo,hi),wall=ordered[0]
    # Use a conventional cylindrical cutter where there is a clear axial gap.
    # Otherwise subtract the selected intersection itself. This preserves the
    # second wall without depending on an arbitrary axial separation margin.
    margin=.12
    if len(ordered)>1:
        margin=min(margin,(lo-max(interval[1] for interval,_ in ordered[1:]))*.45)
    if margin>0.015:
        bore=P.makeCylinder(rad,hi-lo+margin+.12,center+axis*(lo-margin),axis)
        # Protect against non-tight native kernel bounding boxes and ensure
        # that the proposed cutter removes only the selected wall component.
        if abs(g._clash(base,bore)-wall.Volume)<=max(1e-6,wall.Volume*1e-7):
            return bore
    return wall


def closed_reference_start(p,canopy_shape,nominal_start):
    """Stop the reference jacket at the first interior obstruction, if any.

    Offsets are measured from the passage centre, not the sleeve bottom.
    The visible external whip and its angle are unchanged.
    """
    V,P=g._api();_,mid,d,_=placement(p);center=V(*mid);axis=V(*d)
    radius=p.canopy_antenna_bore*.45
    # Only the internal tail is allowed to be shortened. Do not mask an
    # obstructed exterior passage by moving the entire reference outward.
    probe=P.makeCylinder(radius,-nominal_start,center+axis*nominal_start,axis)
    hits=canopy_shape.common(probe)
    ends=[_axial_bounds(s,center,_axis_angle(d))[1] for s in hits.Solids if s.Volume>1e-7]
    return min(-.01,max(nominal_start,max(ends)+.05)) if ends else nominal_start


def cutters(p,base=None):
    """Local through-bore and optional forward-facing snap-in slot."""
    V,P=g._api();_,mid,d,r=placement(p);L=span(p);rad=p.canopy_antenna_bore/2
    v=V(*d);c=V(*mid);bottom=c-v*(L/2)
    if not sleeve(p):
        if base is None:raise ValueError("Closed canopy bore requires the actual shell.")
        bore=_closed_bore(p,base)
        return bore,bore,None
    full=P.makeCylinder(rad,L+7,bottom-v*5,v)
    probe=full
    slot=None
    if p.canopy_antenna_side_entry:
        # Forward radial opening runs the whole length, including both
        # retaining shoulders. Narrower than the bore for a flexible clip.
        n=V(0,d[2],-d[1]);half=rad*p.canopy_antenna_slot
        reach=r+(p.canopy_antenna_zip_depth if p.canopy_antenna_zip_tie else 0)+2
        start=bottom-v*(r*abs(d[1])/d[2]+2.0)
        pts=[start+n*y+V(x,0,0) for x,y in ((-half,0),(-half,reach),(half,reach),(half,0))]
        slot=P.Face(P.makePolygon(pts+[pts[0]])).extrude(v*(L+r*abs(d[1])/d[2]+4.0))
    return full,probe,slot


def attach(p,base):
    if not m.antenna_enabled(p):return base
    V,P=g._api();anchor,mid,d,r=placement(p);L=span(p);rad=p.canopy_antenna_bore/2
    x,y,z=anchor;v=V(*d);center=V(*mid);bottom=center-v*(L/2)
    full,probe,slot=cutters(p,base)
    if not sleeve(p):
        result=g.refined(base.cut(full))
        if not g._valid_solid(result) or base.Volume-result.Volume<.05 or g._clash(result,probe)>1e-5:
            raise ValueError('Rear antenna hole could not be cut through the shell.')
        return result
    # Fuse the new sloping bridge into both side panels before drilling.
    # The original roof bars are retained, and the sleeve meets the bridge
    # directly with a mitred underside rather than an added support block.
    bridge=_bridge_solid(p)
    if p.canopy_style==m.TRUSS_CANOPY:
        for cutter in [camera_envelope(p),*truss.insertion_clearance(p)]:
            if g._clash(bridge,cutter)>1e-5:bridge=g.refined(bridge.cut(cutter))
    # Preserve the same fastener envelope already used to finish the canopy.
    # Relief is confined to the new crossmember, never the existing screw seats.
    for sx,sy in mount_points(p).values():
        access=aio_access(p,sx,sy,bridge.BoundBox.ZMax+1,cut=True)
        if g._clash(bridge,access)>1e-6:bridge=g.refined(bridge.cut(access))
    if g._clash(base,bridge)<.05:
        raise ValueError('Rear antenna crossbar does not overlap the cage.')
    base=g.fuse([base,bridge])
    _,(uy,uz),depth,_=rear_bridge(p)
    extra=r*abs(d[1])/d[2]+3.0
    tube=P.makeCylinder(r,L+extra,bottom-v*extra,v)
    # Trim parallel to the rear slope, just inside the bridge thickness.
    # This leaves a clean connection over the full antenna angle range.
    origin=V(x-40,y+uz*depth*.8,z-uy*depth*.8)
    along=V(0,uy,uz);normal=V(0,-uz,uy)
    pts=[origin+along*u+normal*h for u,h in ((-40,0),(40,0),(40,80),(-40,80))]
    trim=P.Face(P.makePolygon(pts+[pts[0]])).extrude(V(80,0,0))
    tube=g.refined(tube.common(trim))
    parts=[tube]
    if p.canopy_antenna_zip_tie:
        lo,hi,b=_groove(p)
        if lo-b<1.5:raise ValueError('Increase antenna tube length for the zip-tie recess.')
        rr=r+p.canopy_antenna_zip_depth
        parts.extend(P.makeCylinder(rr,b,bottom+v*h,v) for h in (lo-b,hi))
    addon=g.fuse(parts)
    for cutter in [camera_envelope(p),*(truss if p.canopy_style==m.TRUSS_CANOPY else opened).insertion_clearance(p)]:
        if g._clash(addon,cutter)>1e-5:addon=g.refined(addon.cut(cutter))
    if g._clash(base,addon)<.05:
        raise ValueError('Antenna tube does not overlap the roof crossbar.')
    # Cut the cable exit through the crossbar after joining the sleeve.
    result=g.refined(g.fuse([base,addon]).cut(full))
    if slot is not None:result=g.refined(result.cut(slot))
    if not g._valid_solid(result) or g._clash(result,probe)>1e-5 or (slot is not None and g._clash(result,slot)>1e-5):
        raise ValueError('Rear antenna tube could not be joined with an open bore and entry.')
    if p.canopy_antenna_zip_tie:
        track=P.makeCylinder(r+p.canopy_antenna_zip_depth,hi-lo,bottom+v*lo,v).cut(P.makeCylinder(r,hi-lo+.2,bottom+v*(lo-.1),v))
        if g._clash(result,track)>1e-5:
            raise ValueError('Zip-tie track is obstructed. Increase tube length or adjust its angle.')
    for cutter in [camera_envelope(p),*(truss if p.canopy_style==m.TRUSS_CANOPY else opened).insertion_clearance(p)]:
        if g._clash(result,cutter)>1e-5:raise ValueError('Antenna tube obstructs camera installation.')
    for x,y in mount_points(p).values():
        driver=aio_access(p,x,y,result.BoundBox.ZMax)
        if g._clash(result,driver)>1e-5:raise ValueError('Rear antenna mount obstructs AIO screwdriver access. Reduce antenna length, angle or diameter.')
    return result

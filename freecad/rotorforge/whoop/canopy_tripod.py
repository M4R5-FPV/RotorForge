"""Three-point open lens cage; native, dimensioned cross-section lofts.

The optical cage has solid rounded ribs, a four-lobed front collar,
sculpted rectangular rear opening and a three-arm mounting foundation.
All geometry is generated in camera / mounting coordinates, without a mesh.
"""
import math
from . import geometry as g, parameters as m
from .canopy_structure import point, seat, mounting_spacer, _axis_cyl, _local_box

# Nominal radial profile stations in mm, sampled at uniform angular intervals.
rear_outer = (6.9935, 6.7556, 6.3581, 6.479, 6.7108, 7.0301, 7.4567, 8.0206, 8.7681, 9.6811, 9.7668, 9.2385, 8.8189, 8.5143, 8.3073, 8.5332, 8.9491, 8.5316, 8.3073, 8.5143, 8.8189, 9.2385, 9.7668, 9.6811, 8.7681, 8.0206, 7.4567, 7.0301, 6.7108, 6.479, 6.3588, 6.7578, 6.9945, 6.7616, 6.3598, 6.479, 6.7108, 7.0301, 7.4567, 8.0206, 8.6208, 8.5683, 8.0007, 7.5435, 7.9329, 7.9958, 7.8023, 9.0698, 9.1082, 9.0698, 7.8023, 7.9958, 7.9329, 7.5435, 8.0007, 8.5683, 8.6208, 8.0206, 7.4567, 7.0301, 6.7108, 6.479, 6.3597, 6.7604)
rear_inner = (5.5, 5.5266, 5.6078, 5.7475, 5.9532, 6.2364, 6.6148, 7.115, 7.7782, 8.6697, 8.9572, 8.4448, 8.0613, 7.7828, 7.5935, 7.4837, 7.4476, 7.4837, 7.5935, 7.7828, 8.0613, 8.4448, 8.9572, 8.6697, 7.7782, 7.115, 6.6148, 6.2364, 5.9532, 5.7475, 5.6078, 5.5266, 5.5, 5.5266, 5.6078, 5.7475, 5.9532, 6.2364, 6.6148, 7.115, 7.7782, 7.7002, 7.1588, 6.7493, 6.7941, 7.2652, 7.0886, 6.986, 6.9524, 6.986, 7.0886, 7.2652, 6.7941, 6.7493, 7.1588, 7.7002, 7.7782, 7.115, 6.6148, 6.2364, 5.9532, 5.7475, 5.6078, 5.5266)
front_outer = (7.5135, 6.9424, 5.8488, 5.7969, 5.7972, 5.7951, 5.7967, 5.7958, 5.7949, 5.797, 5.7948, 5.7944, 5.7977, 5.7943, 5.8723, 7.1683, 7.8603, 7.1684, 5.8724, 5.7937, 5.7977, 5.7944, 5.7952, 5.7972, 5.7949, 5.7961, 5.7969, 5.7951, 5.7973, 5.7971, 5.8488, 6.9424, 7.5136, 6.9593, 5.8516, 5.7981, 5.7993, 5.7973, 5.799, 5.7994, 5.7978, 5.7999, 5.7994, 5.7983, 5.8007, 5.7998, 5.8562, 6.983, 7.619, 6.983, 5.8564, 5.7995, 5.8008, 5.7983, 5.7995, 5.7999, 5.7979, 5.7995, 5.799, 5.7973, 5.7993, 5.7983, 5.8516, 6.9593)


def _rear_depth(p):
    # Keep the print-friendly hoop compact rather than multiplying the
    # original thin axial thickness into a long rear overhang.
    return max(2.4,2*p.canopy_strip_h)


def _spec(p):
    fit=max(.03,p.canopy_fit);a=p.camera_w/2+fit;b=p.camera_h/2+fit
    rear=-p.camera_d/2-_rear_depth(p)/2-fit-.06
    length=min(p.canopy_ring_l,p.camera_lens_l-.30)
    if length<.4:raise ValueError('Lens projection is too short for the three-point collar.')
    # Collar sits partway along the barrel rather than at the camera shoulder.
    start=p.camera_d/2+min(p.camera_lens_l*.26,max(.05,p.camera_lens_l-length-.12))
    end=start+length
    bore=m.lens_fit_radius(p)
    return a,b,rear,start,end,bore


def _wire(pts,smooth=True):
    V,P=g._api();vs=[V(*q) for q in pts]
    if not smooth:return P.makePolygon(vs+[vs[0]])
    curve=P.BSplineCurve()
    curve.interpolate(Points=vs,PeriodicFlag=True)
    return P.Wire([curve.toShape()])


def _radial(p,y,front,outer,rounding=1.):
    a,b,rear,start,end,bore=_spec(p)
    values=[]
    for i in range(64):
        th=i*math.tau/64;u,v=math.cos(th),math.sin(th)
        if front:
            # A circular bore, with narrow sculpted shoulders at each rib.
            # Preserve the circular bore; retain smaller sculpted lobes
            # without scaling their height along with the wall thickness.
            delta=p.canopy_wall+max(0.,front_outer[i]-5-.8)*.55*rounding
            r=bore+delta if outer else bore
            x,z=r*u,r*v
        else:
            r=rear_inner[i];x,z=r*u*a/5.5,r*v*b/7.15
            if outer:
                # Increase radial stock at the corners, where a radial
                # increment is not perpendicular to the rear hoop wall.
                j=(i-1)%64;k=(i+1)%64
                def inner_xy(n):
                    t=n*math.tau/64;rr=rear_inner[n]
                    return rr*math.cos(t)*a/5.5,rr*math.sin(t)*b/7.15
                x0,z0=inner_xy(j);x1,z1=inner_xy(k)
                tx,tz=x1-x0,z1-z0
                projection=abs(u*tz-v*tx)/max(1e-9,math.hypot(tx,tz))
                delta=p.canopy_wall/max(.6,projection)+max(0.,rear_outer[i]-r-.8)*.35*rounding
                x+=delta*u;z+=delta*v
        values.append(point(p,x,y,z))
    return values


def _rear_ring(p,smooth=True):
    V,P=g._api();a,b,rear,start,end,bore=_spec(p)
    h=_rear_depth(p)
    # Three softly rounded axial stations preserve the sculpted outline.
    outer=P.makeLoft([_wire(_radial(p,rear+f*h,False,True,k),smooth) for f,k in ((-.5,.82),(-.32,1.),(.32,1.),(.5,.82))],True,True)
    inner=P.makeLoft([_wire(_radial(p,rear-h*.5-.15,False,False),smooth),_wire(_radial(p,rear+h*.5+.15,False,False),smooth)],True,True)
    return g.refined(outer.cut(inner))


def _front_ring(p,smooth=True):
    V,P=g._api();a,b,rear,start,end,bore=_spec(p)
    h=end-start
    outer=P.makeLoft([_wire(_radial(p,start+f*h,True,True,k),smooth) for f,k in ((0,.84),(.17,1.),(.83,1.),(1,.84))],True,True)
    return g.refined(outer.cut(_axis_cyl(p,bore,start-.15,h+.30)))


# Solid, gently rounded section, with a broad flat camera-facing side.
# Identical vertex count and ordering through all loft stations.
_SOLID=((-1,.15),(-.98,.08),(-.91,.02),(-.8,0),(-.4,0),(0,0),(.4,0),(.8,0),(.91,.02),(.98,.08),(1,.15),(1,.48),(1,.78),(.95,.90),(.8,.98),(.4,1),(0,1),(-.4,1),(-.8,.98),(-.95,.90),(-1,.78),(-1,.48))


def _rib_points(p,index):
    a,b,rear,start,end,bore=_spec(p);theta=index*math.pi/2;u,v=math.cos(theta),math.sin(theta)
    # Width and radial wall depth are independently adjustable. The nominal
    # ribs barely curve outwards in plan, then merge into the ring lobes.
    base=a if index in (0,2) else b
    width=p.canopy_tripod_rib_width;depth=p.canopy_tripod_rib_depth
    rows=[]
    tip=start+(end-start)*.42
    body_end=min(tip-.05,p.camera_d/2+max(.03,p.canopy_fit)+.15)
    stations=sorted(set([rear, rear+(body_end-rear)*.16,rear+(body_end-rear)*.50,body_end,body_end+(tip-body_end)*.50,tip]))
    for y in stations:
        t=max(0.,min(1.,(y-body_end)/max(.05,tip-body_end)))
        t=t*t*(3-2*t)
        r=(base+.13)+(bore+.14-base-.13)*t
        # Keep full solid depth through both joints; the ring stock
        # intersects the rib instead of tapering it to a thin tongue.
        d=depth
        section=_SOLID
        points=[point(p,u*(r+rr*d)-v*tt*width/2,y,v*(r+rr*d)+u*tt*width/2) for tt,rr in section]
        rows.append(points)
    return rows


def _ribs(p,smooth=True):
    _,P=g._api()
    return [P.makeLoft([_wire(q,smooth) for q in _rib_points(p,i)],True,not smooth) for i in range(4)]


def _base_targets(p):
    a,b,rear,start,end,bore=_spec(p)
    # Side wings join the lower corners of the rear hoop, not four separate
    # AIO legs. A central stem joins the front eye and lower collar support.
    back=[point(p,s*(a+p.canopy_wall*.48),rear,-b+min(b*.45,2.7)) for s in (-1,1)]
    bottom=point(p,0,rear,-b-p.canopy_wall*.25)
    front=point(p,0,start+(end-start)*.48,-bore-p.canopy_wall*1.6)
    return back,bottom,front


def _rear_extensions(p):
    """Continue the lower side walls of the rear hoop towards the base.

    Use a constant section of the hoop itself, not a flared support foot.
    The optical axis supplies the rearward direction; at shallow camera
    angles keep a minimum descent so the mounting wing remains practical.
    Each section extends through the common mounting plane for exact trimming.
    """
    _,_,rear,*_=_spec(p)
    h=_rear_depth(p)
    y=rear-h*.15
    outer=_radial(p,y,False,True,.97)
    inner=_radial(p,y,False,False)
    angle=math.radians(max(35.,p.camera_tilt))
    dy,dz=-math.cos(angle),-math.sin(angle)
    lo=seat(p);land=lo+p.canopy_tab_h
    result=[]
    for indices in ([ (32-i)%64 for i in range(55,59)],list(range(55,59))):
        outside=[outer[i] for i in indices];inside=[inner[i] for i in indices]
        profile=outside+inside[::-1]
        travel=max(.2,(max(q[2] for q in profile)-lo+.20)/(-dz))
        # Project the real section onto both base faces. The wing joins this
        # narrow footprint rather than a circular or flared pedestal.
        footprint=m.convex_hull([(x,y+dy*(z0-z)/dz) for x,y,z in profile for z0 in (lo,land)])
        root=(sum(x for x,y in footprint)/len(footprint),sum(y for x,y in footprint)/len(footprint))
        result.append((outside,inside,(0.,dy*travel,dz*travel),footprint,root))
    return result


def _base_roots(p):
    return [row[-1] for row in _rear_extensions(p)]


def _rear_continuations(p,smooth=True):
    V,P=g._api();parts=[]
    for outside,inside,vector,_,_ in _rear_extensions(p):
        if smooth:
            def edge(points):
                c=P.BSplineCurve();c.interpolate(Points=[V(*q) for q in points]);return c.toShape()
            wire=P.Wire([edge(outside),P.makeLine(V(*outside[-1]),V(*inside[-1])),
                         edge(inside[::-1]),P.makeLine(V(*inside[0]),V(*outside[0]))])
        else:
            pts=outside+inside[::-1];wire=_wire(pts,False)
        parts.append(P.Face(wire).extrude(V(*vector)))
    return parts


def _scalloped_crosspiece(hull, left, right, cy, width):
    """Keep full stock at both roots, easing to a slim bridge between them.

    The inward transitions occur only in the free span between footprints.
    No part of either projected continuation can be cut away by the scallop.
    """
    if right-left<=.25:return hull
    xmid=(left+right)/2
    stations=sorted(set([x for x,y in hull]+[left+(right-left)*i/24 for i in range(25)]))
    lower=[];upper=[]
    edges=list(zip(hull,hull[1:]+hull[:1]))
    for x in stations:
        ys=[]
        for (x0,y0),(x1,y1) in edges:
            if min(x0,x1)-1e-9<=x<=max(x0,x1)+1e-9:
                if abs(x1-x0)<1e-10:ys.extend((y0,y1))
                else:ys.append(y0+(y1-y0)*(x-x0)/(x1-x0))
        if not ys:continue
        lo,hi=min(ys),max(ys)
        if left<x<right:
            f=1-abs(x-xmid)/((right-left)/2)
            ease=f*f*(3-2*f)
            # Keep the original hull if it is already narrower than the
            # target bridge; never expand or invert the boundary.
            # A continuous rear edge replaces the two protruding root tabs.
            # Relieve only the front edge, leaving a straight rear datum.
            target_hi=min(hi,lo+max(width, (hi-lo)*.55))
            hi+=(target_hi-hi)*ease
        lower.append((x,lo));upper.append((x,hi))
    outline=[]
    for q in lower+upper[::-1]:
        if not outline or math.hypot(q[0]-outline[-1][0],q[1]-outline[-1][1])>1e-8:outline.append(q)
    if len(outline)>2 and math.hypot(outline[0][0]-outline[-1][0],outline[0][1]-outline[-1][1])<1e-8:outline.pop()
    return outline


def _foundation_outlines(p):
    """Continuous rear crosspiece with tapered, tangent mounting wings.

    Enclose both projected extension footprints inside the crosspiece.
    Separate pads leave exposed corners at the junction with the wings.
    """
    w=p.canopy_rail;mounts=m.canopy_mount_posts(p)
    extensions=_rear_extensions(p);roots=[row[-1] for row in extensions]
    cx=(roots[0][0]+roots[1][0])/2;cy=(roots[0][1]+roots[1][1])/2
    margin=min(.35,w*.12)
    central=[]
    for row in extensions:
        for x,y in row[-2]:central.extend(m._disc_points(x,y,margin,12))
    def slim_arm(a,b,r):
        # Preserve a narrow shaft, with a short tangent flare at the eye.
        dx,dy=b[0]-a[0],b[1]-a[1];length=math.hypot(dx,dy)
        eye=m._disc_points(*b,p.canopy_tab_d/2,48)
        start=m._disc_points(*a,r,24)
        if length<.1:return [m.convex_hull(start+eye),m.convex_hull(start+eye)]
        lead=min(length*.45,max(p.canopy_tab_d*.75,r*2))
        near=(b[0]-dx*lead/length,b[1]-dy*lead/length)
        tip=m._disc_points(*near,r,24)
        return [m.convex_hull(start+tip),m.convex_hull(tip+eye)]
    wings=[]
    for key,root in zip(('Left','Right'),roots):
        x,y=mounts[key];dx,dy=x-root[0],y-root[1];length=math.hypot(dx,dy)
        f=min(.46,max(.16,2*w/max(length,.01)))
        neck=(root[0]+f*dx,root[1]+f*dy)
        ring=m._disc_points(*neck,w/2,24)
        central.extend(ring)
        wings.extend(slim_arm(neck,(x,y),w/2))
    hull=m.convex_hull(central)
    inner_left=max(x for x,y in extensions[0][-2])+margin
    inner_right=min(x for x,y in extensions[1][-2])-margin
    # Keep the entire neck stock too, even for unusual board rotations.
    left_wing=[q for poly in wings[:2] for q in poly]
    right_wing=[q for poly in wings[2:] for q in poly]
    if left_wing and right_wing:
        inner_left=max(inner_left,max(x for x,y in left_wing))
        inner_right=min(inner_right,min(x for x,y in right_wing))
    outlines=[_scalloped_crosspiece(hull,inner_left,inner_right,cy,w*1.12)]+wings
    _,bottom,front=_base_targets(p)
    x,y=mounts['Front']
    outlines.extend(slim_arm((cx,cy),(x,y),w*.5))
    for q in (bottom,front):
        outlines.append(m.convex_hull(m._disc_points(cx,cy,w/2,24)+m._disc_points(*q[:2],w/2,24)))
    return outlines


def _foundation(p):
    z=seat(p);h=p.canopy_tab_h
    outlines=_foundation_outlines(p)
    pieces=[g.prism(poly,z,h) for poly in outlines]
    for x,y in m.canopy_mount_posts(p).values():
        pieces.extend([g.cylinder(x,y,z,p.canopy_tab_d/2,h),mounting_spacer(p,x,y)])
    result=g.fuse(pieces)
    if not g._valid_solid(result):raise ValueError('Three-point mounting wings are disconnected.')
    return result,outlines


def _front_support(p,q,width,length,smooth=True):
    """Existing front collar brace; rear hoop uses direct continuations."""
    V,P=g._api();x,y,z=q;land=seat(p)+p.canopy_tab_h
    lo=land-min(.30,p.canopy_tab_h*.4)
    top=max(lo+.45,z+.45);h=top-lo
    bx,by=x,y
    mx,my=m.canopy_mount_posts(p)['Front']
    access=max(m.aio_nut_radius(p)+.25,p.post_hole*.86+.22)
    if abs(mx-x)<access+width/2:
        by=min(y,my-access-length/2-.20)
    stations=((0,1.,1.),(.12,1.,.95),(.32,.98,.90),(.65,.95,.85),(1,1.,.90))
    rows=[]
    for f,kw,kl in stations:
        t=f*f*(3-2*f);xx=bx+(x-bx)*t;yy=by+(y-by)*t
        pts=[]
        for i in range(24):
            a=i*math.tau/24;u=length*kl/2*math.cos(a);v=width*kw/2*math.sin(a)
            pts.append((xx-v,yy+u,lo+h*f))
        rows.append(_wire(pts,smooth))
    return P.makeLoft(rows,True,not smooth)


def insertion_clearance(p):
    a,b,*_=_spec(p);d=p.camera_d/2;fit=max(.03,p.canopy_fit)
    return [_local_box(p,-a,-d-fit,-b,2*a,2*d+2*fit,2*b)]


def _build(p,smooth):
    a,b,rear,start,end,bore=_spec(p)
    foundation,_=_foundation(p)
    back,bottom,front=_base_targets(p);w=p.canopy_rail
    upper_parts=[_rear_ring(p,smooth),_front_ring(p,smooth),*_ribs(p,smooth)]
    upper_parts += _rear_continuations(p,smooth)
    upper_parts.append(_front_support(p,front,w,w*1.85,smooth))
    # Trim each positive-volume member independently, before the union.
    # This avoids fragile near-tangent cuts across the already fused cage.
    lo=seat(p);body_cut=insertion_clearance(p)[0]
    lens_cut=_axis_cyl(p,bore,p.camera_d/2-.02,p.camera_lens_l+.12)
    cleaned=[]
    def safe_cut(shape,cutter):
        if g._clash(shape,cutter)<=1e-6:return shape
        result=g.refined(shape.cut(cutter))
        if not result.isValid() or result.Volume>shape.Volume+1e-5:
            raise ValueError('Three-point profile clearance could not be constructed. Adjust camera position or rib dimensions.')
        return result
    for pi,part in enumerate(upper_parts):
        bb=part.BoundBox
        if pi==8:
            land=seat(p)+p.canopy_tab_h
            slab=g.box(bb.XMin-1,bb.YMin-1,land,bb.XLength+2,bb.YLength+2,max(.2,bb.ZMax-land+1))
            lower=part.common(foundation)
            upper=part.common(slab)
            part=g.fuse([lower,upper])
        if bb.ZMin<lo:
            part=g.refined(part.common(g.box(bb.XMin-1,bb.YMin-1,lo,bb.XLength+2,bb.YLength+2,max(.2,bb.ZMax-lo+1))))
        for ci,cutter in enumerate((body_cut,lens_cut)):
            try:part=safe_cut(part,cutter)
            except ValueError as exc:raise ValueError(f'Three-point upper member {pi+1}: camera/lens clearance {ci+1} failed.') from exc
        for x,y in m.canopy_mount_posts(p).values():
            land=seat(p)+p.canopy_tab_h
            radius=max(m.aio_nut_radius(p)+.25,p.post_hole*.86+.22)
            access_h=max(.1,part.BoundBox.ZMax-land+1) if m.top_fastening(p) else m.aio_nut_height(p)+max(.4,p.aio_thread_extra+.15)
            access=g.cylinder(x,y,land,radius,access_h)
            try:part=safe_cut(part,access)
            except ValueError as exc:raise ValueError(f'Three-point upper member {pi+1}: fastener access could not be cut. Adjust camera position or mounting spacing.') from exc
        if not part.isNull():cleaned.extend(part.Solids)
    foundation=safe_cut(foundation,body_cut)
    # All parts have positive overlap; use a single kernel union after
    # clearance operations rather than intersecting an ever larger cage.
    result=g.fuse([foundation]+cleaned)
    if not g._valid_solid(result):raise ValueError('Three-point cage joint could not form one solid. Adjust camera position or rib thickness.')
    for x,y in m.canopy_mount_posts(p).values():
        z=m.canopy_spacer_base(p,x,y);land=seat(p)+p.canopy_tab_h
        result=g.refined(result.cut(g.cylinder(x,y,z-.2,p.post_hole/2,land-z+.4)))
    if not g._valid_solid(result):raise ValueError('Three-point lens cage is disconnected. Check camera height, position and rib thickness.')
    if any(g._clash(result,s)>1e-5 for s in insertion_clearance(p)):raise ValueError('Camera body clearance is obstructed.')
    if g._clash(result,lens_cut)>1e-5:raise ValueError('Lens opening is obstructed.')
    return result


def build(p):
    """Use smooth native sections first; fall back only after a failed build.

    Both paths keep the same dimensions, three mounts, trimmed roots and
    clearance checks. No stale shape is returned when both attempts fail.
    """
    p=m.tripod_printable_dimensions(p)
    try:
        return _build(p,True)
    except (ValueError,RuntimeError) as first:
        try:
            result=_build(p,False)
        except (ValueError,RuntimeError) as second:
            raise ValueError(f'Three-point canopy: smooth and conservative lofts failed. {second}') from first
        try:
            import FreeCAD as App
            App.Console.PrintWarning('RotorForge: three-point canopy required conservative section lofts; dimensions and mounting axes are unchanged.\n')
        except (ImportError,AttributeError):
            pass
        return result


def layout(p):
    p=m.tripod_printable_dimensions(p)
    a,b,rear,start,end,bore=_spec(p);paths=[]
    for y,front in ((rear,False),((start+end)/2,True)):
        for outer in (False,True):
            q=_radial(p,y,front,outer);paths.append(q+[q[0]])
    for i in range(4):
        rows=_rib_points(p,i)
        for j in (0,12):paths.append([q[j] for q in rows])
    for outside,inside,vector,footprint,_ in _rear_extensions(p):
        for x,y,z in (outside[0],outside[-1],inside[0],inside[-1]):
            t=max(0.,(seat(p)-z)/vector[2])
            paths.append([(x,y,z),(x,y+vector[1]*t,z+vector[2]*t)])
    for q in _foundation_outlines(p):
        paths.append([(x,y,seat(p)) for x,y in q+[q[0]]])
    return 0.,start,paths

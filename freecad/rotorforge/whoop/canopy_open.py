"""Open angular truss cage with side-screw camera mounting."""
import math
from . import geometry as g, parameters as m
from .canopy_structure import *
from .canopy_structure import _axis_cyl, _local_box, _capsule


def _outline(p):
    p=nominal_camera(p)
    a,b,w,t=dims(p);cx=p.aio_x+p.camera_x;cy=p.aio_y+p.camera_y
    land=seat(p)+p.canopy_tab_h-.25
    cam=camera_outline(p); back=min(q[1] for q in cam); front=max(q[1] for q in cam); top=max(q[2] for q in cam)+max(w*2.15,p.canopy_hood_extra+.25)
    y0=min(back-5*w,min(y for x,y in mount_points(p).values())+2.3*w);y1=front+max(2.2*w,1.8)
    if top-land<5*t:top=land+5*t
    # Sloping front loop, long top rail, broad lower sill and chamfered rear.
    # Height and forward extent respond to the transformed camera envelope.
    slope=min((y1-y0)*.19,max(1.7,(top-land)*math.tan(math.radians(p.camera_tilt))*.42))
    r=min(2.1,(top-land)*.13,(y1-y0)*.10)
    outer=[(y0,land+r),(y0+r,land),(y1-r,land),(y1,land+r),(y1-slope,top-r),(y1-slope-r,top),(min(back-2*w,y0+(y1-y0)*.43),top-(top-land)*.10),(y0,land+(top-land)*.48)]
    return outer,y0,y1,land,top


def _panel(p,sign,outer,y0,y1,land,top):
    V,P=g._api();a,b,w,t=dims(p);cx=p.aio_x+p.camera_x
    # A single prismatic side frame, with an inset opening and two diagonal
    # load paths meeting at the camera screw. Broad frame members, not tabs.
    def poly(points):
        pts=[V(cx+sign*a,y,z) for y,z in points];return P.Face(P.makePolygon(pts+[pts[0]])).extrude(V(sign*t,0,0))
    # Offset every convex outline edge inward by a real web width.
    inner=list(outer);web=max(1.7,w*1.9,p.canopy_rail*.62)+(1-p.canopy_vent_scale)*w*.75
    for (y,z),(yy,zz) in zip(outer,outer[1:]+outer[:1]):
        dy=yy-y;dz=zz-z;n=math.hypot(dy,dz)
        def dist(q):return (dy*(q[1]-z)-dz*(q[0]-y))/n-web
        nxt=[]
        for l,r in zip(inner,inner[1:]+inner[:1]):
            dl,dr=dist(l),dist(r)
            if dl>=0:nxt.append(l)
            if (dl>=0)!=(dr>=0):
                k=dl/(dl-dr);nxt.append((l[0]+k*(r[0]-l[0]),l[1]+k*(r[1]-l[1])))
        inner=nxt
        if len(inner)<3:raise ValueError('Truss frame too small for selected wall width.')
    ring=poly(outer).cut(poly(inner));_,sy,sz=side_axis(p);pivot=(sy,sz)
    # Each gusset reaches a different rail; the screw boss is a true integral
    # cylindrical seat and not a hole drilled through a narrow ribbon.
    rad=p.camera_side_hole/2+max(1.05,w)
    brace=max(web,2.1)
    endpoints=[(outer[6][0]+web,outer[6][1]-web*.5),(sy-2.7*web,land+web*.45),(outer[5][0]-web,top-web*.45)]
    # Fourth load path: brace the camera pivot to the lower front corner.
    # Anchor at the chamfer midpoint so the clipped rib overlaps both rails
    # without changing the existing outer silhouette or screw position.
    front_corner=tuple((u+v)*.5 for u,v in zip(outer[2],outer[3]))
    endpoints.append(front_corner)
    ribs=[poly(_capsule(pivot,q,brace/2)) for q in endpoints]
    ribs.append(poly(_capsule((y0+web,land+web*.6),(outer[6][0]+web,outer[6][1]-web*.65),web/2)))
    bosses=[side_bore(p,sign,rad,a,t)] if m.camera_side_fastening(p) else []
    panel=g.fuse([ring]+bosses+[r.common(poly(outer)) for r in ribs])
    if not g._valid_solid(panel):raise ValueError('Invalid open truss panel.')
    return panel


def insertion_clearance(p):
    if m.lens_retention(p):
        from . import canopy_sculpted
        return canopy_sculpted.insertion_clearance(p)
    # Front-load the camera below a connected roof at the selected tilt.
    a,b,w,t=dims(p);pts=camera_outline(p);cx=p.aio_x+p.camera_x
    yy=[q[1] for q in pts];zz=[q[2] for q in pts]
    return [g.box(cx-a,min(yy)-.03,min(zz)-.03,2*a,80,max(zz)-min(zz)+.06)]


def _side_gussets(p, land, web):
    """Fill the lateral gaps within the curved four-point perimeter.

    A broad web starts at the top of the lower side rail and tapers to
    the existing AIO seat height. Keep the inner camera bay open.
    """
    V,P=g._api();a,b,w,t=dims(p);cx=p.aio_x+p.camera_x
    px,py=p.aio_x,p.aio_y
    pts=sorted(mount_points(p).values(),key=lambda q:math.atan2(q[1]-py,q[0]-px))
    # Use the same centreline as perimeter(), so the fill reaches the
    # middle of the curved rails without projecting outside their outline.
    boundary=[]
    for (x,y),(xx,yy) in zip(pts,pts[1:]+pts[:1]):
        mx,my=(x+xx)/2,(y+yy)/2;dist=math.hypot(mx-px,my-py)
        k=min(.32,2.4*w/max(.01,dist));qx=mx+(px-mx)*k;qy=my+(py-my)*k
        for i in range(24):
            f=i/24;boundary.append(((1-f)**2*x+2*f*(1-f)*qx+f*f*xx,(1-f)**2*y+2*f*(1-f)*qy+f*f*yy))
    floor=seat(p)+.06;padtop=seat(p)+p.canopy_tab_h
    result=[]
    for sign in (-1,1):
        root=cx+sign*(a+.12)
        def dist(q):return sign*(q[0]-root)
        poly=[]
        for l,r in zip(boundary,boundary[1:]+boundary[:1]):
            dl,dr=dist(l),dist(r)
            if dl>=0:poly.append(l)
            if (dl>=0)!=(dr>=0):
                k=dl/(dl-dr);poly.append((l[0]+k*(r[0]-l[0]),l[1]+k*(r[1]-l[1])))
        span=max((dist(q) for q in poly),default=0)
        if len(poly)<3 or span<.3:continue
        # Smoothstep taper begins inside the lower rail and finishes flat
        # at the AIO mounting plane. Use a single spline in the XZ plane.
        rise=max(.35,land+web-padtop);flat=min(t*.55,span*.2)
        y=min(q[1] for q in poly)-1;depth=max(q[1] for q in poly)-y+1
        top=[]
        for i in range(13):
            f=i/12;u=flat+(span-flat)*f;z=padtop+rise*(1-f*f*(3-2*f))
            top.append(V(root+sign*u,y,z))
        first=V(root,y,padtop+rise);last=top[-1]
        bottom0=V(root,y,floor);bottom1=V(last.x,y,floor)
        edges=[P.makeLine(bottom0,first),P.makeLine(first,top[0]),g._smooth_edge(top),P.makeLine(last,bottom1),P.makeLine(bottom1,bottom0)]
        ramp=P.Face(P.Wire(edges)).extrude(V(0,depth,0))
        fill=g.prism(poly,floor,rise+padtop-floor+.1).common(ramp)
        if not fill.isNull() and fill.Volume>1e-5:result.append(fill)
    return result


def build(p):
    if p.canopy_style=='None':return None
    a,b,w,t=dims(p);outer,y0,y1,land,top=_outline(p);cx=p.aio_x+p.camera_x
    panels=[_panel(p,s,outer,y0,y1,land,top) for s in (-1,1)]
    web=max(1.7,w*1.9,p.canopy_rail*.62)+(1-p.canopy_vent_scale)*w*.75
    # Crossmembers turn two planar sidewalls into a genuine spatial cage.
    camtop=max(q[2] for q in camera_outline(p));q0,q1=outer[6],outer[5]
    for f in (.30,.81):
        y=q0[0]+f*(q1[0]-q0[0]);z=q0[1]+f*(q1[1]-q0[1]);z0=max(camtop+.08,z-web*.80)
        if z-z0>.25:panels.append(g.box(cx-a-.25,y-web*.43,z0,2*a+.5,web*.86,z-z0+.04))
    panels.append(g.box(cx-a-.25,y0+web*.4,land+web*.30,2*a+.5,web,web*.66))
    foundation=perimeter(p,2.4*w)
    upper=g.fuse(panels+_side_gussets(p,land,web));inserts=insertion_clearance(p)
    if m.lens_retention(p):
        from . import canopy_lens
        for cut in [camera_envelope(p),*inserts]:
            upper=g.refined(upper.cut(cut));foundation=g.refined(foundation.cut(cut))
        upper=canopy_lens.attach(p,upper,inserts,open_cage=True)
    return finish(p,upper,foundation,inserts,t,side_screws=m.camera_side_fastening(p))


def layout(p):
    a,b,w,t=dims(p);outer,*_=_outline(p);cx=p.aio_x+p.camera_x
    return 0.,p.camera_d/2,[[(cx+s*(a+t),y,z) for y,z in outer+[outer[0]]] for s in (-1,1)]

"""Shared four-point base and side-camera fastening for native canopy solids."""
import math
from dataclasses import replace
from . import geometry as g, parameters as m


def spacer_base(p): return p.post_h+p.aio_h

def seat(p): return spacer_base(p)+p.canopy_gap

def spacer_radius(p): return min(p.canopy_tab_d/2,max(p.post_hole/2+.4,p.post_d/2))

def mounting_spacer(p,x,y):
    z=m.canopy_spacer_base(p,x,y)
    return g.cylinder(x,y,z,spacer_radius(p),p.canopy_gap+.15+(p.aio_h if z==p.post_h else 0))

def point(p,x,y,z):
    a=math.radians(p.camera_tilt); c=math.cos(a); s=math.sin(a)
    return (p.aio_x+p.camera_x+x,p.aio_y+p.camera_y+y*c-z*s,spacer_base(p)+p.camera_z+y*s+z*c)

def nominal_camera(p):
    """Fixed fore/aft canopy envelope; camera_y only moves the actual camera."""
    return replace(p, camera_y=m.Parameters().camera_y)

def mount_points(p): return m.posts(p)

def camera_outline(p):
    body=[point(p,x,y,z) for x in (-p.camera_w/2,p.camera_w/2) for y in (-p.camera_d/2,p.camera_d/2) for z in (-p.camera_h/2,p.camera_h/2)]
    r=p.camera_lens_d/2
    return body+[point(p,r*math.cos(i*math.tau/32),y,r*math.sin(i*math.tau/32)) for y in (p.camera_d/2,p.camera_d/2+p.camera_lens_l) for i in range(32)]

def _axis_cyl(p,r,y,h,x=0,z=0):
    V,P=g._api();a=V(*point(p,x,y,z));b=V(*point(p,x,y+h,z));return P.makeCylinder(r,h,a,(b-a)*(1/h))

def _local_box(p,x,y,z,w,l,h):
    V,P=g._api();pts=[V(*point(p,a,y,b)) for a,b in ((x,z),(x+w,z),(x+w,z+h),(x,z+h))]
    return P.Face(P.makePolygon(pts+[pts[0]])).extrude(V(*point(p,0,l,0))-V(*point(p,0,0,0)))

def camera_parts(p):
    return (_local_box(p,-p.camera_w/2,-p.camera_d/2,-p.camera_h/2,p.camera_w,p.camera_d,p.camera_h),_axis_cyl(p,p.camera_lens_d/2,p.camera_d/2,p.camera_lens_l))

def camera_envelope(p): return g.fuse(list(camera_parts(p)))

def dims(p):
    w=max(p.canopy_wall,p.canopy_strip_h); t=max(1.8,2*w); a=p.camera_w/2+max(.03,p.canopy_fit); b=p.camera_h/2+max(.03,p.canopy_fit)
    return a,b,w,t

def _capsule(a,b,r):
    return m.convex_hull(m._disc_points(*a,r,20)+m._disc_points(*b,r,20))

def beam_xy(p,a,b,width): return g.prism(_capsule(a,b,width/2),seat(p),p.canopy_tab_h)

def base(p,y0,y1,outer_width=None):
    """Four integral seats feed two longitudinal mounting sills via curved spokes.

    No peripheral rectangular plate or rear equipment platform. The support
    axes follow the AIO, independently of camera tilt and position.
    """
    a,b,w,t=dims(p); cx=p.aio_x+p.camera_x; land=seat(p); width=max(t,p.canopy_rail)
    if outer_width is None:outer_width=t
    pieces=[];centres=[]
    for sign in (-1,1):
        x=cx+sign*(a+outer_width/2)
        pieces.append(g.box(x-outer_width/2,y0,land,outer_width,y1-y0,p.canopy_tab_h))
        centres.append(x)
    # Join the two sills at the forward end, below and outside the camera opening.
    pieces.append(beam_xy(p,(centres[0],y1-width*.18),(centres[1],y1-width*.18),min(width,max(1.6,p.canopy_tab_h*1.6))))
    for x,y in mount_points(p).values():
        pieces += [g.cylinder(x,y,land,p.canopy_tab_d/2,p.canopy_tab_h),mounting_spacer(p,x,y)]
        nearest=min(abs(x-u) for u in centres)
        for u in centres:
            if abs(x-u)>nearest+max(1.,a*.40):continue
            v=max(y0+width*.28,min(y1-width*.28,y));dx=u-x;dy=v-y
            # A broad swept arc with an inward bend, rather than a thin tab.
            bend=min(2.5,math.hypot(dx,dy)*.26)
            if abs(dx)>abs(dy):q=(x+.5*dx,y+.5*dy+bend*(1 if y<(y0+y1)/2 else -1))
            else:q=(x+.5*dx+bend*(1 if x<cx else -1),y+.5*dy)
            length=math.hypot(dx,dy)
            if length<.1:continue
            # A quadratic swept centerline with normal-offset rails.
            left=[];right=[]
            for i in range(19):
                f=i/18;xx=(1-f)**2*x+2*f*(1-f)*q[0]+f*f*u;yy=(1-f)**2*y+2*f*(1-f)*q[1]+f*f*v
                tx=2*((1-f)*(q[0]-x)+f*(u-q[0]));ty=2*((1-f)*(q[1]-y)+f*(v-q[1]));norm=max(1e-8,math.hypot(tx,ty))
                left.append((xx-ty/norm*width/2,yy+tx/norm*width/2));right.append((xx+ty/norm*width/2,yy-tx/norm*width/2))
            pieces.extend([g.prism(left+right[::-1],land,p.canopy_tab_h),g.cylinder(u,v,land,width/2,p.canopy_tab_h)])
    out=g.fuse(pieces)
    if not g._valid_solid(out):raise ValueError('The four-point foundation is disconnected. Adjust camera position or base width.')
    return out

def side_axis(p): return point(p,0,p.camera_side_y,p.camera_side_z)

def side_bore(p,sign,r,start,length):
    V,P=g._api();_,y,z=side_axis(p);cx=p.aio_x+p.camera_x
    return P.makeCylinder(r,length,V(cx+sign*start,y,z),V(sign,0,0))

def aio_access(p,x,y,top,*,cut=False):
    """Rear nut is held from the perimeter on the sculpted shell; the
    screw is driven from below, as in the actual AIO fastener reference.
    Do not project the oversized nut clearance through the rear roof.
    Other fasteners (and all open cage fasteners) keep vertical access.
    """
    land=seat(p)+p.canopy_tab_h
    if m.top_fastening(p):
        # Vertical insertion path for the actual head and screwdriver.
        return g.cylinder(x,y,land,m.aio_access_radius(p,cut),max(1,top-land+.5))
    rear=min(v for u,v in mount_points(p).values())
    if p.canopy_style==m.SCULPTED_CANOPY and abs(y-rear)<1e-6:
        # Match the nut envelope used by references.build, with a small
        # wrench clearance. Open the shallow pocket toward the perimeter.
        r=m.aio_nut_radius(p)+.25
        h=m.aio_nut_height(p)+max(.35,p.aio_thread_extra+.1)
        return g.prism(_capsule((x,y),(x,y-2*r-p.canopy_tab_d),r),land,h)
    return g.cylinder(x,y,land,m.aio_access_radius(p,cut),max(1,top-land+(.0 if cut else .5),m.aio_nut_height(p)+p.aio_thread_extra+.1))


def finish(p,upper,foundation,insert,thickness,*,side_screws=True):
    a,b,w,t=dims(p); land=seat(p)+p.canopy_tab_h
    # Cut the upper structure separately; preserve the complete flat AIO seats.
    for x,y in mount_points(p).values():
        upper=g.refined(upper.cut(aio_access(p,x,y,upper.BoundBox.ZMax+1,cut=True)))
    out=g.fuse([foundation]+list(upper.Solids))
    for x,y in mount_points(p).values():
        z=m.canopy_spacer_base(p,x,y)
        out=g.refined(out.cut(g.cylinder(x,y,z-.2,p.post_hole/2,land-z+.4)))
    # Flat bearing surfaces near the camera and coaxial driver clearances.
    # The through-hole is cut from each inner face; larger external clearance
    # begins only outside the screw-bearing wall, never through its seat.
    for sign in ((-1,1) if side_screws else ()):
        out=g.refined(out.cut(side_bore(p,sign,p.camera_side_hole/2,a-.15,100)))
        out=g.refined(out.cut(side_bore(p,sign,p.camera_side_hole/2+max(1.1,w*.65),a+thickness,100)))
    if not g._valid_solid(out):raise ValueError('Camera or AIO screw access disconnects the canopy.')
    for x,y in mount_points(p).values():
        tab=g.cylinder(x,y,seat(p),p.canopy_tab_d/2,p.canopy_tab_h).cut(g.cylinder(x,y,seat(p)-.1,p.post_hole/2,p.canopy_tab_h+.2))
        if g._clash(out,tab)<tab.Volume*.999:raise ValueError('AIO screw seat was damaged.')
        if g._clash(out,aio_access(p,x,y,out.BoundBox.ZMax))>1e-5:raise ValueError('AIO screw driver access is obstructed.')
    for sign in ((-1,1) if side_screws else ()):
        pad=side_bore(p,sign,p.camera_side_hole/2+max(.65,w*.65),a,thickness).cut(side_bore(p,sign,p.camera_side_hole/2,a-.1,thickness+.2))
        if g._clash(out,pad)<pad.Volume*.99:raise ValueError('Camera side screw has insufficient bearing material.')
    if g._clash(out,camera_envelope(p))>1e-5 or any(g._clash(out,s)>1e-5 for s in insert):raise ValueError('Camera installation path is obstructed.')
    return out


def perimeter(p, bend=0.0):
    """Closed four-point mounting frame with broad curved webs."""
    cx,cy=p.aio_x,p.aio_y;land=seat(p);a,b,w,t=dims(p)
    pts=sorted(mount_points(p).values(),key=lambda q:math.atan2(q[1]-cy,q[0]-cx))
    width=max(p.canopy_rail,2.4*w,p.post_hole+1.0)
    parts=[]
    for x,y in pts:
        parts.extend([g.cylinder(x,y,land,p.canopy_tab_d/2,p.canopy_tab_h),mounting_spacer(p,x,y)])
    for (x,y),(xx,yy) in zip(pts,pts[1:]+pts[:1]):
        mx,my=(x+xx)/2,(y+yy)/2;dist=math.hypot(mx-cx,my-cy)
        qx,qy=mx+(cx-mx)*min(.32,bend/max(.01,dist)),my+(cy-my)*min(.32,bend/max(.01,dist))
        left=[];right=[]
        for i in range(25):
            f=i/24;u=(1-f)**2*x+2*f*(1-f)*qx+f*f*xx;v=(1-f)**2*y+2*f*(1-f)*qy+f*f*yy
            dx=2*((1-f)*(qx-x)+f*(xx-qx));dy=2*((1-f)*(qy-y)+f*(yy-qy));d=math.hypot(dx,dy)
            left.append((u-dy/d*width/2,v+dx/d*width/2));right.append((u+dy/d*width/2,v-dx/d*width/2))
        parts.append(g.prism(left+right[::-1],land,p.canopy_tab_h))
    return g.fuse(parts)

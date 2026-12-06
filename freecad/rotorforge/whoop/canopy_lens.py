"""Integral screwless lens collar with independent bore diameter adjustment."""
import math
from . import geometry as g, parameters as m
from .canopy_structure import dims, point, camera_envelope, _axis_cyl, _local_box, aio_access, mount_points


def spec(p):
    a,b,w,t=dims(p);d=p.camera_d/2
    root=d+.02
    end=min(d+p.camera_lens_l-.2,root+max(.4,p.canopy_ring_l))
    bore=max(p.camera_lens_d/2+max(.03,p.canopy_fit),m.lens_fit_radius(p))
    return root,end,bore,bore+max(w,1.15)


def attach(p,upper,inserts,*,open_cage=False,truss=False):
    a,b,w,t=dims(p);root,end,bore,rad=spec(p)
    if end<=root+.25:raise ValueError('Lens projection is too short for a retaining collar.')
    # Smooth circular shoulder rather than the exposed rectangular wings
    # of the old sculpted shell. Open cage needs its own lateral bridges.
    parts=[_axis_cyl(p,rad,root,end-root)]
    if open_cage:
        # The cage is held at its nominal fore/aft position, whereas the
        # lens moves with the camera. Connect each collar shoulder to the
        # actual camera-pivot rib, rather than assuming material exists
        # directly opposite the collar in its transverse plane.
        from .canopy_structure import _capsule
        V,P=g._api()
        yy=(root+end)/2
        for sign in (-1,1):
            x0=sign*(bore+rad)/2
            x1=sign*(a+t*.57)
            web=max(1.0,w)
            # Two overlapping swept capsules: a radial shoulder first,
            # then a rearward bridge outside the camera body clearance.
            # Rounded ends avoid projecting separate rectangular tabs.
            elbow=sign*max(a+web*.45,abs(x0)+web*.55)
            route=[((x0,yy),(elbow,yy)),((elbow,yy),(x1,p.camera_side_y))]
            for start,stop in route:
                outline=_capsule(start,stop,web*.66)
                points=[V(*point(p,x,y,-web)) for x,y in outline]
                face=P.Face(P.makePolygon(points+[points[0]]))
                direction=V(*point(p,0,0,2*web))-V(*point(p,0,0,0))
                parts.append(face.extrude(direction))
    elif not truss:
        parts.append(_axis_cyl(p,max(rad+w*.8,a+w*.8),root,min(end-root,max(2*w,2.4))))
    collar=g.refined(g.fuse(parts).cut(_axis_cyl(p,bore,root-.3,end-root+.6)))
    for cut in [camera_envelope(p),*inserts]:
        if g._clash(collar,cut)>1e-6:collar=g.refined(collar.cut(cut))
    if g._clash(upper,collar)<.02:raise ValueError('Lens collar does not reach canopy side walls; adjust camera position or wall thickness.')
    out=g.fuse([upper,collar])
    for cut in [camera_envelope(p),*inserts]:
        if g._clash(out,cut)>1e-6:out=g.refined(out.cut(cut))
    return out


def press_fit(p,base):
    """Finish the bearing bore after rigid installation checks.

    Intentional interference is allowed only on this short annular bearing
    surface; the camera body and all other installation clearances remain checked.
    """
    root,end,bore,rad=spec(p);target=m.lens_fit_radius(p)
    # A short axial lead-in at the insertion end; retain a continuous ring.
    lead=min(.25,(end-root)*.2);start=root+lead
    # Clear the precise bore first, including any larger original pod ring.
    out=g.refined(base.cut(_axis_cyl(p,target,start-.01,end-start+.02)))
    if target<bore-1e-6:
        liner=_axis_cyl(p,rad-.15,start,end-start).cut(_axis_cyl(p,target,start-.1,end-start+.2))
        if g._clash(out,liner)<.02:raise ValueError('Press-fit bearing is not attached to the canopy.')
        out=g.fuse([out,liner])
    if not g._valid_solid(out):raise ValueError('Press-fit bore disconnected the canopy.')
    for x,y in mount_points(p).values():
        if g._clash(out,aio_access(p,x,y,out.BoundBox.ZMax))>1e-5:raise ValueError('Press-fit collar obstructs AIO fastener access.')
    # Verify an unobstructed cylindrical optical opening at the target bore.
    if g._clash(out,_axis_cyl(p,target,start,end-start))>1e-5:raise ValueError('Press-fit bore is obstructed.')
    return out


def outline(p):
    root,end,bore,rad=spec(p)
    return [[point(p,r*math.cos(i*math.tau/40),end,r*math.sin(i*math.tau/40)) for i in range(41)] for r in (rad,m.lens_fit_radius(p))]

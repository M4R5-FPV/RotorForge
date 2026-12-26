"""Ray-cast the generated Whoop solids using the modular camera-view kernel."""
import math
from .. import camera_view as cv
from . import canopy, parameters as m, fpv_profiles as profiles


def scene(assembly,p=None):
    shapes={'Frame / guards':assembly.body}
    for key,shape in assembly.holders.items():
        shapes['Camera cradle' if key=='WhoopCradle' else 'Canopy' if key=='WhoopCanopy' else 'Battery holder '+key.removeprefix('WhoopBatteryHolder')]=shape
    for key,shape in assembly.refs.items():
        if key in ('WhoopAIO','WhoopBattery'):shapes[key.removeprefix('Whoop')]=shape
    if p is not None:
        from . import geometry as g
        base=m.pad_bottom(p)+p.motor_pad_h
        top=m.reference_prop_z(p)-p.prop_hub_h/2 if p.detail_motors else p.prop_z
        radius=(m.motor_reference_dimensions(p)[0] if p.detail_motors else (p.motor_ref_d or p.motor_pad_d))/2
        if top>base:
            for key,(x,y) in m.motors(p).items():shapes['Motor '+key]=g.cylinder(x,y,base,radius,top-base)
    tris=cv.tessellate_physical(shapes,list(shapes),tolerance=.25)
    return tris,cv.make_bvh(tris)


def render(p,mesh,width=128,height=96,aspect='Camera default',fov=0.,pupil=0.):
    if p.canopy_style=='None':raise ValueError('Enable a canopy to define the camera pose.')
    if width<=0 or height<=0:raise ValueError('Invalid image dimensions.')
    diag,aspect,axes=profiles.optics(p,aspect,fov)
    eye=canopy.point(p,0,p.camera_d/2+(pupil if pupil>0 else max(.2,p.camera_lens_l*.87)),0)
    z=m.reference_prop_z(p) if p.detail_motors else p.prop_z
    discs=tuple((x,y,z,p.prop/2,key) for key,(x,y) in m.motors(p).items())
    tris,tree=mesh;pixels=[];solid_count=prop_count=0;roles={}
    pitch=math.radians(p.camera_tilt);cos_pitch=math.cos(pitch);sin_pitch=math.sin(pitch)
    rays=cv._base_ray_directions(width,height,aspect,diag,axes)
    for directions in rays:
        row=[]
        for dx,dy,dz in directions:
            ray=(dx,dy*cos_pitch-dz*sin_pitch,dy*sin_pitch+dz*cos_pitch)
            hit=cv.first_hit(tris,tree,eye,ray) if tris else None
            prop=cv.first_visible_propeller(eye,ray,discs,hit)
            if hit:
                solid_count+=1;roles[hit[0]]=roles.get(hit[0],0)+1
            if prop:prop_count+=1
            row.append('Propeller sweep' if prop else hit[0] if hit else None)
        pixels.append(row)
    return dict(pixels=pixels,solid_pct=solid_count*100/(width*height),prop_pct=prop_count*100/(width*height),roles=roles,aspect=aspect,fov=diag,eye=eye)


def workspace(parent,acquire):
    """Embedded editor page; exact geometry and ray casting run only on request."""
    from .editor import QtCore,QtGui,QtWidgets,_label
    from .tooltips import VIEW_TIPS, set_field_tip

    class PreviewLabel(QtWidgets.QLabel):
        def __init__(self):
            super().__init__('Click Render camera view to inspect obstructions.')
            self.source=None;self.setWordWrap(True);self.setAlignment(QtCore.Qt.AlignCenter)
            self.setMinimumSize(220,180);self.setSizePolicy(QtWidgets.QSizePolicy.Ignored,QtWidgets.QSizePolicy.Expanding)
            self.setStyleSheet('background:#20262c;color:#e3e7ea;')
        def reset(self,message):
            self.source=None;self.clear();self.setText(message)
        def display(self,im):
            self.source=QtGui.QPixmap.fromImage(im);self.rescale()
        def rescale(self):
            if self.source is not None:
                self.setPixmap(self.source.scaled(self.contentsRect().size(),QtCore.Qt.KeepAspectRatio,QtCore.Qt.FastTransformation))
        def resizeEvent(self,event):
            super().resizeEvent(event);self.rescale()

    class Workspace(QtWidgets.QWidget):
        def __init__(self):
            super().__init__(parent)
            self.signature=None;self.mesh=None;self.rendered=False
            root=QtWidgets.QHBoxLayout(self);root.setContentsMargins(0,0,0,0)
            options=QtWidgets.QGroupBox('Camera options');options.setMinimumWidth(255);options.setMaximumWidth(345)
            left=QtWidgets.QVBoxLayout(options);root.addWidget(options,1)
            preview=QtWidgets.QGroupBox('Virtual camera preview');right=QtWidgets.QVBoxLayout(preview);root.addWidget(preview,3)
            form=QtWidgets.QFormLayout();form.setRowWrapPolicy(QtWidgets.QFormLayout.WrapLongRows);left.addLayout(form)
            self.camera=_label('');self.tilt=_label('');form.addRow('Camera',self.camera);form.addRow('Actual tilt',self.tilt)
            self.aspect=QtWidgets.QComboBox();self.aspect.addItems(['Camera default','4:3','16:9']);form.addRow('Aspect ratio',self.aspect)
            self.fov=QtWidgets.QDoubleSpinBox();self.fov.setRange(0,180);self.fov.setSpecialValueText('Profile');self.fov.setSuffix('°');form.addRow('Diagonal FOV',self.fov)
            self.pupil=QtWidgets.QDoubleSpinBox();self.pupil.setRange(0,30);self.pupil.setSpecialValueText('Automatic');self.pupil.setSuffix(' mm');form.addRow('Pupil from body front',self.pupil)
            for key in ('camera','tilt','aspect','fov','pupil'):set_field_tip(form,getattr(self,key),VIEW_TIPS[key])
            self.render_button=QtWidgets.QPushButton('Render camera view');self.render_button.setToolTip(VIEW_TIPS['render']);self.render_button.setAutoDefault(False);left.addWidget(self.render_button)
            left.addWidget(_label('Grey: frame / guards\nDark grey: motor envelope\nOrange: canopy\nGreen: AIO\nPurple: battery / holder\nCyan: visible propeller sweep\nBlue: clear view'))
            left.addWidget(_label('Uses current generated solids. Propeller sweep is not a permanent obstruction. Lens projection and entrance pupil are estimates; verify with real footage.'))
            self.info=_label('');left.addWidget(self.info);left.addStretch(1)
            self.image=PreviewLabel();right.addWidget(self.image,1)
            self.status=_label('');right.addWidget(self.status)
            self.aspect.currentIndexChanged.connect(self.optics_changed);self.fov.valueChanged.connect(self.optics_changed);self.pupil.valueChanged.connect(self.optics_changed)
            self.render_button.clicked.connect(self.update_view)
        def invalidate(self,message='Frame settings changed. Render camera view to inspect the new geometry.'):
            self.signature=None;self.mesh=None;self.clear_result(message)
        def clear_result(self,message):
            self.rendered=False;self.image.reset(message);self.status.setText('');self.info.setText('')
        def optics_changed(self,*_):
            self.clear_result('Optical settings changed. Render camera view to update the preview.')
        def sync_parameters(self,p):
            sig=m.geometry_signature(p)
            if self.signature is not None and sig!=self.signature:self.invalidate()
            self.camera.setText(p.camera_profile);self.tilt.setText(f'{p.camera_tilt:g}°')
            enabled=p.canopy_style!='None';self.render_button.setEnabled(enabled)
            if not enabled:self.clear_result('Select a canopy in FPV > Camera to enable the virtual camera view.')
            elif self.image.source is None and self.signature is None and self.image.text().startswith('Select a canopy'):
                self.clear_result('Click Render camera view to inspect obstructions.')
        def update_view(self):
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
            try:
                result=acquire()
                if result is None:
                    self.invalidate('Render cancelled.');return
                p,assembly=result;self.sync_parameters(p);sig=m.geometry_signature(p)
                if self.mesh is None or sig!=self.signature:
                    self.mesh=scene(assembly,p);self.signature=sig
                _,a,_=profiles.optics(p,self.aspect.currentText(),self.fov.value());w=160;h=90 if a=='16:9' else 120
                r=render(p,self.mesh,w,h,self.aspect.currentText(),self.fov.value(),self.pupil.value());im=QtGui.QImage(w,h,QtGui.QImage.Format_RGB32)
                colours={None:(45,69,94),'Frame / guards':(150,153,159),'Canopy':(235,143,57),'AIO':(78,150,90),'Battery':(155,99,174),'Propeller sweep':(42,205,225)}
                for y,row in enumerate(r['pixels']):
                    for x,role in enumerate(row):im.setPixelColor(x,y,QtGui.QColor(*colours.get(role,(95,100,110) if role and role.startswith('Motor ') else (155,99,174))))
                self.image.display(im);self.rendered=True
                self.status.setText(f"Solid obstruction: {r['solid_pct']:.2f}%  |  Visible propeller sweep: {r['prop_pct']:.2f}%  |  FOV: {r['fov']:g}°  |  {r['aspect']}")
                self.info.setText('\n'.join(f'{k}: {v*100/(w*h):.2f}%' for k,v in sorted(r['roles'].items())) or 'No solid obstructions detected.')
            except Exception as exc:self.invalidate('Cannot render virtual camera view: '+str(exc))
            finally:QtWidgets.QApplication.restoreOverrideCursor()
    return Workspace()

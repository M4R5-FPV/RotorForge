"""Independent Qt editor; metric storage, fast 2D preview, exact build on demand."""
import math
from pathlib import Path
import FreeCAD as App
import FreeCADGui as Gui
try:
    from PySide import QtCore,QtGui,QtWidgets
except ImportError:
    try:from PySide2 import QtCore,QtGui,QtWidgets
    except ImportError:from PySide6 import QtCore,QtGui,QtWidgets
from ..display_units import LengthDisplaySpinBox,preferred_inches,save_preference,length
from ..paths import icon_path
from . import parameters as model
from . import document as doc
from .geometry import FrameCache
from . import fpv_profiles as fpv
from .mass_properties import printed_geometry, equipped_mass_properties
from .tooltips import FIELD_TIPS, LINK_TIPS, ACTION_TIPS, set_field_tip
from . import finishes

# field, label, min/max/step or enum values. Dimensions use internal millimetres.
PAGES=[('Layout','category-frame.svg',[
 ('front_spacing','Front motor spacing',20,200,.5),('rear_spacing','Rear motor spacing',20,200,.5),('length','Front / rear row spacing',20,200,.5),('front_shift','Front row X offset',-60,60,.5),('rear_shift','Rear row X offset',-60,60,.5),('prop','Propeller diameter',25,88.9,.1),('prop_z','Design propeller plane Z',.5,50,.1),('structure_profile','Structural profile',model.PROFILES),('smooth_struts','Smooth curved strut surfaces',True)]),
 ('Guards','toolbar-new-whoop.svg',[
 ('clearance','Radial propeller clearance',.2,5,.1),('wall','Guard wall thickness',.3,5,.1),('guard_height','Guard height',2,45,.5),('guard_wall_tilt','Duct wall inclination (°)',-20,20,.5),('guard_z','Guard base datum Z',-20,0,.1),('guard_lift','Guard lift (optional)',0,20,.1),('inlet_flare','Upper opening radial flare',-3,8,.1),('outlet_flare','Lower opening radial flare',-3,8,.1),('upper_rim_extra','Upper rim extra thickness',0,4,.1),('upper_rim_height','Upper reinforced rim height',0,10,.1),('top_lip_enabled','Enable top duct lip',True),('top_lip_extension','Outward radial extension',.1,5,.1),('top_lip_thickness','Lip thickness',.1,10,.1),('top_lip_taper','Underside taper height',.1,15,.1),('lower_rim_extra','Lower rim extra thickness',0,4,.1),('lower_rim_height','Lower reinforced rim height',0,10,.1),('aio_guard_relief','Local AIO guard clearance relief',True),('aio_guard_clearance_xy','Horizontal AIO safety clearance',0,3,.05),('aio_guard_clearance_z','Vertical AIO safety clearance',0,3,.05)]),
 ('Motors','category-arms.svg',[
 ('motor_mount','Mounting hole arrangement',('3-hole','4-hole','No holes')),('motor_pad_shape','Motor pad shape',model.PAD_SHAPES),('motor_pad_d','Motor pad bounding diameter',3,45,.1),('motor_pad_h','Motor pad thickness',.4,10,.1),('motor_pad_z','Motor platform base Z (negative = lower)',-40,20,.1),('motor_pattern','Bolt-circle diameter / square pitch',1,30,.1),('motor_hole','Screw hole diameter',.5,5,.1),('motor_hole_layout','Hole pattern orientation',('Mirrored','Global')),('motor_rotation','Motor orientation trim (°)',-180,180,1),('motor_bore_shape','Central bore shape',model.BORE_SHAPES),('motor_bore','Central motor clearance bore',0,20,.1),('motor_screw_protection','Motor screw protection',True),('motor_head_d','Motor screw head clearance diameter',.5,10,.1),('motor_foot_wall','Screw protection wall',.2,5,.1),('motor_foot_h','Screw protection depth',.1,5,.1),('support_attachment','Duct attachment',model.SUPPORT_ATTACHMENTS),('support_outer_height','Outer reinforcement height (0 = full duct)',0,45,.1),('support_outer_depth','Outer reinforcement depth',.3,5,.1),('support_pattern','Support pattern',model.SUPPORT_PATTERNS),('support_pair_rotation','Angled pairs rotation (°)',-180,180,1),('support_pair_count','Support pairs per motor',1,4,1),('support_pair_root_angle','Pair root half-angle (°)',10,50,1),('support_pair_duct_angle','Pair duct half-angle (°)',10,50,1),('support_pair_fillet','Pair root fillet radius',0,3,.1),('support_count','Supports per motor',1,8,1),('support_layout','Support orientation',('Mirrored inward','Global')),('support_rotation','Support arrangement rotation (°)',-180,180,1),('support_taper','Taper motor supports',True),('support_width','Support width',.3,10,.1),('support_tip_width','Support width at guard',.3,10,.1),('support_h','Support thickness',.3,45,.1),('support_end_h','Support height at guard',.3,45,.1),('support_attach_z','Support joint Z / underside overlap',0,30,.1),('support_sweep','Support sweep / curvature',-30,30,.5),('support_junctions','Widen motor support junctions',True),('support_ribs','Add motor support reinforcement ribs',True),('rib_width','Reinforcement rib width',0,6,.1),('rib_h','Reinforcement rib height',0,45,.1)]),
 ('Structure','category-structure.svg',[
 ('bridge_width','Default structural link width',.3,12,.1),('bridge_h','Default structural link height',.3,45,.1),('bridge_attach_z','Motor-link joint Z / underside overlap',0,30,.1),('vertical_curve','Vertical curvature (0–1)',0,1,.05),('junction_extra','Extra junction width',0,5,.1),('junction_length','Junction blend length',0,20,.1)]+[spec for k,label in model.INFILL_FIELDS for spec in ((k,label,True),(k+'_style','Reinforcement style',model.INFILL_STYLES))]+[('fill_h','Solid fill height',.2,45,.1),('fill_cross_width','Crossed strut width',.3,12,.1),('fill_cross_h','Crossed strut height / height above fill',.2,45,.1),('fill_z','Reinforcement base Z',-45,45,.1)]+[(k,label+' bridge tie',True) for k,label,_,_ in model.BRIDGE_TIE_FIELDS]+[('tie_width','Tie width',.3,12,.1),('tie_height','Tie height',.2,45,.1),('tie_flare','Extra junction width',0,5,.1)]),
 ('Electronics','category-hardware.svg',[
 ('aio_profile','AIO reference profile',tuple(fpv.AIOS)),('aio_pitch_x','Mounting pitch X',5,50,.1),('aio_pitch_y','Mounting pitch Y',5,50,.1),('aio_rotation','Board rotation (°)',-180,180,1),('aio_x','Board X offset',-45,45,.5),('aio_y','Board Y offset',-45,45,.5),('aio_w','Board envelope width',5,65,.1),('aio_l','Board envelope length',5,65,.1),('aio_h','Board envelope height',.5,20,.1),('aio_platform_width','Platform width per side',.1,8,.1),('aio_platform_height','Platform height',.1,30,.1),('post_d','Mounting post diameter',1,12,.1),('post_h','Mounting post height',.5,30,.1),('post_hole','Shared mounting clearance diameter',.5,5,.1),('aio_fastening','AIO / canopy screw direction',model.AIO_FASTENING),('aio_nut_af','Top nut across flats (0 = automatic)',0,12,.1),('aio_nut_h','Top nut height (0 = automatic)',0,8,.1),('aio_thread_extra','Thread protrusion above nut',0,5,.1),('post_pilot_d','Plastic screw pilot diameter',.3,4,.05),('post_top_depth','Top screw engagement',.5,29,.1),('post_bottom_depth','Holder screw engagement',.5,29,.1)]+[(k,'AIO board attachment — '+name,True) for k,name in model.AIO_MOUNT_FIELDS]+[(k,name+' platform',False) for k,name in model.AIO_PLATFORM_FIELDS]),
 ('Battery','category-battery.svg',[
 ('battery_enabled','Battery holder',True),('battery_mount','Holder construction',model.BATTERY_MOUNTS),('battery_align_motor_pads','Align holder floor with motor pads',True),('battery_holder_style','Holder style',model.BATTERY_HOLDER_STYLES),('battery_ladder_spacing','Ladder end-band spacing',1,100,.5),('battery_ladder_band','Ladder end-band width',.5,20,.1),('battery_ladder_middle','Middle floor rung',True),('battery_ladder_rung','Middle rung width',.5,20,.1),('battery_open_spacing','Outer strap centre spacing',1,100,.5),('battery_open_width','Retaining strap width',.5,20,.1),('battery_open_count','Retaining straps',2,5,1),('battery_frame_spacing','Ladder outer rung spacing',1,100,.5),('battery_frame_rung','Floor rung width',.5,20,.1),('battery_suspended_lower_h','Lower crossbar height (0 = wall)',0,10,.1),('battery_frame_count','Bottom rungs (2 = ends only)',2,5,1),('battery_frame_top_count','Top crossbars',0,5,1),('battery_frame_top_width','Top crossbar width',.5,20,.1),('battery_suspended_upper_h','Upper crossbar height',.3,10,.1),('battery_suspended_upper_offset','Upper crossbar outward offset',0,50,.1),('battery_frame_lip','Side rail lip height',0,10,.1),('battery_suspended_inset','Lower step inset',0,50,.1),('battery_suspended_rail_h','Side rail height',.3,10,.1),('battery_frame_corner_z','Corner duct attachment height',0,45,.1),('battery_frame_corner_h','Corner duct-end thickness',.5,12,.1),('battery_frame_anchor_width','Additional strut width',.5,8,.1),('battery_frame_anchor_z','Additional duct attachment height',0,45,.1),('battery_frame_anchor_height','Additional duct-end thickness',.5,12,.1),('battery_frame_anchor_count','Attachments per duct',1,3,1),('battery_frame_anchor_angle_1','Attachment 1 angle offset',-45,60,1),('battery_frame_anchor_angle_2','Attachment 2 angle offset',-45,60,1),('battery_frame_anchor_angle_3','Attachment 3 angle offset',-45,60,1),('battery_frame_aio_left','Optional left AIO connection',False),('battery_frame_aio_front','Optional front AIO connection',False),('battery_frame_aio_right','Optional right AIO connection',False),('battery_frame_aio_rear','Optional rear AIO connection',False),('battery_auto_route','Route low braces around battery',True),('battery_w','Battery width',3,65,.1),('battery_l','Battery length',8,160,.5),('battery_h','Battery height',1,50,.1),('battery_clearance','Fit clearance per side',0,3,.05),('battery_wall','Holder wall thickness',.3,5,.1),('battery_band','Band width',.5,20,.1),('battery_spacing','Band centre spacing',1,100,.5),('battery_y','Longitudinal battery offset',-50,50,.5),('battery_mount_width','AIO mounting tab diameter',2,12,.1),('battery_tab_h','Mounting web thickness',.5,5,.1),('battery_head_gap','Screw head clearance below web',0,8,.1),('battery_tool_d','Screwdriver access diameter',.8,10,.1),('battery_side_reinforcement','Side reinforcement',model.BATTERY_REINFORCEMENT_STYLES),('battery_bottom_reinforcement','Bottom reinforcement',model.BATTERY_REINFORCEMENT_STYLES),('battery_side_extra','Side reinforcement thickness',.3,5,.1),('battery_bottom_extra','Bottom reinforcement thickness',.3,5,.1),('battery_cross_width','Crossed strut width',.3,10,.1),('battery_web_extra','Extra mounting web width',0,5,.1)]),
 ('Finishing','category-finishing.svg',[
 ('material','Print material',tuple(model.MATERIALS)),('density','Material density (g/cm³)',.5,2.5,.01),('nozzle','Nozzle diameter',.1,1.2,.05),('extrusion','Extrusion width',.1,1.5,.05),('target_mass','Target total printed mass (g)',.5,150,.5),('colour','Frame colour',tuple(doc.COLOURS)),('holder_colour','Separate battery holder colour',model.HOLDER_CHOICES),('motor_colour','Motor bell colour',model.MOTOR_CHOICES),('prop_colour','Propeller colour',model.PROP_CHOICES),('antenna_tip_colour','VTX antenna tip finish',model.ANTENNA_CHOICES),('references','Show component references',True)])]
# Subsections are created from the existing independent field definitions.
PAGES.insert(-1,('FPV','category-fpv.svg',[
 ('canopy_style','Canopy style',model.CANOPY_STYLES),('camera_profile','Camera reference profile',tuple(fpv.CAMERAS)),('camera_w','Camera body width',5,50,.1),('camera_h','Camera body height',5,50,.1),('camera_d','Camera body depth',1,50,.1),('camera_lens_d','Lens barrel diameter',2,45,.1),('camera_lens_l','Lens barrel projection',1,30,.1),('camera_tilt','Camera tilt (°)',0,65,1),('camera_x','Camera X offset',-45,45,.5),('camera_y','Camera Y offset',-45,45,.5),('camera_z','Camera centre above board',.5,50,.1),('canopy_gap','Integrated mounting spacer height',.1,10,.1),('canopy_wall','Canopy wall thickness',.3,5,.1),('canopy_strip_h','Minimum shell thickness',.35,5,.05),('canopy_vent_scale','Opening scale (0–1)',0,1,.05),('canopy_cradle_h','Cradle tab thickness',.6,3,.05),('canopy_cradle_wall','Cradle wall thickness',.6,3,.05),('canopy_cradle_clearance','Cradle side clearance',.05,.6,.01),('canopy_tab_d','Mounting tab diameter',1,15,.1),('canopy_tab_h','Mounting tab thickness',.4,8,.1),('canopy_fit','Camera body fit clearance',0,2,.05),('canopy_hood_extra','Crown height allowance',0,20,.1),('canopy_colour','Canopy colour',tuple(doc.COLOURS)),('canopy_antenna','Rear VTX antenna hole',False),
 ('camera_mount','Cradle mounting',model.CAMERA_MOUNTS),
 ('camera_support_width','Screw support width',0,12,.1),
 ('camera_side_pitch','Hole spacing (0 = single)',0,40,.1),
 ('camera_side_hole','Screw clearance diameter',1,4,.05),
 ('camera_side_y','Hole offset (+ toward lens)',-25,25,.05),
 ('camera_side_z','Hole offset (+ up)',-25,25,.05),
 ('canopy_side_count','Openings per row',0,5,1),
 ('canopy_side_rows','Side rows (including base)',1,3,1),
 ('canopy_rear_count','Rear openings',0,5,1),
 ('canopy_panel_inset','Panel inset',1,3,.1),
 ('canopy_panel_height','Window height',0,25,.1),
 ('canopy_panel_length','Window length at base',0,25,.1),
 ('canopy_side_y','Side offset (+ forward)',-15,15,.1),
 ('canopy_side_z','Side offset (+ up)',-15,15,.1),
 ('canopy_fin_style','Roof fins',model.FIN_OPTIONS),
 ('canopy_fin_height','Fin height',2,10,.25),
 ('canopy_fin_thickness','Front width',.8,2.4,.1),
 ('canopy_fin_setback','Front setback',0,15,.1),
 ('canopy_fin_extension','Rear extension',-3,12,.1),
 ('canopy_fin_rear_width','Rear width per fin',0,8,.1),
 ('canopy_fin_spacing','Rear centre spacing',0,12,.1),
 ('canopy_antenna_angle','Elevation above horizontal (°)',20,35,1),
 ('canopy_antenna_bore','Hole diameter',1,5,.1),
 ('canopy_antenna_height','Centre above cradle underside',5,17.5,.1),
 *[(f'canopy_{zone}_{key}',zone.title()+' '+label,*limits)
   for zone,(lo,hi,wlo,whi) in model.VENT_LIMITS.items()
   for key,label,limits in [('shape','vent shape',(model.SIDE_SHAPES if zone=='side' else model.VENT_SHAPES,)),('length','length',(lo,hi,.1)),('width','width / diameter',(wlo,whi,.1))]]
]))
PAGES[-1][2].extend([(k,label,True) for k,label in model.REFERENCE_FIELDS]+[('detail_fasteners','Detailed shared AIO and motor fasteners',True),('motor_ref_d','Motor bell diameter (0 = mounting pattern)',0,60,.1),('motor_shaft_d','Motor shaft diameter (0 = automatic)',0,10,.1),('motor_bell_h','Motor bell height (0 = automatic)',0,30,.1),('motor_neck_h','Exposed motor neck height (0 = automatic)',0,30,.1),('motor_ref_foot_h','Motor mounting foot height (0 = automatic)',0,30,.1),('motor_total_h','Foot underside to bell top (0 = automatic)',0,90,.1),('motor_shaft_h','Shaft height above bell top (0 = automatic)',0,60,.1),('prop_direction','Propeller rotation',model.PROP_DIRECTIONS),('aio_motor_connection','AIO motor connections',model.AIO_CONNECTIONS),('prop_blades','Propeller blade count',2,5,1),('prop_hub_h','Propeller hub height',.1,12,.1),('battery_cells','Battery cell count',1,8,1)])
PAGES[-1][2].extend([
 ('mass_motor','Motor weight (each)',0,500,.05),('mass_prop','Propeller weight (each)',0,500,.01),
 ('mass_aio','AIO weight (including integrated electronics)',0,500,.1),
 ('mass_camera','Camera weight',0,500,.05),('mass_vtx','Separate VTX weight (0 if integrated)',0,500,.05),
 ('mass_battery','Battery weight',0,500,.1),('mass_motor_screw','Motor screw weight (each)',0,500,.01),
 ('mass_aio_fastener','AIO screw / nut / grommet set (each)',0,500,.01),
 ('mass_canopy_fastener','Canopy / holder-only screw and nut (each)',0,500,.01),
 ('mass_top_aio','Top AIO screw / grommet (each)',0,500,.01),('mass_top_canopy','Top canopy-only screw (each)',0,500,.01),('mass_holder_screw','Separate holder screw (each)',0,500,.01),
 ('mass_camera_screw','Camera screw weight (each)',0,500,.01),
 ('mass_other','Other equipment / wiring / antenna',0,500,.05)])
GROUPS={
 'Layout':[('Motor layout', 'category-frame.svg',('front_spacing','rear_spacing','length','front_shift','rear_shift','prop','prop_z')),('Construction','category-arms.svg',('structure_profile','smooth_struts'))],
 'Guards':[('Dimensions','toolbar-new-whoop.svg',('clearance','wall','guard_height','guard_wall_tilt','guard_z','guard_lift')),('Profile and clearance','category-arms.svg',('inlet_flare','upper_rim_extra','upper_rim_height','outlet_flare','lower_rim_extra','lower_rim_height','aio_guard_relief','aio_guard_clearance_xy','aio_guard_clearance_z')),('Top duct lip','category-arms.svg',('top_lip_enabled','top_lip_extension','top_lip_thickness','top_lip_taper'))],
 'Motors':[('Motor mounting','category-arms.svg',('motor_mount','motor_pad_shape','motor_pad_d','motor_pad_h','motor_pad_z','motor_pattern','motor_hole','motor_hole_layout','motor_rotation','motor_bore_shape','motor_bore')),('Supports','category-frame.svg',('support_attachment','support_outer_height','support_outer_depth','support_pattern','support_pair_rotation','support_pair_count','support_pair_root_angle','support_pair_duct_angle','support_pair_fillet','support_count','support_layout','support_rotation','support_taper','support_width','support_tip_width','support_h','support_end_h','support_attach_z','support_sweep')),('Individual struts','category-structure.svg',()),('Reinforcement','category-tpu.svg',('support_junctions','support_ribs','rib_width','rib_h')),('Motor protection','category-hardware.svg',('motor_screw_protection','motor_head_d','motor_foot_wall','motor_foot_h'))],
 'Structure':[('Link defaults','category-arms.svg',('bridge_width','bridge_h','bridge_attach_z','vertical_curve','junction_extra','junction_length')),('Connections','category-frame.svg',()),('Gap reinforcement','category-tpu.svg',tuple(key for k,_ in model.INFILL_FIELDS for key in (k,k+'_style'))+('fill_h','fill_cross_width','fill_cross_h','fill_z')),('Post-to-bridge ties','category-structure.svg',tuple(k for k,_,_,_ in model.BRIDGE_TIE_FIELDS)+('tie_width','tie_height','tie_flare'))],
 'Electronics':[('AIO board','category-hardware.svg',('aio_profile','aio_pitch_x','aio_pitch_y','aio_rotation','aio_x','aio_y','aio_w','aio_l','aio_h')),('Mounting','toolbar-hardware-references.png',('aio_fastening','post_d','post_h','post_hole','aio_nut_af','aio_nut_h','aio_thread_extra','post_pilot_d','post_top_depth','post_bottom_depth')+tuple(k for k,_ in model.AIO_MOUNT_FIELDS)),('Mounting platforms','toolbar-hardware-references.png',tuple(k for k,_ in model.AIO_PLATFORM_FIELDS)+('aio_platform_width','aio_platform_height'))],
 'Battery':[('Battery and fit','category-battery.svg',('battery_enabled','battery_w','battery_l','battery_h','battery_clearance','battery_y')),('Holder','category-tpu.svg',('battery_mount','battery_holder_style','battery_align_motor_pads','battery_auto_route','battery_wall','battery_suspended_rail_h','battery_band','battery_spacing','battery_ladder_spacing','battery_ladder_band','battery_ladder_middle','battery_ladder_rung','battery_open_spacing','battery_open_width','battery_open_count','battery_frame_spacing','battery_frame_rung','battery_suspended_lower_h','battery_frame_count','battery_frame_top_count','battery_frame_top_width','battery_suspended_upper_h','battery_suspended_upper_offset','battery_frame_lip','battery_suspended_inset','battery_frame_corner_z','battery_frame_corner_h','battery_frame_anchor_width','battery_frame_anchor_z','battery_frame_anchor_height','battery_frame_anchor_count','battery_frame_anchor_angle_1','battery_frame_anchor_angle_2','battery_frame_anchor_angle_3','battery_frame_aio_left','battery_frame_aio_front','battery_frame_aio_right','battery_frame_aio_rear','battery_mount_width','battery_tab_h','battery_head_gap','battery_tool_d')),('Reinforcement','category-tpu.svg',('battery_side_reinforcement','battery_bottom_reinforcement','battery_side_extra','battery_bottom_extra','battery_cross_width','battery_web_extra'))],
 'FPV':[('Camera','category-fpv.svg',('canopy_style','camera_profile','camera_w','camera_h','camera_d','camera_lens_d','camera_lens_l','camera_tilt','camera_x','camera_y','camera_z','camera_mount','camera_side_hole','camera_side_y','camera_side_z','camera_side_pitch','camera_support_width')),
 ('Canopy','category-tpu.svg',('canopy_gap','canopy_wall','canopy_strip_h','canopy_cradle_h','canopy_cradle_wall','canopy_cradle_clearance','canopy_tab_d','canopy_tab_h','canopy_fit','canopy_hood_extra','canopy_colour')),
 ('Vents','category-tpu.svg',('canopy_vent_scale','canopy_side_shape','canopy_side_count','canopy_side_rows','canopy_panel_inset','canopy_panel_height','canopy_panel_length','canopy_side_length','canopy_side_width','canopy_side_y','canopy_side_z','canopy_rear_shape','canopy_rear_count','canopy_rear_length','canopy_rear_width')),
 ('Attachments','category-tpu.svg',('canopy_fin_style','canopy_fin_height','canopy_fin_thickness','canopy_fin_setback','canopy_fin_extension','canopy_fin_rear_width','canopy_fin_spacing')),
 ('VTX antenna','category-fpv.svg',('canopy_antenna','canopy_antenna_bore','canopy_antenna_height','canopy_antenna_angle')),('Virtual camera view','category-fpv.svg',())],
 'Finishing':[('Weight / AUW','category-finishing.svg',model.MASS_FIELDS),('Manufacturing','category-finishing.svg',('material','density','nozzle','extrusion','target_mass')),('Appearance','category-frame.svg',('colour','holder_colour','motor_colour','prop_colour','antenna_tip_colour','references')),('Detailed references','toolbar-hardware-references.png',tuple(k for k,_ in model.REFERENCE_FIELDS)+('detail_fasteners','motor_ref_d','motor_shaft_d','motor_bell_h','motor_neck_h','motor_ref_foot_h','motor_total_h','motor_shaft_h','prop_direction','aio_motor_connection','prop_blades','prop_hub_h','battery_cells'))]}
NON_LENGTH={'canopy_side_count','canopy_side_rows','canopy_rear_count','support_pair_count','support_pair_rotation','support_pair_root_angle','support_pair_duct_angle','canopy_antenna_position','canopy_antenna_slot','canopy_antenna_angle','canopy_vent_scale','vertical_curve','motor_rotation','support_count','support_rotation','aio_rotation','density','target_mass','camera_tilt','prop_blades','battery_cells','battery_open_count','battery_frame_count','battery_frame_top_count','battery_frame_anchor_count','battery_frame_anchor_angle_1','battery_frame_anchor_angle_2','battery_frame_anchor_angle_3'} | set(model.MASS_FIELDS)


def _exec(dialog):return dialog.exec() if hasattr(dialog,'exec') else dialog.exec_()
def _label(text):
    w=QtWidgets.QLabel(text);w.setWordWrap(True);return w

class ZoomView(QtWidgets.QGraphicsView):
    """Keep the chosen viewport across edits; reset only on Fit or view change."""
    def __init__(self):
        super().__init__();self._fitted=False;self._manual=False;self._content=None;self._drag=None
        self.setTransformationAnchor(QtWidgets.QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QtWidgets.QGraphicsView.AnchorViewCenter)
        self.setDragMode(QtWidgets.QGraphicsView.NoDrag)
        self.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff);self.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
    def reset_view(self):
        self._manual=False
        if self.scene() is not None and self._content is not None and not self._content.isEmpty():self.fitInView(self._content,QtCore.Qt.KeepAspectRatio);self._fitted=True
    def finish_draw(self,rect):
        centre=self.mapToScene(self.viewport().rect().center());self._content=rect
        margin=max(100.,rect.width()*4,rect.height()*4);self.scene().setSceneRect(rect.adjusted(-margin,-margin,margin,margin))
        if not self._manual or not self._fitted:self.reset_view()
        else:self.centerOn(centre)
    def wheelEvent(self,event):
        factor=1.2**(event.angleDelta().y()/120.0)
        scale=self.transform().m11()
        if .1<scale*factor<300:self.scale(factor,factor);self._manual=True
        event.accept()
    def mousePressEvent(self,event):
        if event.button() in (QtCore.Qt.LeftButton,QtCore.Qt.MiddleButton):
            self._manual=True;self._drag=event.pos();self.setCursor(QtCore.Qt.ClosedHandCursor);event.accept();return
        super().mousePressEvent(event)
    def mouseMoveEvent(self,event):
        if self._drag is not None:
            delta=event.pos()-self._drag;self._drag=event.pos();self.horizontalScrollBar().setValue(self.horizontalScrollBar().value()-delta.x());self.verticalScrollBar().setValue(self.verticalScrollBar().value()-delta.y());event.accept();return
        super().mouseMoveEvent(event)
    def mouseReleaseEvent(self,event):
        if self._drag is not None:self._drag=None;self.unsetCursor();event.accept();return
        super().mouseReleaseEvent(event)
    def mouseDoubleClickEvent(self,event):self.reset_view();event.accept()
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if not self._manual:self.reset_view()

class Preview(ZoomView):
    def __init__(self):
        super().__init__();self.scene_=QtWidgets.QGraphicsScene(self);self.scene_.setItemIndexMethod(QtWidgets.QGraphicsScene.NoIndex);self.setScene(self.scene_);self.setMinimumSize(280,220);self.mode="Overall"
        self.setRenderHint(QtGui.QPainter.Antialiasing);self.setBackgroundBrush(QtGui.QColor('#ffffff'))
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if not self._manual:self.reset_view()
    def mousePressEvent(self,event):
        if getattr(self,'pick_callback',None) and event.button()==QtCore.Qt.LeftButton:
            point=self.mapToScene(event.pos());self.pick_callback(point.x(),-point.y());event.accept();return
        super().mousePressEvent(event)
    def draw(self,p,selected=()):
        s=self.scene_;s.clear();ms=model.motors(p);ps=model.posts(p)
        color=doc.COLOURS.get(p.colour,doc.COLOURS['Magenta']);c=QtGui.QColor.fromRgbF(*color)
        pen=QtGui.QPen(c.darker(150) if c.lightness()>200 else c);pen.setWidthF(.15);brush=QtGui.QBrush(c)
        def ellipse(x,y,r,pen,brush):return s.addEllipse(x-r,-y-r,2*r,2*r,pen,brush)
        def poly(pts,pen,brush):return s.addPolygon(QtGui.QPolygonF([QtCore.QPointF(x,-y) for x,y in pts]),pen,brush)
        ir=model.inner_radius(p)
        mode=self.mode
        overall=mode in ('Overall','FastOverall')
        def want(name):return overall or mode==name
        self._selection_items=[]
        if want('Guards'):
            for x,y in ms.values():
                # Project the real wall silhouette, including the narrowest bore.
                # With inclination enabled, show the stationary lower rim separately.
                profile=model.guard_profile(p)
                ellipse(x,y,max(ro for _,_,ro in profile),pen,brush)
                ellipse(x,y,min(ri for _,ri,_ in profile) if p.guard_wall_tilt else ir,QtGui.QPen(QtCore.Qt.NoPen),QtGui.QBrush(QtGui.QColor('#ffffff')))
                if p.guard_wall_tilt and mode=='Guards':
                    datum=QtGui.QPen(QtGui.QColor('#66788a'));datum.setWidthF(.12);datum.setStyle(QtCore.Qt.DashLine)
                    for radius in profile[0][1:]:ellipse(x,y,radius,datum,QtGui.QBrush(QtCore.Qt.NoBrush))
        if want('Battery'):
            if p.battery_enabled:
                try:
                    # Distinguish the removable holder from the fused frame.
                    integrated=model.integrated_battery_holder(p)
                    holder=QtGui.QColor.fromRgbF(*finishes.printed_finish(p,'WhoopBatteryHolder')[0]) if p.holder_colour!='Match frame' else QtGui.QColor('#c9a46c')
                    hp=QtGui.QPen(c if integrated else holder.darker(150) if holder.lightness()>200 else holder);hp.setWidthF(.2);hp.setStyle(QtCore.Qt.SolidLine if integrated else QtCore.Qt.DashLine)
                    holder.setAlpha(45)
                    hb=QtGui.QBrush(c if integrated else holder)
                    for a,b,width in model.battery_web(p):
                        poly(model.beam_polygon(a,b,width,width),hp,hb)
                    for pts in model.battery_reinforcement_footprints(p):poly(pts,hp,hb)
                    for x,y in model.battery_mounts(p).values():ellipse(x,y,p.battery_mount_width/2,hp,hb)
                    for pts in model.battery_band_footprints(p):poly(pts,hp,hb)
                    if model.duct_ladder_holder(p):
                        for key,a,b,z,h,slot in model.frame_ladder_anchors(p):
                            for pts in model.frame_ladder_ramp_footprints(p,key,a,b,z,h,slot):poly(pts,hp,hb)
                except (ValueError,TypeError,KeyError,OverflowError):pass
        specs=[];n=4*model.supports_per_motor(p)
        if model.aio_platform_posts(p) and (want('Electronics') or want('Structure')):
            try:
                for (x,y),paths in model.aio_platform_outlines(p).values():
                    radius=p.post_d/2+p.aio_platform_width
                    path=QtGui.QPainterPath()
                    path.addEllipse(QtCore.QPointF(x,-y),radius,radius)
                    for pts in paths:path=path.united(self.exterior_link_path(p,pts))
                    for mx,my in ms.values():
                        cut=QtGui.QPainterPath()
                        bore=min(ri for _,ri,_ in model.guard_profile(p))
                        cut.addEllipse(QtCore.QPointF(mx,-my),bore,bore)
                        path=path.subtracted(cut)
                    s.addPath(path,pen,QtGui.QBrush(c.lighter(125)))
            except (ValueError,TypeError,KeyError,OverflowError):pass
        if want('Structure') or want('Motors'):
            try:specs=list(model.beam_specs(p))
            except (ValueError,TypeError,KeyError,OverflowError):pass
        if want('Structure'):
            try:
                for idx,(beam,z1,z2,h2) in enumerate(specs[n:]):
                    pts=model.beam_polygon(*beam[:5]) if mode=='FastOverall' else model.beam_outline(p,beam,z1,z2,h2)
                    if model.exterior_duct_link(p.links[idx]):
                        s.addPath(self.exterior_link_path(p,pts),pen,brush)
                    else:poly(pts,pen,brush)
            except (ValueError,TypeError,KeyError,OverflowError):pass
            try:
                for _,_,sections in model.bridge_tie_specs(p):
                    s.addPath(self.exterior_link_path(p,model.bridge_tie_outline(sections)),pen,brush)
            except (ValueError,TypeError,KeyError,OverflowError):pass
            # Approximate top projection, clipped against each guard opening.
            try:
                for _,layers in model.infill_layers(p):
                    for pts,z,h in layers:
                        if len(pts)<3:continue
                        path=QtGui.QPainterPath();path.addPolygon(QtGui.QPolygonF([QtCore.QPointF(x,-y) for x,y in pts]));path.closeSubpath()
                        radii=[ir]+[ri for zz,ri,_ in model.guard_profile(p) if z<=zz<=z+h]
                        for zz in (z,z+h):
                            if model.guard_bottom(p)<=zz<=model.guard_bottom(p)+p.guard_height:radii.append(model.guard_radii_at(p,zz)[0])
                        radius=max(radii)+.015
                        for mx,my in ms.values():
                            cut=QtGui.QPainterPath();cut.addEllipse(QtCore.QPointF(mx,-my),radius,radius);path=path.subtracted(cut)
                        s.addPath(path,pen,QtGui.QBrush(c.lighter(120)))
            except (ValueError,TypeError,KeyError,OverflowError):pass
        if want('Motors'):
            try:
                for i,(beam,z1,z2,h2) in enumerate(specs[:n]):
                    q=model.support_context(p,i)
                    chosen=mode=='Motors' and i==getattr(self,'strut_index',-1)
                    sp=QtGui.QPen(QtGui.QColor('#c2761b')) if chosen else pen
                    if chosen:sp.setWidthF(.35)
                    sb=QtGui.QBrush(QtGui.QColor('#f6c663')) if chosen else brush
                    if model.outer_support(q):
                        sections=model.outer_support_sections(q,beam)
                        for first,second in zip(sections,sections[1:]):
                            poly(model.convex_hull([pt[:2] for sec in (first,second) for pt in sec]),QtGui.QPen(QtCore.Qt.NoPen),sb)
                        for arc,tail in model.outer_root_fillets(q,beam):poly(arc+tail,QtGui.QPen(QtCore.Qt.NoPen),sb)
                    else:
                        poly(model.beam_polygon(*beam[:5]) if mode=='FastOverall' and not model.straight_support(q) else model.beam_outline(q,beam,z1,z2,h2),sp,sb)
                        if model.paired_support(q) and not model.straight_support(q):
                            for arc,tail in model.outer_root_fillets(q,beam):poly(arc+tail,QtGui.QPen(QtCore.Qt.NoPen),sb)
                    if mode=='Motors':
                        a,b=beam[:2];x=.35*a[0]+.65*b[0];y=.35*a[1]+.65*b[1]
                        item=s.addSimpleText(str(i%model.supports_per_motor(p)+1));item.setBrush(QtGui.QBrush(QtGui.QColor('#212121')));item.setScale(.22);item.setPos(x-item.boundingRect().width()*.11,-y-item.boundingRect().height()*.11);item.setZValue(12)
            except (NameError,ValueError,TypeError,KeyError,OverflowError):pass
            for motor,(x,y) in ms.items():
                if p.motor_screw_protection:
                    for dx,dy in model.holes(p,motor):ellipse(x+dx,y+dy,p.motor_head_d/2+p.motor_foot_wall,pen,brush)
                if p.motor_pad_shape=='Round':ellipse(x,y,p.motor_pad_d/2,pen,brush)
                else:poly([(x+u,y+v) for u,v in model.pad_outline(p,motor)],pen,brush)
                cutout=QtGui.QBrush(QtGui.QColor('#ffffff'))
                if model.lobed_bore(p):
                    poly([(x+u,y+v) for u,v in model.bore_outline(p,motor)],QtGui.QPen(QtCore.Qt.NoPen),cutout)
                elif p.motor_bore>0:ellipse(x,y,p.motor_bore/2,QtGui.QPen(QtCore.Qt.NoPen),cutout)
                for dx,dy in model.holes(p,motor):ellipse(x+dx,y+dy,p.motor_hole/2,QtGui.QPen(QtCore.Qt.NoPen),cutout)
                if p.references and p.motor_mount!='No holes' and p.motor_hole_layout=='Mirrored':
                    ux,uy=model.motor_exit_direction(p,motor)
                    r=p.motor_pad_d/2+.25;end=r+2.0
                    cp=QtGui.QPen(QtGui.QColor('#e8c479'));cp.setWidthF(.35)
                    s.addLine(x+r*ux,-(y+r*uy),x+end*ux,-(y+end*uy),cp)
        if want('Electronics'):
            for x,y in ps.values():
                ellipse(x,y,p.post_d/2,pen,brush);ellipse(x,y,(p.post_pilot_d if model.top_fastening(p) else p.post_hole)/2,QtGui.QPen(QtCore.Qt.NoPen),QtGui.QBrush(QtGui.QColor('#ffffff')))
        if overall:
            if p.references and mode!='FastOverall':
                pp=QtGui.QPen(QtGui.QColor('#829eb2'));pp.setWidthF(.18);pp.setStyle(QtCore.Qt.DashLine)
                prop_rgb,prop_trans=finishes.prop_finish(p)
                pc=QtGui.QColor(66,145,174,90) if p.prop_colour==finishes.ORIGINAL else QtGui.QColor.fromRgbF(*prop_rgb)
                if p.prop_colour!=finishes.ORIGINAL:pc.setAlpha(max(30,round(180*(1-prop_trans/100))))
                mc=QtGui.QColor(100,110,120,110) if p.motor_colour==finishes.ORIGINAL else QtGui.QColor.fromRgbF(*finishes.motor_finish(p))
                mc.setAlpha(110)
                for name,(x,y) in ms.items():
                    ellipse(x,y,p.prop/2,pp,QtGui.QBrush(QtCore.Qt.NoBrush))
                    if p.detail_props:
                        from .references import blades
                        for outline in blades(p,x,y,name):poly(outline,pp,QtGui.QBrush(pc))
                    if p.detail_motors:ellipse(x,y,model.motor_reference_dimensions(p)[0]/2,pp,QtGui.QBrush(mc))
                if p.battery_enabled:
                    bp=QtGui.QPen(QtGui.QColor('#b7a279'));bp.setWidthF(.25);bp.setStyle(QtCore.Qt.DashLine)
                    s.addRect(-p.battery_w/2,-p.battery_y-p.battery_l/2,p.battery_w,p.battery_l,bp,QtGui.QBrush(QtCore.Qt.NoBrush))
                clash=bool(model.guard_aio_clearances(p)) and not (p.aio_guard_relief and model.guard_relief_possible(p))
                ap=QtGui.QPen(QtGui.QColor('#e8b65e' if clash else '#81c7a2'));ap.setWidthF(.35 if clash else .2)
                poly(model.board_corners(p),ap,QtGui.QBrush(QtGui.QColor(41,125,83,100)))
                if p.detail_aio:
                    from .references import aio_motor_groups,board_rect
                    gold=QtGui.QPen(QtGui.QColor('#c7a359'));gold.setWidthF(.12)
                    for name,cx,cy,nx,ny in aio_motor_groups(p):
                        for j in (-1,0,1):
                            a,b=(.07*p.aio_w,.045*p.aio_l) if nx else (.045*p.aio_w,.07*p.aio_l)
                            px=cx-ny*j*p.aio_w*.065;py=cy+nx*j*p.aio_l*.065
                            outline=board_rect(p,px-a/2,py-b/2,a,b)
                            if model.clip_aio_outline(p,outline)==outline:poly(outline,gold,QtGui.QBrush(QtGui.QColor('#b58d43')))
                for x,y in model.aio_posts(p).values():ellipse(x,y,p.post_hole/2,ap,QtGui.QBrush(QtCore.Qt.NoBrush))
        if want('Canopy'):
            if p.canopy_style!='None':
                from . import canopy as cmod
                try:radius,yr,paths=cmod.layout(p)
                except ValueError:radius,yr,paths=0.,0.,[]
                cc=QtGui.QColor.fromRgbF(*doc.COLOURS.get(p.canopy_colour,doc.COLOURS['Black']))
                visible_cc=cc.darker(150) if cc.lightness()>200 else cc
                cp=QtGui.QPen(visible_cc);cp.setWidthF(.22);cp.setJoinStyle(QtCore.Qt.RoundJoin)
                for path in paths:poly([(x,y) for x,y,z in path],cp,QtGui.QBrush(QtCore.Qt.NoBrush))
                if p.canopy_style==model.SPLIT_CANOPY and paths:
                    teal=QtGui.QPen(QtGui.QColor('#008c83'))
                    teal.setWidthF(.22)
                    for path in cmod.teardrop.cradle_paths(p):
                        poly([(x,y) for x,y,z in path],teal,QtGui.QBrush(QtGui.QColor(22,183,165,90)))
                for x,y in cmod.mount_points(p).values():
                    ellipse(x,y,p.canopy_tab_d/2,pen,QtGui.QBrush(cc));ellipse(x,y,p.post_hole/2,pen,QtGui.QBrush(QtCore.Qt.NoBrush))
                if radius>0:
                    ring=[cmod.point(p,radius*math.cos(i*math.tau/36),yr,radius*math.sin(i*math.tau/36)) for i in range(36)]
                    poly([(x,y) for x,y,z in ring],cp,QtGui.QBrush(QtCore.Qt.NoBrush))
                if p.references:
                    pts=[cmod.point(p,x,y,0)[:2] for x,y in ((-p.camera_w/2,-p.camera_d/2),(p.camera_w/2,-p.camera_d/2),(p.camera_w/2,p.camera_d/2),(-p.camera_w/2,p.camera_d/2))]
                    poly(pts,QtGui.QPen(QtGui.QColor('#879ba8')),QtGui.QBrush(QtGui.QColor(110,145,160,110)))
        self.draw_selection(p,selected,fit=False)
        self.finish_draw(s.itemsBoundingRect().adjusted(-3,-3,3,3))

    def exterior_link_path(self,p,pts):
        # Top view: omit the hidden extension that CAD subtracts from
        # the bore. The minimum radius represents its projected opening.
        path=QtGui.QPainterPath();path.addPolygon(QtGui.QPolygonF([QtCore.QPointF(x,-y) for x,y in pts]));path.closeSubpath()
        radius=min(ri for _,ri,_ in model.guard_profile(p))
        for mx,my in model.motors(p).values():
            cut=QtGui.QPainterPath();cut.addEllipse(QtCore.QPointF(mx,-my),radius,radius);path=path.subtracted(cut)
        return path

    def draw_selection(self,p,selected=(),fit=True):
        """Replace only highlighted links; never reconstruct the underlying scene."""
        s=self.scene_
        for item in self._selection_items:s.removeItem(item)
        self._selection_items=[]
        if self.mode in ('Overall','FastOverall','Structure') and selected:
            try:specs=list(model.beam_specs(p))
            except (ValueError,TypeError,KeyError,OverflowError):specs=[]
            n=4*model.supports_per_motor(p)
            hp=QtGui.QPen(QtGui.QColor('#f6c663'));hp.setWidthF(.45)
            for idx in selected:
                if not 0<=idx<len(p.links):continue
                try:
                    row=p.links[idx];a,b=model.anchor(p,row['start']),model.anchor(p,row['end'])
                    pts=model.beam_outline(p,*specs[n+idx])
                    hb=QtGui.QBrush(QtGui.QColor(246,198,99,110))
                    item=(s.addPath(self.exterior_link_path(p,pts),hp,hb) if model.exterior_duct_link(row) else s.addPolygon(QtGui.QPolygonF([QtCore.QPointF(x,-y) for x,y in pts]),hp,hb))
                    item.setZValue(10);self._selection_items.append(item)
                    for x,y in (a,b):
                        item=s.addEllipse(x-.85,-y-.85,1.7,1.7,hp,QtGui.QBrush(QtGui.QColor('#f6c663')))
                        item.setZValue(11);self._selection_items.append(item)
                except Exception:pass
        if fit:
            rect=s.itemsBoundingRect().adjusted(-3,-3,3,3)
            if rect!=self._content:self.finish_draw(rect)


class SidePreview(ZoomView):
    """Fast radial support section, no FreeCAD geometry or scene-node work."""
    def __init__(self):
        super().__init__();self.scene_=QtWidgets.QGraphicsScene(self);self.scene_.setItemIndexMethod(QtWidgets.QGraphicsScene.NoIndex);self.setScene(self.scene_)
        self.setMinimumHeight(220);self.setRenderHint(QtGui.QPainter.Antialiasing);self.setBackgroundBrush(QtGui.QColor('#ffffff'))
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if not self._manual:self.reset_view()
    def draw(self,p):
        s=self.scene_;s.clear();specs=list(model.beam_specs(p));i=min(getattr(self,'strut_index',0),len(model.MOTORS)*model.supports_per_motor(p)-1)
        beam,z1,z2,h2=specs[i];p=model.support_context(p,i);a,b,w1,w2,bend,h,rib=beam
        distance=math.dist(a,b);colour=QtGui.QColor.fromRgbF(*doc.COLOURS.get(p.colour,doc.COLOURS['Magenta']))
        pen=QtGui.QPen(colour.darker(150) if colour.lightness()>200 else colour);pen.setWidthF(.1);brush=QtGui.QBrush(colour)
        def poly(pts,pen=pen,brush=brush):s.addPolygon(QtGui.QPolygonF([QtCore.QPointF(x,-z) for x,z in pts]),pen,brush)
        raw=None
        motor_center=model.support_motor_center(p,beam) if model.paired_support(p) else a
        def plan_distance(x,y):
            if model.paired_support(p):return math.dist((x,y),motor_center)
            return ((x-a[0])*(b[0]-a[0])+(y-a[1])*(b[1]-a[1]))/distance
        profiles=model.underside_profiles(p,beam,z1,z2,h2)
        if model.outer_support(p):profiles=model.outer_support_sections(p,beam)
        if model.straight_support(p):profiles=model.straight_support_sections(p,beam,z1,z2,h2)
        if profiles:
            ux=(b[0]-a[0])/distance;uy=(b[1]-a[1])/distance
            def section_outline(faces):
                def edge(face,i,j):
                    x=(face[i][0]+face[j][0])/2;y=(face[i][1]+face[j][1])/2;z=(face[i][2]+face[j][2])/2
                    return (plan_distance(x,y),z)
                return [edge(face,0,1) for face in faces]+[edge(face,2,3) for face in reversed(faces)]
            poly(section_outline(profiles))
            if rib and p.rib_width>0 and p.rib_h>0:
                poly(section_outline(model.straight_support_sections(p,beam,z1,z2,h2,True) if model.straight_support(p) else model.outer_support_sections(p,beam,True) if model.outer_support(p) else model.underside_profiles(p,beam,z1,z2,h2,True)))
        else:
            raw=list(model.beam_sections(p,beam,z1,z2,h2))
            stations=[(plan_distance(x,y),z,h) for x,y,ox,oy,z,h,w in raw]
            poly([(x,z) for x,z,h in stations]+[(x,z+h) for x,z,h in reversed(stations)])
            if rib and p.rib_width>0 and p.rib_h>0:
                extras=[model.rib_extra_height(p,beam,z1,z2,h2,st) for st in raw] if raw else [p.rib_h]*len(stations)
                poly([(x,z+h-.05) for x,z,h in stations]+[(x,z+h+e) for (x,z,h),e in reversed(list(zip(stations,extras)))])
        padz=model.pad_bottom(p);s.addRect(-p.motor_pad_d/2,-padz-p.motor_pad_h,p.motor_pad_d,p.motor_pad_h,pen,brush)
        from .geometry import guard_profile
        profile=guard_profile(p);poly([(r,z) for z,ir,r in profile]+[(ir,z) for z,ir,r in reversed(profile)])
        pp=QtGui.QPen(QtGui.QColor('#829eb2'));pp.setWidthF(.15);pp.setStyle(QtCore.Qt.DashLine)
        s.addLine(0,-p.prop_z,p.prop/2,-p.prop_z,pp)
        if p.detail_motors and abs(model.reference_prop_z(p)-p.prop_z)>.05:
            rp=QtGui.QPen(QtGui.QColor('#e6b96b'));rp.setWidthF(.15);rp.setStyle(QtCore.Qt.DashLine)
            s.addLine(0,-model.reference_prop_z(p),p.prop/2,-model.reference_prop_z(p),rp)
        # AIO seating height as a datum only, not a projected board outline.
        ap=QtGui.QPen(QtGui.QColor('#72ba91'));ap.setWidthF(.15);ap.setStyle(QtCore.Qt.DashLine)
        s.addLine(-p.motor_pad_d/2,-p.post_h,distance+p.wall,-p.post_h,ap)
        rect=s.itemsBoundingRect().adjusted(-1,-1,1,1);self.finish_draw(rect)


class WhoopDialog(QtWidgets.QDialog):
    def __init__(self,settings=None):
        super().__init__(Gui.getMainWindow());self.settings=settings;self.widgets={};self.field_labels={};self._loading=True;self._body=None;self._holders={};self._assembly=None;self._signature=None;self._frame_cache=FrameCache();self._printed_masses=None;self._last_preview_key=None;self._last_selection=None;self._profile_key=None;self._profile_cache={};self._last_validation=None;self._exact_failure=None
        self.setWindowTitle('RotorForge — Whoop Editor — '+('Edit frame' if settings is not None else 'New frame'));self.setWindowFlags(self.windowFlags() | QtCore.Qt.WindowMinimizeButtonHint | QtCore.Qt.WindowMaximizeButtonHint | QtCore.Qt.WindowCloseButtonHint);self.resize(1180,780);self.setMinimumSize(900,600)
        root=QtWidgets.QVBoxLayout(self)
        top=QtWidgets.QHBoxLayout();root.addLayout(top);top.addStretch(1)
        self.units=QtWidgets.QComboBox();self.units.addItems(['Millimetres','Inches']);self.units.setCurrentIndex(int(preferred_inches()));self.units.setToolTip('Change editable length units and dimensional readouts. CAD geometry and saved dimensions remain metric. Structure connection table dimensions remain in mm.');top.addWidget(self.units);self.units.currentIndexChanged.connect(self.change_units)
        split=QtWidgets.QSplitter(QtCore.Qt.Horizontal);root.addWidget(split,1)
        from ..editor_navigation import CategorySections, WrappingSections
        self.tabs=CategorySections();split.addWidget(self.tabs)
        self.locations={}
        for name,icon,fields in PAGES:
            inner=WrappingSections();index=self.tabs.addTab(inner,QtGui.QIcon(icon_path(icon)),'');self.tabs.setTabToolTip(index,name);self.tabs.setTabWhatsThis(index,'Open the '+name+' section.');inner.setAccessibleName(name)
            by_key={f[0]:f for f in fields}
            for section_name,subicon,keys in GROUPS[name]:
                scroll=QtWidgets.QScrollArea();scroll.setWidgetResizable(True);page=QtWidgets.QWidget();scroll.setWidget(page);v=QtWidgets.QVBoxLayout(page);f=QtWidgets.QFormLayout();f.setFieldGrowthPolicy(QtWidgets.QFormLayout.AllNonFixedFieldsGrow);v.addLayout(f)
                si=inner.addTab(scroll,section_name);inner.buttons[si].setIcon(QtGui.QIcon(icon_path(subicon)));inner.buttons[si].setIconSize(QtCore.QSize(18,18));scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
                if name=='FPV' and section_name=='Virtual camera view':
                    from .virtual_view import workspace
                    self.camera_view_page=scroll;self.camera_view_category=inner
                    self.camera_workspace=workspace(self,self.camera_view_assembly)
                    v.addWidget(self.camera_workspace,1)
                    continue
                section_fields=[by_key[k] for k in keys]
                for k in keys:self.locations[k]=(inner,scroll)
                for spec in section_fields:
                    key,label,*limits=spec
                    if len(limits)==1 and isinstance(limits[0],tuple):
                        w=QtWidgets.QComboBox();w.addItems(list(limits[0]))
                        if key=='aio_fastening':
                            for i,value in enumerate(limits[0]):
                                w.setItemData(i,value);w.setItemText(i,model.AIO_FASTENING_LABELS[value])
                        if key in model.APPEARANCE_FIELDS:
                            for index,finish_name in enumerate(limits[0]):
                                rgb=finishes.swatch(key,finish_name)
                                if rgb is not None:
                                    pix=QtGui.QPixmap(16,16);pix.fill(QtGui.QColor.fromRgbF(*rgb));w.setItemIcon(index,QtGui.QIcon(pix))
                        w.currentIndexChanged.connect(self.changed)
                    elif len(limits)==1:
                        w=QtWidgets.QCheckBox();w.toggled.connect(self.changed)
                    else:
                        low,high,step=limits
                        w=QtWidgets.QSpinBox() if key in ('support_count','support_pair_count','prop_blades','battery_cells','battery_open_count','battery_frame_count','battery_frame_top_count','battery_frame_anchor_count','canopy_side_count','canopy_side_rows','canopy_rear_count') else (QtWidgets.QDoubleSpinBox() if key in NON_LENGTH else LengthDisplaySpinBox())
                        if key not in ('support_count','support_pair_count','prop_blades','battery_cells','battery_open_count','battery_frame_count','battery_frame_top_count','battery_frame_anchor_count','canopy_side_count','canopy_side_rows','canopy_rear_count'):w.setDecimals(3)
                        w.setRange(low,high);w.setSingleStep(step)
                        if key not in NON_LENGTH:w.setSuffix(' mm');w.set_inches(bool(self.units.currentIndex()))
                        elif key in model.MASS_FIELDS:w.setSuffix(' g')
                        elif key.startswith('battery_frame_anchor_angle_'):w.setSuffix('°')
                        if key in ('canopy_panel_height','canopy_panel_length','canopy_fin_rear_width','canopy_fin_spacing','camera_support_width'):w.setSpecialValueText('Auto')
                        w.valueChanged.connect(self.changed)
                    self.widgets[key]=w;f.addRow(label,w);self.field_labels[key]=f.labelForField(w);set_field_tip(f,w,FIELD_TIPS[key])
                if name=='Electronics' and section_name=='Mounting':
                    self.mount_stack_info=_label('');v.addWidget(self.mount_stack_info)
                    v.addWidget(_label('Select the three or four corners attached to the AIO board. Names follow the original diamond pattern as it rotates. All four frame posts remain; canopy seats depend on the selected canopy style.'))
                if name=='Finishing' and section_name=='Weight / AUW':
                    v.addWidget(_label('Enter measured weights in grams. Motors, propellers and fasteners are counted automatically. AIO includes integrated VTX/receiver; enter only a separate VTX above. Battery weight is independent of the printed holder; set zero for no battery. Camera and its screws are counted when a canopy is selected. Defaults are nominal allowances, not manufacturer specifications.'))
                    self.weight_breakdown=_label('');v.addWidget(self.weight_breakdown)
                    b=QtWidgets.QPushButton('Calculate weight / AUW');b.setToolTip(ACTION_TIPS['Calculate weight / AUW']);b.setAutoDefault(False);b.clicked.connect(self.calculate);v.addWidget(b)
                if name=='FPV' and section_name=='Camera':
                    self.mount_note=_label('')
                    v.addWidget(self.mount_note)
                if name=='Guards' and section_name=='Profile and clearance':v.addWidget(_label('Duct wall inclination changes the angle of the duct walls themselves. The duct stays centred on the motor and the lower opening stays fixed. Positive values widen the top opening; negative values narrow it. Inner and outer walls move together so the nominal wall thickness stays constant.'))
                if name=='Guards' and section_name=='Top duct lip':v.addWidget(_label('Add a continuous outward lip to all four ducts, within the existing guard height. Extension is radial and added to the existing flare and rim. Thickness sets the full-extension band; the underside taper blends it into the original wall. The propeller opening is unchanged.'))
                if name=='Motors' and section_name=='Individual struts':
                    self.locations['@individual_struts']=(inner,scroll);self.make_strut_controls(v)
                if name=='Structure' and section_name=='Connections':self.make_links(v)
                if name=='Structure' and section_name=='Post-to-bridge ties':v.addWidget(_label('Add a single reinforcing tie from each selected AIO post to the middle of its existing duct-to-duct bridge. If multiple bridges span the same ducts, the outermost one is used. Width, height and flared junctions are adjustable; both ends follow their actual landing height.'))
                if name=='Structure' and section_name=='Gap reinforcement':v.addWidget(_label('Select any central, inter-duct or AIO-to-duct gap and choose solid fill, crossed struts or both. Crossed strut height is measured above the fill when both are selected. Set base Z so reinforcement joins the frame. Exact CAD trims component envelopes and checks connectivity.'))
                if name=='FPV' and section_name=='Canopy':
                    self.teardrop_reference=QtWidgets.QPushButton('Load C03 vented shell • 30°')
                    self.teardrop_reference.setAutoDefault(False)
                    self.teardrop_reference.setToolTip('Load C03 camera and cradle dimensions. Keep vent shapes, antenna settings and AIO mounting points.')
                    self.teardrop_reference.clicked.connect(self.load_teardrop_reference)
                    v.addWidget(self.teardrop_reference)
                    self.teardrop_note=_label('The teal cradle shares the left, right and front screws. Only the shell uses the rear screw. Slide the camera down the angled channels. Guide the lens into the shell from below before seating the plate. Verify grip and screw length.')
                    v.addWidget(self.teardrop_note)
                if name=='FPV' and section_name=='Vents':
                    self.vent_info=_label('')
                    v.addWidget(self.vent_info)
                    v.addWidget(_label('Counts are upper limits. Reduce width or panel inset to fit more openings. Follow panel divides the side face into tapered windows.'))
                if name=='FPV' and section_name=='Attachments':
                    self.fin_info=_label('')
                    v.addWidget(self.fin_info)
                    v.addWidget(_label('Zero setback starts at the front roof edge. Positive extension follows the rear slope. Negative values stop on the roof. Auto rear width matches the front.'))
                if name=='FPV' and section_name=='VTX antenna':
                    v.addWidget(_label('The hole points rearward and upward from the centre of the back panel. Nearby rear vents are omitted to leave material around it.'))
                if name=='Finishing' and section_name=='Detailed references':v.addWidget(_label('Detailed hardware models are approximate visual references. Simple references remain available independently. Reference solids are never included in printed mass or exports.'))
                if name=='Battery' and section_name=='Holder':v.addWidget(_label('Integrated or detachable on the existing AIO through-holes. Inspect supports and fastener length.'))
                v.addStretch(1)
        right=QtWidgets.QWidget();r=QtWidgets.QVBoxLayout(right);split.addWidget(right);split.setSizes([545,635]);split.setStretchFactor(0,5);split.setStretchFactor(1,6)
        self.preview_mode=QtWidgets.QComboBox()
        for text,mode in [('Detailed overview — top view','Overall'),('Fast overview — schematic','FastOverall'),('Propeller guards','Guards'),('Motor pads and supports','Motors'),('Structural connections','Structure'),('AIO mounting','Electronics'),('Battery holder','Battery'),('FPV canopy','Canopy'),('Radial motor support section','Side')]:self.preview_mode.addItem(text,mode)
        self.preview_mode.setToolTip('Select a detailed or schematic top view, a component-specific view, or the radial motor support section.');r.addWidget(self.preview_mode);tools=QtWidgets.QHBoxLayout();tools.addWidget(_label('Wheel: zoom • drag: pan • double-click: fit'),1);fit=QtWidgets.QPushButton('Fit view');fit.setToolTip(ACTION_TIPS['Fit view']);fit.setAutoDefault(False);fit.clicked.connect(self.fit_preview);tools.addWidget(fit);r.addLayout(tools)
        self.preview=Preview();self.side_preview=SidePreview();
        for view in (self.preview,self.side_preview):view.setToolTip('Scroll to zoom, drag to pan, or double-click to fit the preview.');
        self.preview_stack=QtWidgets.QStackedWidget();self.preview_stack.addWidget(self.preview);self.preview_stack.addWidget(self.side_preview);r.addWidget(self.preview_stack,1);self.preview_mode.currentIndexChanged.connect(self.change_preview)
        self.summary=_label('');self.summary.setStyleSheet('font-weight:bold;padding:6px;');r.addWidget(self.summary);self.weight_result=_label('');self.weight_result.setStyleSheet('font-weight:bold;');r.addWidget(self.weight_result);mass=QtWidgets.QPushButton('Calculate weight / AUW');mass.setToolTip(ACTION_TIPS['Calculate weight / AUW']);mass.setAutoDefault(False);mass.clicked.connect(self.calculate);r.addWidget(mass);self.status=QtWidgets.QPlainTextEdit();self.status.setReadOnly(True);self.status.setMaximumHeight(130);r.addWidget(self.status)
        self.preview_panel=right
        self.tabs.currentChanged.connect(self.camera_workspace_changed)
        self.camera_view_category.currentChanged.connect(self.camera_workspace_changed)
        row=QtWidgets.QHBoxLayout();root.addLayout(row)
        for title,fn in [('Load settings…',self.load),('Save settings…',self.save)]:
            b=QtWidgets.QPushButton(title);b.setToolTip(ACTION_TIPS[title]);b.clicked.connect(fn);row.addWidget(b)
        self.find_control=QtWidgets.QLineEdit();self.find_control.setPlaceholderText('Find a control…');self.find_control.setToolTip('Type a control name or section and choose a result to jump to its settings.');row.addWidget(self.find_control,1)
        self.search_keys={f'{name} > {label} > {spec[1]}':spec[0] for name,_,fields in PAGES for label,_,keys in GROUPS[name] for spec in fields if spec[0] in keys}
        self.search_keys['FPV > Virtual camera view > Render camera view']='@camera_view'
        self.search_keys['Motors > Individual struts > Per-strut overrides']='@individual_struts'
        completer=QtWidgets.QCompleter(sorted(self.search_keys),self);completer.setCaseSensitivity(QtCore.Qt.CaseInsensitive);completer.setFilterMode(QtCore.Qt.MatchContains);self.find_control.setCompleter(completer);completer.activated[str].connect(self.jump_to_control)
        self.find_control.returnPressed.connect(lambda:self.jump_to_control(self.find_control.text()))
        row.addStretch(1);b=QtWidgets.QPushButton('Cancel');b.clicked.connect(self.reject);row.addWidget(b);self.generate=QtWidgets.QPushButton('Update frame' if settings is not None else 'Create frame');self.generate.clicked.connect(self.apply);row.addWidget(self.generate)
        self.timer=QtCore.QTimer(self);self.timer.setSingleShot(True);self.timer.setInterval(120);self.timer.timeout.connect(self.refresh)
        # This control must remain discoverable even if a preview/validation refresh fails.
        self.widgets['support_pattern'].currentIndexChanged.connect(self._sync_pair_rotation_control)
        self.set_values(doc.read(settings) if settings is not None else model.new_frame_parameters())
        self._sync_pair_rotation_control()
        self._loading=False;self.refresh()

    def jump_to_control(self,text):
        key=self.search_keys.get(text)
        if key is None:
            matches=[k for label,k in self.search_keys.items() if text.strip() and text.lower() in label.lower()]
            if not matches:return
            key=matches[0]
        if key=='@individual_struts':
            inner,page=self.locations[key];self.tabs.setCurrentWidget(inner);inner.setCurrentWidget(page);self.strut_motor.setFocus();return
        if key=='@camera_view':
            self.tabs.setCurrentWidget(self.camera_view_category);self.camera_view_category.setCurrentWidget(self.camera_view_page)
            self.camera_workspace.render_button.setFocus();return
        if key.startswith('canopy_antenna') and not model.antenna_supported(self.values()):return
        inner,page=self.locations[key];self.tabs.setCurrentWidget(inner);inner.setCurrentWidget(page)
        w=self.widgets[key]
        if not w.isHidden():page.ensureWidgetVisible(w);w.setFocus()
    def fit_preview(self):self.preview_stack.currentWidget().reset_view()
    def change_preview(self,*_):
        mode=self.preview_mode.currentData();self.preview_stack.setCurrentIndex(int(mode=='Side'))
        if mode!='Side':self.preview.mode=mode
        self.fit_preview()
        if not self._loading:self.refresh()
    def make_strut_controls(self,v):
        self._strut_overrides={};self._strut_syncing=False;self._strut_fields={}
        v.addWidget(_label('Choose a motor and a strut. Check Override only for dimensions you want to change; unchecked dimensions follow the global Supports settings. Radial and angled-pair overrides are stored separately.'))
        f=QtWidgets.QFormLayout();v.addLayout(f)
        self.strut_motor=QtWidgets.QComboBox()
        for label,key in (('Front left (FL)','FL'),('Front right (FR)','FR'),('Rear left (RL)','RL'),('Rear right (RR)','RR')):self.strut_motor.addItem(label,key)
        self.strut_slot=QtWidgets.QComboBox();f.addRow('Motor',self.strut_motor);f.addRow('Strut',self.strut_slot)
        self.strut_motor.currentIndexChanged.connect(self._strut_selected)
        self.strut_slot.currentIndexChanged.connect(self._strut_selected)
        for key,spec in model.SUPPORT_OVERRIDE_FIELDS.items():
            row=QtWidgets.QWidget();layout=QtWidgets.QHBoxLayout(row);layout.setContentsMargins(0,0,0,0)
            check=QtWidgets.QCheckBox('Override');check.setToolTip('Enable this setting for the selected strut only. Uncheck to inherit the current global setting.')
            if len(spec)==1:w=QtWidgets.QCheckBox('Enabled')
            else:
                w=QtWidgets.QDoubleSpinBox() if key in model.SUPPORT_ANGLE_FIELDS else LengthDisplaySpinBox()
                w.setDecimals(3);w.setRange(spec[1],spec[2]);w.setSingleStep(spec[3]);w.setSuffix('°' if key in model.SUPPORT_ANGLE_FIELDS else ' mm')
                if isinstance(w,LengthDisplaySpinBox):w.set_inches(bool(self.units.currentIndex()))
            layout.addWidget(check);layout.addWidget(w,1);f.addRow(spec[0],row)
            self._strut_fields[key]=(check,w,row,f.labelForField(row))
            check.toggled.connect(lambda _,k=key:self._strut_field_changed(k))
            if isinstance(w,QtWidgets.QCheckBox):w.toggled.connect(lambda _,k=key:self._strut_field_changed(k))
            else:w.valueChanged.connect(lambda _,k=key:self._strut_field_changed(k))
        row=QtWidgets.QHBoxLayout();v.addLayout(row)
        for label,action in (('Reset selected strut',self._reset_strut),('Reset all struts',self._reset_all_struts),('Show motor preview',self._show_strut_preview)):
            b=QtWidgets.QPushButton(label);b.setAutoDefault(False);b.clicked.connect(action);row.addWidget(b)
        v.addWidget(_label('Angle offsets rotate the individual landing relative to its generated position; positive angles are counter-clockwise in the top view. Angled pairs have independent pad and duct endpoints. Width/height at guard enables individual taper unless explicitly disabled. Existing material is united at structural intersections. Edited struts are trimmed flush with the full inner channel of the integrated LiPo holder; the 2D preview shows the nominal profile. Screw-on holders stay separate.'))

    def _active_strut_key(self):
        return f"{self.widgets['support_pattern'].currentText()}:{self.strut_motor.currentData()}:{self.strut_slot.currentData()}"

    def _sync_strut_controls(self,p):
        self._strut_syncing=True
        try:
            n=model.supports_per_motor(p);old=self.strut_slot.currentData()
            if self.strut_slot.count()!=n or getattr(self,'_strut_pattern',None)!=p.support_pattern:
                self.strut_slot.clear()
                for i in range(n):
                    label=f'{i+1} (pair {i//2+1}, {"A" if i%2==0 else "B"})' if model.paired_support(p) else str(i+1)
                    self.strut_slot.addItem(label,i+1)
                idx=self.strut_slot.findData(old);self.strut_slot.setCurrentIndex(max(0,idx));self._strut_pattern=p.support_pattern
            key=self._active_strut_key();row=self._strut_overrides.get(key,{})
            index=model.MOTORS.index(self.strut_motor.currentData())*n+self.strut_slot.currentIndex()
            q=model.support_context(p,index)
            for name,(check,w,container,label) in self._strut_fields.items():
                visible=(name!='root_angle' or model.paired_support(p)) and (name!='support_pair_fillet' or model.paired_support(p))
                if name in ('support_outer_height','support_outer_depth'):visible=model.outer_support(p)
                if name=='support_attach_z':
                    visible=(p.structure_profile!='Flat' or model.straight_support(p)) and not model.outer_support(p)
                    label.setText('Duct landing height above lower rim' if model.straight_support(p) else model.SUPPORT_OVERRIDE_FIELDS[name][0])
                if name=='support_end_h':visible=p.structure_profile!='Flat' or model.outer_support(p) or model.straight_support(p)
                if name in ('support_sweep','support_pair_fillet','support_junctions') and model.straight_support(p):visible=False
                container.setVisible(visible);label.setVisible(visible)
                check.setChecked(name in row);val=row.get(name,model.support_defaults(q,name))
                if isinstance(w,QtWidgets.QCheckBox):w.setChecked(bool(val))
                else:w.setValue(val)
                w.setEnabled(check.isChecked())
            self.preview.strut_index=index
            self.side_preview.strut_index=index
        finally:self._strut_syncing=False

    def _strut_selected(self,*_):
        if self._loading or self._strut_syncing:return
        if self.strut_slot.currentData() is None:return
        self.refresh()

    def _strut_field_changed(self,key):
        if self._loading or self._strut_syncing:return
        name=self._active_strut_key();row=dict(self._strut_overrides.get(name,{}));check,w,_,_=self._strut_fields[key]
        if check.isChecked():row[key]=w.isChecked() if isinstance(w,QtWidgets.QCheckBox) else w.value()
        else:row.pop(key,None)
        if row:self._strut_overrides[name]=row
        else:self._strut_overrides.pop(name,None)
        w.setEnabled(check.isChecked());self.changed()

    def _reset_strut(self,*_):
        self._strut_overrides.pop(self._active_strut_key(),None);self.changed();self.refresh()

    def _reset_all_struts(self,*_):
        if QtWidgets.QMessageBox.question(self,'Reset individual struts','Remove all individual overrides for both support patterns?')!=QtWidgets.QMessageBox.Yes:return
        self._strut_overrides={};self.changed();self.refresh()

    def _show_strut_preview(self,*_):
        idx=self.preview_mode.findData('Motors')
        if idx>=0:self.preview_mode.setCurrentIndex(idx)
        self.refresh()

    def make_links(self,v):
        v.addWidget(_label('Select attachment points from the menus, or pick them in the top view. Width and height of 0 inherit the defaults. Bend changes the curve; Rib adds reinforcement.'))
        self.links=QtWidgets.QTableWidget(0,6);self.links.setHorizontalHeaderLabels(['Start attachment','End attachment','Width','Height','Bend','Rib']);self.links.setMinimumHeight(300)
        for col,tip in enumerate(LINK_TIPS):self.links.horizontalHeaderItem(col).setToolTip(tip)
        header=self.links.horizontalHeader();header.setSectionResizeMode(QtWidgets.QHeaderView.Interactive)
        for col,w in enumerate((185,185,62,62,62,42)):self.links.setColumnWidth(col,w)
        self.links.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows);self.links.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        self.links.itemChanged.connect(self.changed);self.links.itemSelectionChanged.connect(self.highlight_link);v.addWidget(self.links)
        row=QtWidgets.QHBoxLayout();v.addLayout(row)
        for label,fn in [('Add link',self.add_link),('Duplicate',self.duplicate_links),('Remove',self.remove_links),('Restore defaults',self.reset_links)]:
            b=QtWidgets.QPushButton(label);b.setToolTip(ACTION_TIPS[label]);b.clicked.connect(fn);row.addWidget(b)
        row=QtWidgets.QHBoxLayout();v.addLayout(row)
        for label,fn in [('Mirror L/R',lambda:self.mirror_links('X')),('Mirror F/R',lambda:self.mirror_links('Y')),('Pick start',lambda:self.start_pick(0)),('Pick end',lambda:self.start_pick(1))]:
            b=QtWidgets.QPushButton(label);b.setToolTip(ACTION_TIPS[label]);b.clicked.connect(fn);row.addWidget(b)
        row=QtWidgets.QHBoxLayout();v.addLayout(row);self.link_template=QtWidgets.QComboBox();self.link_template.addItems(['AIO diamond','AIO to guards','Guard-to-guard bridges']);self.link_template.setToolTip('Select a predefined group of connections to add to your current layout.');row.addWidget(self.link_template,1)
        b=QtWidgets.QPushButton('Add group');b.setToolTip(ACTION_TIPS['Add group']);b.clicked.connect(self.add_group);row.addWidget(b)
        row=QtWidgets.QHBoxLayout();v.addLayout(row);self.structure_template=QtWidgets.QComboBox();self.structure_template.addItems(list(model.TEMPLATES));self.structure_template.setToolTip('Choose a complete structural connection template to replace the current links.');row.addWidget(self.structure_template,1)
        b=QtWidgets.QPushButton('Apply structure template');b.setToolTip(ACTION_TIPS['Apply structure template']);b.clicked.connect(self.apply_structure_template);row.addWidget(b)
        self.pick_info=_label('Select a row to highlight its connection in the preview. Advanced: enter an anchor code or X,Y in mm. Table dimensions are in mm.');v.addWidget(self.pick_info);self._pick=None

    def anchor_box(self,value):
        w=QtWidgets.QComboBox();w.setEditable(True);w.setInsertPolicy(QtWidgets.QComboBox.NoInsert)
        for code,label in model.anchor_choices():w.addItem(label,code)
        self.set_anchor(w,value);w.activated.connect(lambda _index,w=w:self.select_anchor_row(w));w.setToolTip('Choose a named attachment or enter custom X,Y coordinates in mm.');w.currentTextChanged.connect(self.changed);return w
    def select_anchor_row(self,w):
        if self._loading:return
        for i in range(self.links.rowCount()):
            if w in (self.links.cellWidget(i,0),self.links.cellWidget(i,1)):
                self.links.selectRow(i);break
    def set_anchor(self,w,value):
        i=w.findData(value)
        if i>=0:w.setCurrentIndex(i)
        else:w.setCurrentIndex(-1);w.setEditText(value)
    def anchor_value(self,w):
        text=w.currentText().strip();i=w.findText(text)
        return w.itemData(i) if i>=0 else text
    def append_link(self,d):
        t=self.links;i=t.rowCount();t.insertRow(i)
        for col,k in enumerate(('start','end','width','height','bend','rib')):
            if col<2:
                item=QtWidgets.QTableWidgetItem();item.setFlags(item.flags()&~QtCore.Qt.ItemIsEditable);t.setItem(i,col,item);t.setCellWidget(i,col,self.anchor_box(d[k]));item.setToolTip(LINK_TIPS[col]);t.cellWidget(i,col).setToolTip(LINK_TIPS[col]);continue
            item=QtWidgets.QTableWidgetItem('' if k=='rib' else str(d[k]));item.setToolTip(LINK_TIPS[col]);
            if k=='rib':item.setFlags((item.flags()|QtCore.Qt.ItemIsUserCheckable)&~QtCore.Qt.ItemIsEditable);item.setCheckState(QtCore.Qt.Checked if d[k] else QtCore.Qt.Unchecked)
            t.setItem(i,col,item)
    def link_row(self,i):
        t=self.links
        return dict(start=self.anchor_value(t.cellWidget(i,0)),end=self.anchor_value(t.cellWidget(i,1)),width=float(t.item(i,2).text()),height=float(t.item(i,3).text()),bend=float(t.item(i,4).text()),rib=t.item(i,5).checkState()==QtCore.Qt.Checked)
    def selected_rows(self):return sorted({i.row() for i in self.links.selectedIndexes()} or ({self.links.currentRow()} if self.links.currentRow()>=0 else set()))
    def add_rows(self,rows,unique=False):
        old=self._loading;self._loading=True
        try:
            existing=[self.link_row(i) for i in range(self.links.rowCount())] if unique else []
            for row in rows:
                if self.links.rowCount()>=64:break
                if unique and any((r['start']==row['start'] and r['end']==row['end'] and r['bend']==row['bend']) or (r['start']==row['end'] and r['end']==row['start'] and r['bend']==-row['bend']) for r in existing):continue
                self.append_link(row);existing.append(row)
            if self.links.rowCount():self.links.selectRow(self.links.rowCount()-1)
        finally:self._loading=old
        self.changed()
    def add_link(self):self.add_rows([dict(start='FL:ring:Front',end='Front',width=0,height=0,bend=0,rib=True)])
    def duplicate_links(self):
        try:self.add_rows([self.link_row(i) for i in self.selected_rows()])
        except Exception as exc:QtWidgets.QMessageBox.warning(self,'Structure',str(exc))
    def mirror_links(self,axis):
        try:self.add_rows([model.mirrored_link(self.link_row(i),axis,self.values()) for i in self.selected_rows()],True)
        except Exception as exc:QtWidgets.QMessageBox.warning(self,'Structure',str(exc))
    def add_group(self):
        groups=(model.defaults_links()[:4],model.defaults_links()[4:12],model.defaults_links()[12:])
        try:self.add_rows(groups[self.link_template.currentIndex()],True)
        except Exception as exc:QtWidgets.QMessageBox.warning(self,'Structure',str(exc))
    def apply_structure_template(self):
        if QtWidgets.QMessageBox.question(self,'Apply structure template','Replace all current structural connections with editable template links?')!=QtWidgets.QMessageBox.Yes:return
        self._pick=None;self.preview.pick_callback=None;self.preview.setCursor(QtCore.Qt.ArrowCursor)
        old=self._loading;self._loading=True
        try:self.links.setRowCount(0);self.add_rows(model.structure_template(self.structure_template.currentText()))
        finally:self._loading=old
        self.changed()
    def remove_links(self):
        for i in reversed(self.selected_rows()):self.links.removeRow(i)
        self._pick=None;self.preview.pick_callback=None;self.preview.setCursor(QtCore.Qt.ArrowCursor);self.changed()
    def reset_links(self):
        if QtWidgets.QMessageBox.question(self,'Restore default links','Replace all custom structural links?')!=QtWidgets.QMessageBox.Yes:return
        self._pick=None;self.preview.pick_callback=None;self.preview.setCursor(QtCore.Qt.ArrowCursor);self.links.setRowCount(0);self.add_rows(model.defaults_links())
    def highlight_link(self):
        if not self._loading and hasattr(self,'preview'):
            self._pick=None
            self.preview.pick_callback=None;self.preview.setCursor(QtCore.Qt.ArrowCursor)
            # Coalesce selection changes with any pending parameter edit.
            if self.timer.isActive() or self.preview_panel.isHidden() or self.preview_stack.currentIndex()!=0:return
            try:
                p=self.values();selected=tuple(self.selected_rows())
                key=self._preview_key(p)
                if key==self._last_preview_key:
                    if selected!=self._last_selection:
                        with self._profile_scope(p):self.preview.draw_selection(p,selected)
                        self._last_selection=selected
                else:self.refresh()
            except (ValueError,TypeError,KeyError,AttributeError):pass
    def start_pick(self,col):
        rows=self.selected_rows()
        if not rows:return
        self.preview_mode.setCurrentIndex(self.preview_mode.findData("Overall"));self._pick=(rows[0],col);self.preview.pick_callback=self.finish_pick;self.preview.setCursor(QtCore.Qt.CrossCursor)
        self.pick_info.setText('Click a motor centre, AIO post or guard circumference in the preview; other locations become custom X,Y points.')
    def finish_pick(self,x,y):
        if self._pick is None:return
        row,col=self._pick;self._pick=None;self.preview.pick_callback=None;self.preview.setCursor(QtCore.Qt.ArrowCursor)
        try:
            p=self.values();code=model.pick_anchor(p,x,y)
            self.set_anchor(self.links.cellWidget(row,col),code);self.changed()
        except Exception as exc:QtWidgets.QMessageBox.warning(self,'Structure',str(exc))
        self.pick_info.setText('Select a row to highlight it. Guard picks use fixed angles; choose a named target in the menu to follow moving components.')
    def values(self):
        data={}
        for k,w in self.widgets.items():
            if isinstance(w,QtWidgets.QComboBox):data[k]=w.currentData() if k=='aio_fastening' else w.currentText()
            elif isinstance(w,QtWidgets.QCheckBox):data[k]=w.isChecked()
            else:data[k]=w.value()
        rows=[]
        for i in range(self.links.rowCount()):
            try:rows.append(self.link_row(i))
            except (ValueError,AttributeError):raise ValueError(f'Connection row {i+1}: enter valid numeric dimensions.')
        data['links']=rows;data['support_overrides']=self._strut_overrides
        p=model.Parameters.from_dict(data)
        return p
    def set_values(self,p):
        # Never silently clamp a saved design to the controls' current ranges.
        for k,w in self.widgets.items():
            val=getattr(p,k)
            if isinstance(w,QtWidgets.QComboBox) and (w.findData(val) if k=='aio_fastening' else w.findText(val))<0:raise ValueError('Unsupported value: '+k)
            if hasattr(w,'minimum') and hasattr(w,'maximum') and not w.minimum()<=val<=w.maximum():raise ValueError('Saved value outside editor range: '+k)
        old=self._loading;self._loading=True
        try:
            for k,w in self.widgets.items():
                val=getattr(p,k)
                if isinstance(w,QtWidgets.QComboBox):
                    if k=='aio_fastening':w.setCurrentIndex(w.findData(val))
                    else:w.setCurrentText(val)
                elif isinstance(w,QtWidgets.QCheckBox):w.setChecked(val)
                else:w.setValue(val)
            self._pick=None
            if hasattr(self,'preview'):self.preview.pick_callback=None;self.preview.setCursor(QtCore.Qt.ArrowCursor)
            self._strut_overrides=model.clean_support_overrides(p.support_overrides)
            self.links.setRowCount(0)
            for row in p.links:self.append_link(row)
            self._sync_strut_controls(p)
        finally:self._loading=old
        # Keep the last exact build until another succeeds; signature checks
        # prevent use of stale shapes and allow undoing a parameter edit cheaply.
        if not old:self.refresh()
    def load_teardrop_reference(self,*_):
        from dataclasses import replace
        p=fpv.with_camera(self.values(),'BETAFPV C03')
        self.set_values(replace(p,canopy_style=model.SPLIT_CANOPY,camera_tilt=30.,
            camera_x=0.,camera_y=3.,camera_z=11.3,canopy_gap=.8,canopy_wall=1.,
            canopy_strip_h=.85,canopy_rail=2.8,canopy_tab_d=4.6,canopy_tab_h=1.08,
            canopy_fit=.09,canopy_ring_l=3.2,canopy_lens_fit=-.1,canopy_hood_extra=.8,
            canopy_vent_scale=1.,canopy_cradle_h=1.15,canopy_cradle_wall=1.04,
            canopy_cradle_clearance=.18))
    def change_units(self,index):
        save_preference(bool(index))
        for w in self.widgets.values():
            if isinstance(w,LengthDisplaySpinBox):w.set_inches(bool(index))
        self.refresh()
        for _,w,_,_ in getattr(self,"_strut_fields",{}).values():
            if isinstance(w,LengthDisplaySpinBox):w.set_inches(bool(index))
        if not self._loading:
            self.timer.stop();self.refresh()
    def changed(self,*args):
        if self._loading:return
        sender=self.sender()
        if any(sender is self.widgets.get(k) for k in model.MASS_FIELDS):
            # Nominal masses do not invalidate validated geometry or the optical preview.
            self.timer.start();return
        if sender is self.widgets.get("references") or any(sender is self.widgets.get(k) for k in model.APPEARANCE_FIELDS):
            self.timer.start();return
        if self.sender() is self.widgets.get('camera_profile'):
            self.set_values(fpv.with_camera(self.values(),self.widgets['camera_profile'].currentText()));return
        if self.sender() is self.widgets.get('aio_profile'):
            self.set_values(fpv.with_aio(self.values(),self.widgets['aio_profile'].currentText()));return
        # Material and density change weight, never printed geometry.
        if sender is self.widgets.get('material'):
            name=self.widgets['material'].currentText()
            if name!='Custom':
                w=self.widgets['density'];blocked=w.blockSignals(True)
                try:w.setValue(model.MATERIALS[name])
                finally:w.blockSignals(blocked)
        if any(sender is self.widgets.get(k) for k in model.MASS_ONLY_FIELDS):
            self.timer.start();return
        # Signals may be emitted on focus loss without a changed value.
        # Do not discard the one-entry assembly cache until a different build succeeds.
        already_pending=not self.generate.isEnabled() and self.timer.isActive()
        self.generate.setEnabled(False);self.timer.start()
        if not already_pending:
            # Keep mesh until the debounced snapshot establishes a true CAD change.
            self.camera_workspace.clear_result('Frame settings changed. Render camera view to inspect the new geometry.')
            self.weight_result.setText('Weight / AUW: calculate for current geometry.')
            self.weight_breakdown.setText('Weight / AUW needs recalculation for current geometry.')
            self._set_summary_state(None)
    def _sync_pair_rotation_control(self,*_):
        # Never hide this row. Disable it in radial mode, retaining its saved value.
        key='support_pair_rotation'
        self.field_visible(key,True)
        enabled=self.widgets['support_pattern'].currentText()==model.SUPPORT_PATTERNS[1]
        self.widgets[key].setEnabled(enabled)
        label=self.field_labels[key]
        if label is not None:label.setEnabled(enabled)

    def field_visible(self,key,on):
        widget=self.widgets[key];label=self.field_labels[key]
        if widget.isHidden()==bool(on):widget.setVisible(on)
        if label is not None and label.isHidden()==bool(on):label.setVisible(on)
    def _profile_scope(self,p):
        # All cached profiles depend only on the conservative CAD signature;
        # validation separately keys the full snapshot (including finishes).
        key=model.geometry_signature(p)
        if self._profile_key!=key:
            self._profile_key=key;self._profile_cache={}
        return model.evaluation_scope(p,self._profile_cache)
    def refresh(self):
        self.timer.stop()
        try:
            p=self.values()
            with self._profile_scope(p):self._refresh_snapshot(p)
        except Exception as exc:
            self.status.setPlainText(str(exc));self.generate.setEnabled(False);self._set_summary_state(False)
    def _set_summary_state(self,valid):
        color='#21805b' if valid is True else '#b43737' if valid is False else '#a38a48'
        style='font-weight:bold;padding:6px;color:'+color+';'
        if self.summary.styleSheet()!=style:self.summary.setStyleSheet(style)
    def _validation(self,p):
        snapshot=p.to_dict()
        if self._last_validation is None or self._last_validation[0]!=snapshot:
            with model.evaluation_scope(p):self._last_validation=(snapshot,model.validate(p))
        return self._last_validation[1]
    def _preview_key(self,p):
        # Appearance changes affect the preview; mass/target/density do not.
        return (model.geometry_signature(p),p.references,tuple(getattr(p,k) for k in sorted(model.APPEARANCE_FIELDS)),
                self.preview_mode.currentData(),getattr(self.preview,"strut_index",0) if self.preview_mode.currentData() in ("Motors","Side") else None)
    def _refresh_snapshot(self,p):
        self._sync_strut_controls(p)
        errors,warnings=self._validation(p)
        self.camera_workspace.sync_parameters(p)
        key=self._preview_key(p)
        selected=tuple(self.selected_rows())
        if not self.preview_panel.isHidden():
            if key!=self._last_preview_key:
                if self.preview_stack.currentIndex()==0:self.preview.draw(p,selected)
                else:self.side_preview.draw(p)
                self._last_preview_key=key;self._last_selection=selected
            elif selected!=self._last_selection and self.preview_stack.currentIndex()==0:
                self.preview.draw_selection(p,selected);self._last_selection=selected
        visibility={}
        def set_visibility(key,on):visibility[key]=bool(on)
        for k in self.widgets:
            if (k.startswith('camera_') or k.startswith('canopy_')) and k!='canopy_style':set_visibility(k,p.canopy_style!='None')
        screws=model.camera_side_fastening(p)
        for key in ('camera_side_hole','camera_side_y','camera_side_z','camera_side_pitch','camera_support_width'):
            set_visibility(key,screws)
        self.mount_note.setText(('Side screws • Positive spacing adds a second screw on each side. Offsets start at the body centre and rotate with the camera. Verify estimated axes and clearance before printing.' if screws else
                                 'Press fit • No side holes. Select Side screws for a threaded case or adapter.') if p.canopy_style!='None' else '')
        if screws:
            width=model.camera_support_width(p)
            size=f'{width/25.4:.3f} in' if self.units.currentIndex() else f'{width:.2f} mm'
            limited=' (minimum for this hole)' if 0<p.camera_support_width<width else ''
            self.mount_note.setText(f'Support width {size}{limited}. Adjust thickness under Canopy → Cradle wall thickness.\n'+self.mount_note.text())
        antenna_available=model.antenna_supported(p)
        antenna_on=model.antenna_enabled(p)

        set_visibility('canopy_antenna',antenna_available)
        inner,page=self.locations['canopy_antenna']
        button=inner.buttons[inner.indexOf(page)]
        button.setEnabled(antenna_available)
        button.setToolTip('Select the vented shell to enable the rear antenna hole.' if not antenna_available else 'Rear VTX antenna hole')
        if not antenna_available:
            checkbox=self.widgets['canopy_antenna']
            blocked=checkbox.blockSignals(True)
            try:checkbox.setChecked(False)
            finally:checkbox.blockSignals(blocked)
            if inner.currentWidget() is page:inner.setCurrentWidget(self.locations['canopy_style'][1])
        set_visibility('canopy_antenna_bore',antenna_on)
        set_visibility('canopy_antenna_height',antenna_on)
        set_visibility('canopy_antenna_angle',antenna_on)
        for key in ('canopy_fin_height','canopy_fin_thickness','canopy_fin_setback','canopy_fin_extension','canopy_fin_rear_width','canopy_fin_spacing'):
            set_visibility(key,antenna_available and p.canopy_fin_style!='None'
                           and (key!='canopy_fin_spacing' or p.canopy_fin_style=='Twin fins'))
        self.fin_info.setText('')
        if antenna_available and p.canopy_fin_style!='None':
            from .canopy_teardrop import Design,fin_profiles
            try:
                actual={}
                fin_profiles(Design(p),actual)
                labels={'setback':'Front setback','extension':'Rear extension','width':'Rear width'}
                if p.canopy_fin_style=='Twin fins':labels['spacing']='Rear centre spacing'
                def measure(x):
                    return f'{x/25.4:.3f} in' if self.units.currentIndex() else f'{x:.2f} mm'
                text='Fitted fins\n'+'   •   '.join(label+' '+measure(actual[k]) for k,label in labels.items())
                requested=(p.canopy_fin_setback,p.canopy_fin_extension,p.canopy_fin_rear_width or p.canopy_fin_thickness,p.canopy_fin_spacing or actual['spacing'])
                if any(abs(actual[k]-v)>.005 for k,v in zip(labels,requested)):
                    text+='\nLimited by the roof, rear vents, antenna or screw clearance.'
                self.fin_info.setText(text)
            except ValueError as exc:self.fin_info.setText(str(exc))
        active_sides=antenna_available and p.canopy_side_shape!='Closed' and p.canopy_side_count>0
        for key in ('canopy_panel_inset','canopy_panel_height','canopy_panel_length'):
            set_visibility(key,active_sides and p.canopy_side_shape=='Follow panel')
        for key in ('canopy_side_rows','canopy_side_y','canopy_side_z'):
            set_visibility(key,active_sides)
        if antenna_available:
            from .canopy_teardrop import Design, side_layout
            try:
                fitted={}
                sides=len(side_layout(Design(p),fitted))
                rear=len(model.rear_vent_rows(p))
                info=f'Fitted openings   •   {sides} per side   •   {rear} rear'
                if sides:
                    inch=bool(self.units.currentIndex())
                    def dim(x):
                        if abs(x)<.005:x=0.
                        return f'{x/25.4:.3f} in' if inch else f'{x:.2f} mm'
                    if p.canopy_side_rows>1:
                        info+=f"\nRows fitted   •   {fitted['rows']} of {p.canopy_side_rows}   •   minimum gap {dim(fitted['web'])}"
                        if fitted['rows']<p.canopy_side_rows:
                            info+='\nLower the base or reduce the opening size to fit more rows.'
                    if 'height' in fitted:
                        info+=f"\nHeight {dim(fitted['height'])}   •   Base lengths (bottom up) " + ' / '.join(dim(x) for x in fitted['lengths'])
                    info+=f"\nApplied offsets   •   forward {dim(fitted['y'])}   •   up {dim(fitted['z'])}"
                    if abs(fitted['y']-p.canopy_side_y)>.005 or abs(fitted['z']-p.canopy_side_z)>.005:
                        info+='\nTravel limited by the panel edge. Reduce opening size for more travel.'
                elif active_sides and p.canopy_vent_scale:
                    info+='\nNo side opening fits. Try a smaller inset or a larger opening scale.'
                self.vent_info.setText(info)
            except ValueError as exc:self.vent_info.setText(str(exc))
        else:self.vent_info.setText('Select the vented shell to edit openings.')
        for zone in model.VENT_LIMITS:
            prefix='canopy_'+zone+'_'
            shape=getattr(p,prefix+'shape')
            enabled=antenna_available and shape!='Closed'
            set_visibility(prefix+'count',enabled)
            enabled=enabled and shape!='Follow panel' and getattr(p,prefix+'count')>0
            set_visibility(prefix+'length',enabled and shape!='Circles')
            set_visibility(prefix+'width',enabled)
        self.teardrop_reference.setVisible(antenna_available)
        self.teardrop_note.setVisible(antenna_available)
        for k,flag in [('motor_ref_d',p.detail_motors),('motor_bell_h',p.detail_motors),('motor_neck_h',p.detail_motors and not p.motor_total_h),('motor_ref_foot_h',p.detail_motors),('motor_total_h',p.detail_motors),('motor_shaft_h',p.detail_motors),('motor_shaft_d',p.detail_motors or p.detail_props),('prop_direction',p.detail_props),('aio_motor_connection',p.detail_aio),('prop_blades',p.detail_props),('prop_hub_h',p.detail_props or p.detail_motors),('battery_cells',p.detail_battery and p.battery_enabled)]:set_visibility(k,flag)
        set_visibility('detail_camera',p.canopy_style!='None')
        set_visibility('detail_antenna',antenna_on)
        set_visibility('antenna_tip_colour',antenna_on and p.detail_antenna)
        for k in ('aio_guard_clearance_xy','aio_guard_clearance_z'):set_visibility(k,p.aio_guard_relief)
        for k in ('top_lip_extension','top_lip_thickness','top_lip_taper'):set_visibility(k,p.top_lip_enabled)
        raised=p.structure_profile!='Flat'
        for k in ('guard_lift','motor_pad_z','support_end_h','support_attach_z','bridge_attach_z','junction_extra','junction_length'):set_visibility(k,raised)
        for k in ('support_outer_height','support_outer_depth'):set_visibility(k,model.outer_support(p))
        self._sync_pair_rotation_control()
        for k in ('support_pair_count','support_pair_root_angle','support_pair_duct_angle','support_pair_fillet'):set_visibility(k,model.paired_support(p))
        for k in ('support_count','support_layout','support_rotation'):set_visibility(k,not model.paired_support(p))
        set_visibility('support_attach_z',(raised or model.straight_support(p)) and not model.outer_support(p))
        self.field_labels['support_attach_z'].setText('Duct landing height above lower rim' if model.straight_support(p) else 'Support joint Z / underside overlap')
        set_visibility('support_sweep',not model.straight_support(p))
        set_visibility('support_pair_fillet',model.paired_support(p) and not model.straight_support(p))
        for k in ('aio_platform_width','aio_platform_height'):set_visibility(k,bool(model.aio_platform_posts(p)))
        for k in ('post_pilot_d','post_top_depth','mass_top_aio','mass_top_canopy'):set_visibility(k,model.top_fastening(p))
        for k in ('mass_aio_fastener','mass_canopy_fastener','aio_nut_af','aio_nut_h','aio_thread_extra'):set_visibility(k,not model.top_fastening(p))
        for k in ('post_bottom_depth','mass_holder_screw'):set_visibility(k,model.separate_holder_screws(p))
        set_visibility('support_tip_width',p.support_taper)
        set_visibility('support_end_h',(raised or model.outer_support(p) or model.straight_support(p)) and p.support_taper)
        set_visibility('support_junctions',raised and not model.straight_support(p))
        for k in ('rib_width','rib_h'):set_visibility(k,p.support_ribs or any(row['rib'] for row in p.links))
        set_visibility('vertical_curve',p.structure_profile=='Curved')
        set_visibility('smooth_struts',p.structure_profile=='Curved')
        for k in ('motor_pattern','motor_hole','motor_screw_protection'):set_visibility(k,p.motor_mount!='No holes')
        set_visibility('motor_hole_layout',p.motor_mount!='No holes')
        set_visibility('motor_bore_shape',p.motor_mount=='3-hole')
        set_visibility('motor_rotation',p.motor_mount!='No holes')
        for k in ('motor_head_d','motor_foot_wall','motor_foot_h'):set_visibility(k,p.motor_screw_protection and p.motor_mount!='No holes')
        for k in self.widgets:
            if k.startswith('battery_') and k!='battery_enabled':set_visibility(k,p.battery_enabled)
        ladder=p.battery_enabled and model.compact_battery_holder(p)
        open_rung=p.battery_enabled and model.open_battery_holder(p)
        frame_ladder=p.battery_enabled and model.duct_ladder_holder(p)
        for k in self.widgets:
            if k.startswith('battery_frame_'):set_visibility(k,frame_ladder)
        suspended=frame_ladder and model.suspended_battery_holder(p)
        for k in ('battery_suspended_inset','battery_suspended_rail_h'):set_visibility(k,suspended)
        set_visibility('battery_suspended_lower_h',suspended)
        set_visibility('battery_suspended_upper_h',suspended and p.battery_frame_top_count>0)
        set_visibility('battery_suspended_upper_offset',suspended and p.battery_frame_top_count>0)
        if suspended:
            fmt_cross=lambda n:length(n,bool(self.units.currentIndex()),'.2f')
            inset=model.suspended_effective_inset(p)
            self.field_labels['battery_suspended_inset'].setText('Lower step inset'+(f' (actual {fmt_cross(inset)})' if inset>p.battery_suspended_inset+1e-7 else ''))
            self.field_labels['battery_suspended_lower_h'].setText('Lower crossbar height'+(f' (auto {fmt_cross(model.battery_floor_thickness(p))})' if p.battery_suspended_lower_h==0 else ''))
            self.field_labels['battery_suspended_upper_h'].setText('Upper crossbar height')
            actual=model.suspended_upper_effective_offset(p)
            limit=model.suspended_upper_offset_limit(p)
            self.field_labels['battery_suspended_upper_offset'].setText('Upper crossbar outward offset'+(f' (actual {fmt_cross(actual)})' if actual<p.battery_suspended_upper_offset-1e-7 else f' (max {fmt_cross(limit)})'))
        set_visibility('battery_frame_lip',frame_ladder and not suspended)
        self.field_labels['battery_frame_spacing'].setText('Upper ladder end spacing' if suspended else 'Ladder outer rung spacing')
        self.field_labels['battery_frame_count'].setText('Flat lower crossbars' if suspended else 'Bottom rungs (2 = ends only)')
        self.field_labels['battery_frame_rung'].setText('Lower crossbar width' if suspended else 'Floor rung width')
        set_visibility('battery_frame_top_width',frame_ladder and p.battery_frame_top_count>0)
        for k in ('battery_frame_anchor_width','battery_frame_anchor_z','battery_frame_anchor_height'):
            set_visibility(k,frame_ladder and p.battery_frame_anchor_count>1)
        if frame_ladder:
            fmt_height=lambda n:length(max(0.,n),bool(self.units.currentIndex()),'.2f')
            for k,thickness,label in (('battery_frame_corner_z',p.battery_frame_corner_h,'Corner'),('battery_frame_anchor_z',p.battery_frame_anchor_height,'Additional')):
                limit=model.frame_ladder_landing_ceiling(p)-thickness
                requested=getattr(p,k)
                detail=f'max {fmt_height(limit)}'
                if requested>limit>=0:detail=f'actual {fmt_height(limit)}; max {fmt_height(limit)}'
                self.field_labels[k].setText(f'{label} duct attachment height ({detail})')
        for i in range(1,4):set_visibility(f'battery_frame_anchor_angle_{i}',frame_ladder and p.battery_frame_anchor_count>=i)
        set_visibility('battery_mount',p.battery_enabled and not frame_ladder)
        for k in ('battery_mount_width','battery_tab_h','battery_tool_d','battery_web_extra'):
            set_visibility(k,p.battery_enabled and (not frame_ladder or bool(model.battery_mounts(p))))
        for k in ('battery_side_reinforcement','battery_bottom_reinforcement'):
            set_visibility(k,p.battery_enabled and not frame_ladder)
        for k in ('battery_band','battery_spacing'):set_visibility(k,p.battery_enabled and not ladder and not open_rung and not frame_ladder)
        for k in ('battery_open_spacing','battery_open_width','battery_open_count'):set_visibility(k,open_rung)
        for k in ('battery_ladder_spacing','battery_ladder_band','battery_ladder_middle'):set_visibility(k,ladder)
        set_visibility('battery_ladder_rung',ladder and p.battery_ladder_middle)
        set_visibility('battery_side_extra',p.battery_enabled and not frame_ladder and p.battery_side_reinforcement!='None')
        set_visibility('battery_bottom_extra',p.battery_enabled and not frame_ladder and p.battery_bottom_reinforcement!='None')
        set_visibility('battery_cross_width',p.battery_enabled and not frame_ladder and any(s in model.INFILL_STYLES[1:] for s in (p.battery_side_reinforcement,p.battery_bottom_reinforcement)))
        set_visibility('holder_colour',p.battery_enabled and not model.integrated_battery_holder(p))
        set_visibility('battery_auto_route',p.battery_enabled and raised)
        for k in ('tie_width','tie_height','tie_flare'):
            set_visibility(k,any(getattr(p,key) for key,_,_,_ in model.BRIDGE_TIE_FIELDS))
        active=[k for k,_ in model.INFILL_FIELDS if getattr(p,k)]
        for k,_ in model.INFILL_FIELDS:set_visibility(k+'_style',k in active)
        set_visibility('fill_z',bool(active))
        set_visibility('fill_h',any(getattr(p,k+'_style')!=model.INFILL_STYLES[1] for k in active))
        for k in ('fill_cross_width','fill_cross_h'):set_visibility(k,any(getattr(p,key+'_style')!=model.INFILL_STYLES[0] for key in active))
        for key,on in visibility.items():self.field_visible(key,on)
        ms=model.motors(p);points=list(ms.values());g=min(math.dist(a,b) for i,a in enumerate(points) for b in points[i+1:])-p.prop
        units=bool(self.units.currentIndex());fmt=lambda n:length(n,units,'.2f')
        self.summary.setText(f'Diagonals: {fmt(math.dist(ms["FL"],ms["RR"]))} / {fmt(math.dist(ms["FR"],ms["RL"]))}\nMinimum propeller gap: {fmt(g)} · AIO rotation: {p.aio_rotation:g}°\n{p.structure_profile} · guard base {fmt(model.guard_bottom(p))} · motor seat {fmt(model.pad_bottom(p)+p.motor_pad_h)} · AIO seat {fmt(p.post_h)}\nMotor seat to prop plane: {fmt(p.prop_z-model.pad_bottom(p)-p.motor_pad_h)}\n'+(f'Seated propeller reference Z: {fmt(model.reference_prop_z(p))} (design Z: {fmt(p.prop_z)})\n' if p.detail_motors else ''))
        if p.guard_wall_tilt:
            profile=model.guard_profile(p)
            self.summary.setText(self.summary.text()+f'\nDuct lower / upper inner diameter: {fmt(2*profile[0][1])} / {fmt(2*profile[-1][1])} · prop-plane radial gap: {fmt(model.propeller_guard_clearance(p))}')
        if p.battery_enabled and p.battery_align_motor_pads:self.summary.setText(self.summary.text()+f'Holder floor / motor-pad bottom: {fmt(model.battery_floor(p))} (aligned)')
        self.update_weight(p)
        self._refresh_status(p,errors,warnings)
        self.generate.setEnabled(not errors)
    def _update_mount_stack(self,p):
        exact=self._assembly is not None and self._signature==model.geometry_signature(p)
        drop=self._assembly.battery_drop if exact else 0.
        fmt=lambda n:length(n,bool(self.units.currentIndex()),'.2f')
        spans=model.aio_fastener_spans(p,drop)
        values=' · '.join(key+': '+fmt(n) for key,n in spans.items())
        mode=('Top-down: blind frame pilots, no nuts.' if model.top_fastening(p) else
              'Bottom-up: through-holes, nuts above the AIO/canopy. Nut AF '+fmt(model.aio_nut_radius(p)*math.sqrt(3))+'; height '+fmt(model.aio_nut_height(p))+'.')
        if model.separate_holder_screws(p):mode+=' Separate underside holder screws: '+fmt(p.battery_tab_h+drop+p.post_bottom_depth)+'.'
        self.mount_stack_info.setText(mode+'\nNominal screw shaft lengths (under head): '+values+'\n'+('Includes calculated holder offset. ' if exact else 'Before exact CAD holder offset. ')+'Verify actual grommet, washer and thread engagement; round to a suitable available screw length.')
    def _refresh_status(self,p,errors=None,warnings=None):
        if errors is None:errors,warnings=self._validation(p)
        sig=model.geometry_signature(p)
        exact_ok=self._body is not None and sig==self._signature
        self._update_mount_stack(p)
        failed=self._exact_failure if self._exact_failure and self._exact_failure[0]==sig else None
        if self._exact_failure and not failed:self._exact_failure=None
        self._set_summary_state(not errors and not failed)
        lines=['FIX: '+e for e in errors]+['CHECK: '+w for w in warnings]
        if failed:lines.append('FIX: '+failed[1])
        elif not errors:lines.insert(0,'Exact CAD build passed.' if exact_ok else 'Dimension checks passed. Exact CAD build not yet verified.')
        message='\n'.join(lines)
        if self.status.toPlainText()!=message:self.status.setPlainText(message)
    def _record_build_failure(self,p,exc):
        if p is not None:
            # Dimension errors are recomputed by refresh. Persist only failures
            # of the actual build, not a transient invalid weight/finish value.
            try:
                errors,_=self._validation(p)
                self._exact_failure=None if errors else (model.geometry_signature(p),str(exc))
            except Exception:self._exact_failure=None
        self._set_summary_state(False)
        self.status.appendPlainText('FIX: '+str(exc))
    def update_weight(self,p):
        valid=self._body is not None and self._signature==model.geometry_signature(p)
        if valid:
            if self._printed_masses is None or self._printed_masses[0]!=self._signature:
                self._printed_masses=(self._signature,printed_geometry(self._body,self._holders))
            m=equipped_mass_properties(p,printed_masses=self._printed_masses[1].masses(p.density))
        else:m=equipped_mass_properties(p)
        lines=[f'{name}: {count} × {mass:.3f} g = {count*mass:.3f} g' for name,count,mass in m.equipment if count]
        lines.append(f'Equipment (without battery): {m.equipment_g:.2f} g')
        if valid:
            lines.extend([f'Printed frame: {m.frame_g:.2f} g (includes integrated holder)',
                          f'Canopy: {m.canopy_g:.2f} g • Separate holder: {m.holder_g:.2f} g',
                          f'Total printed: {m.printed_g:.2f} g',f'Dry weight: {m.dry_g:.2f} g',
                          f'Battery: {m.battery_g:.2f} g',f'All-up weight (AUW): {m.auw_g:.2f} g'])
            self.weight_result.setText(f'Printed: {m.printed_g:.2f} g  •  Dry: {m.dry_g:.2f} g  •  AUW: {m.auw_g:.2f} g')
        else:
            lines.extend([f'Battery: {m.battery_g:.2f} g','Calculate weight / AUW to obtain current printed, dry and loaded totals.'])
            self.weight_result.setText('Weight / AUW: calculate for current geometry.')
        self.weight_breakdown.setText('\n'.join(lines))
    def load(self):
        path,_=QtWidgets.QFileDialog.getOpenFileName(self,'Load Whoop settings','','Whoop JSON (*.json)')
        if path:
            try:self.set_values(model.load(Path(path).read_text(encoding='utf-8')))
            except Exception as exc:QtWidgets.QMessageBox.warning(self,'Cannot load Whoop settings',str(exc))
    def save(self):
        path,_=QtWidgets.QFileDialog.getSaveFileName(self,'Save Whoop settings','WhoopSettings.json','Whoop JSON (*.json)')
        if path:
            try:Path(path if path.lower().endswith('.json') else path+'.json').write_text(model.dump(self.values()),encoding='utf-8')
            except Exception as exc:QtWidgets.QMessageBox.warning(self,'Cannot save Whoop settings',str(exc))
    def exact(self,p):
        sig=model.geometry_signature(p)
        with self._profile_scope(p):errors,_=self._validation(p)
        if errors:raise ValueError('\n'.join(errors))
        if self._body is None or sig!=self._signature:
            from .geometry import build_assembly,AIOClearanceError
            try:
                with self._profile_scope(p):assembly=build_assembly(p,self._frame_cache)
            except AIOClearanceError as exc:
                if exc.relief:
                    QtWidgets.QApplication.restoreOverrideCursor()
                    try:
                        choice=QtWidgets.QMessageBox.question(self,'Local AIO guard clearance',
                            str(exc)+'\n\nKeep the AIO height and all structural connections? Yes: try local outer guard relief using the configured horizontal and vertical clearances. No: keep guards unchanged and consider raising the AIO. Cancel: return to editor.',
                            QtWidgets.QMessageBox.Yes|QtWidgets.QMessageBox.No|QtWidgets.QMessageBox.Cancel,QtWidgets.QMessageBox.Yes)
                    finally:QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
                    if choice==QtWidgets.QMessageBox.Cancel:return None
                    if choice==QtWidgets.QMessageBox.Yes:
                        from dataclasses import replace
                        candidate=replace(p,aio_guard_relief=True)
                        assembly=build_assembly(candidate,self._frame_cache)  # verify before committing any change
                        self.widgets['aio_guard_relief'].setChecked(True)
                        p.aio_guard_relief=True
                        self.timer.stop();self.refresh()
                        self._assembly=assembly;self._holders=assembly.holders;self._body=assembly.body;self._signature=model.geometry_signature(p)
                        self._exact_failure=None
                        return self._body
                if exc.height is None:raise
                # The editor owns the adjustment; no invisible changes to
                # stored geometry or parameters, and no bypass of validation.
                units=bool(self.units.currentIndex())
                fmt=lambda n:length(n,units,'.3f')
                message=(str(exc)+f'\n\nChange only AIO mounting post height from {fmt(p.post_h)} to {fmt(exc.height)}? '
                         'Motor platforms, guard positions, AIO XY mounting axes remain unchanged. '
                         'The adjusted frame will be fully rebuilt and checked again. '
                         'Use longer compatible AIO screws if required.')
                QtWidgets.QApplication.restoreOverrideCursor()
                try:
                    yes=QtWidgets.QMessageBox.question(self,'Resolve AIO clearance',message,QtWidgets.QMessageBox.Yes|QtWidgets.QMessageBox.No,QtWidgets.QMessageBox.No)
                finally:QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
                if yes!=QtWidgets.QMessageBox.Yes:
                    self._record_build_failure(p,exc);return None
                self.widgets['post_h'].setValue(exc.height)
                p.post_h=self.widgets['post_h'].value()
                self.timer.stop();self.refresh()
                assembly=build_assembly(p,self._frame_cache)  # Mandatory exact validation of revised geometry.
                sig=model.geometry_signature(p)
            self._assembly=assembly;self._holders=assembly.holders;self._body=assembly.body;self._signature=sig
        self._exact_failure=None
        return self._body
    def camera_workspace_changed(self,*_):
        active=(self.tabs.currentWidget() is self.camera_view_category and
                self.camera_view_category.currentWidget() is self.camera_view_page)
        was_active=self.preview_panel.isHidden()
        self.preview_panel.setVisible(not active)
        if active and not self._loading:
            try:self.camera_workspace.sync_parameters(self.values())
            except Exception as exc:self.camera_workspace.invalidate(str(exc))
        elif not active and was_active and not self._loading:
            self.refresh();self.fit_preview()
    def camera_view_assembly(self):
        p=self.values()
        if p.canopy_style=='None':raise ValueError('Select a canopy before rendering the virtual camera view.')
        try:
            if self.exact(p) is None:return None
        except Exception as exc:
            self._record_build_failure(p,exc);raise
        self._refresh_status(p)
        return p,self._assembly
    def calculate(self):
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        p=None
        try:
            p=self.values();body=self.exact(p)
            if body is None:return
            # No redraw or second solid-volume traversal for AUW.
            self.update_weight(p);self._refresh_status(p)
            props=self._printed_masses[1];frame,canopy,holder=props.masses(p.density)
            total=math.fsum((frame,canopy,holder))
            if props.centre_mm is not None:
                self.status.appendPlainText('Printed-solid CG (X, Y, Z): '+', '.join(length(x,bool(self.units.currentIndex()),'.2f') for x in props.centre_mm))
            if self._assembly.battery_drop: self.status.appendPlainText(f'Battery holder lowered {self._assembly.battery_drop:.2f} mm for actual underside clearance. Check shared AIO screw length, mounting seat and print orientation.')
            self.status.appendPlainText(f'Frame: {frame:.2f} g; accessories: {canopy+holder:.2f} g; total: {total:.2f} g. '+('Above target mass.' if total>p.target_mass else 'Within target mass.')+' Slicer and actual print may differ.')
        except Exception as exc:
            self._record_build_failure(p,exc);QtWidgets.QMessageBox.warning(self,'Whoop geometry',str(exc))
        finally:QtWidgets.QApplication.restoreOverrideCursor()
    def apply(self):
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        p=None
        try:
            p=self.values()
            if self.settings is not None:
                before=doc.read(self.settings).to_dict();after=p.to_dict()
                if before['references']!=after['references'] and all(before[k]==after[k] for k in before if k!='references'):
                    doc.refresh_display_references(self.settings,p);self.accept();return
                with self._profile_scope(p):
                    if doc.update_print_metadata(self.settings,p):self.accept();return
            body=self.exact(p)
            if body is None:return
            if self._assembly.battery_drop:
                QtWidgets.QApplication.restoreOverrideCursor()
                try:
                    answer=QtWidgets.QMessageBox.question(self,'Battery underside clearance',f'The current structure still interferes with the battery / holder arrangement. A downward offset of {self._assembly.battery_drop:.2f} mm is still required. Choose No to retain the compact arrangement and change the interfering links or battery dimensions. Choose Yes only if you want the lowered arrangement. The shared AIO axes remain unchanged; verify screw length and access.',QtWidgets.QMessageBox.Yes|QtWidgets.QMessageBox.No,QtWidgets.QMessageBox.No)
                finally:QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
                if answer!=QtWidgets.QMessageBox.Yes:return
            cached_mass=(self._printed_masses[1].masses(p.density)
                         if self._printed_masses is not None and self._printed_masses[0]==self._signature else None)
            self.settings=doc.apply(p,self.settings,self._assembly,printed_masses=cached_mass)
            from ..view import view_front
            view_front();Gui.Selection.clearSelection();Gui.Selection.addSelection(self.settings);self.accept()
        except Exception as exc:
            self._record_build_failure(p,exc);QtWidgets.QMessageBox.warning(self,'Whoop could not be built',str(exc))
        finally:QtWidgets.QApplication.restoreOverrideCursor()

_ACTIVE=None
_OPENING=False
def show_editor(settings=None):
    global _ACTIVE,_OPENING
    if _OPENING:return
    if _ACTIVE is not None:_ACTIVE.raise_();_ACTIVE.activateWindow();return
    from .. import editor_session
    if not editor_session.begin("whoop"):return None
    _OPENING=True;dialog=None
    try:
        dialog=WhoopDialog(settings);_ACTIVE=dialog;editor_session.attach("whoop",dialog);_OPENING=False;return _exec(dialog)
    except Exception as exc:QtWidgets.QMessageBox.warning(Gui.getMainWindow(),'RotorForge Whoop',str(exc))
    finally:
        _ACTIVE=None;_OPENING=False
        try:
            if dialog is not None:dialog.timer.stop();dialog.deleteLater()
        finally:editor_session.end("whoop")

def export_dialog(settings):
    dialog=QtWidgets.QDialog(Gui.getMainWindow());dialog.setWindowTitle('Export Whoop');layout=QtWidgets.QVBoxLayout(dialog);layout.addWidget(_label('Export printable geometry. A screw-on holder is exported separately with its mounting face on the print bed; an integrated holder is included in the main body. Canopy is exported separately. Component references are excluded.'))
    boxes=[]
    for name in ('STEP solid','STL mesh','Whoop settings JSON'):
        w=QtWidgets.QCheckBox(name);w.setChecked(True);layout.addWidget(w);boxes.append(w)
    buttons=QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok|QtWidgets.QDialogButtonBox.Cancel);buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject);layout.addWidget(buttons)
    if not _exec(dialog):return
    choices=[w.isChecked() for w in boxes]
    if not any(choices):return
    destination=QtWidgets.QFileDialog.getExistingDirectory(Gui.getMainWindow(),'Choose Whoop export folder')
    if destination:
        folder=doc.export(settings,destination,*choices);QtWidgets.QMessageBox.information(Gui.getMainWindow(),'Whoop exported',str(folder))


def hardware_dialog(settings):
    p=doc.read(settings);dialog=QtWidgets.QDialog(Gui.getMainWindow());dialog.setWindowTitle('RotorForge — Whoop hardware references');layout=QtWidgets.QVBoxLayout(dialog)
    layout.addWidget(_label('Switch between simple and detailed generic presentation models without regenerating the printable frame. References are excluded from mass and manufacturing exports.'))
    fields={}
    for key,label in (('references','Show component references'),*model.REFERENCE_FIELDS,('detail_fasteners','Shared AIO and motor fasteners')):
        if key=='detail_camera' and p.canopy_style=='None':continue
        if key=='detail_antenna' and not model.antenna_enabled(p):continue
        w=QtWidgets.QCheckBox(label);w.setChecked(getattr(p,key));w.setToolTip(FIELD_TIPS[key]);fields[key]=w;layout.addWidget(w)
    choices={}
    for key,label,options in (('prop_direction','Propeller rotation',model.PROP_DIRECTIONS),('aio_motor_connection','AIO motor connections',model.AIO_CONNECTIONS)):
        layout.addWidget(_label(label));w=QtWidgets.QComboBox();w.addItems(list(options));w.setCurrentText(getattr(p,key));w.setToolTip(FIELD_TIPS[key]);layout.addWidget(w);choices[key]=w
    buttons=QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok|QtWidgets.QDialogButtonBox.Cancel);buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject);layout.addWidget(buttons)
    if _exec(dialog):
        for key,w in fields.items():setattr(p,key,w.isChecked())
        for key,w in choices.items():setattr(p,key,w.currentText())
        doc.refresh_display_references(settings,p)

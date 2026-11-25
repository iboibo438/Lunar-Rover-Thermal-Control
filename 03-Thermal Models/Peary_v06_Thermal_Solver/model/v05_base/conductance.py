"""Per-corner mobility conductances from the v0.5 CAD dimensions and declared assumptions."""
from __future__ import annotations

from dataclasses import dataclass
from math import dist, isfinite, pi


@dataclass(frozen=True)
class Branch:
    id: str
    pair: str
    material: str
    count: int
    length_mm: float
    area_mm2: float
    k_W_mK: float | None
    h1_W_m2K: float | None
    h2_W_m2K: float | None
    other_K_W: float
    basis: str

    def register_row(self):
        if not isfinite(self.area_mm2) or self.area_mm2 <= 0:
            raise ValueError(f"Invalid contact or conductor area for {self.id}")
        if (not isfinite(self.length_mm) or self.length_mm < 0
                or not isfinite(self.other_K_W) or self.other_K_W < 0
                or not isfinite(self.count) or self.count < 1 or self.count % 1):
            raise ValueError(f"Invalid length, series resistance, or branch count for {self.id}")
        for name, value in (("k", self.k_W_mK), ("h1", self.h1_W_m2K), ("h2", self.h2_W_m2K)):
            if value is not None and (not isfinite(value) or value <= 0):
                raise ValueError(f"Invalid {name} coefficient for {self.id}")
        area = self.area_mm2*1e-6
        bulk = self.length_mm*1e-3/(self.k_W_mK*area) if self.k_W_mK is not None else 0.
        r1 = 1/(self.h1_W_m2K*area) if self.h1_W_m2K is not None else 0.
        r2 = 1/(self.h2_W_m2K*area) if self.h2_W_m2K is not None else 0.
        total = bulk+r1+r2+self.other_K_W
        if not isfinite(total) or total <= 0:
            raise ValueError(f"Invalid thermal resistance for {self.id}")
        return {**vars(self),"R_bulk_K_W":bulk,"R_contact_1_K_W":r1,
                "R_contact_2_K_W":r2,"R_branch_K_W":total,"G_group_W_K":self.count/total}


def build_branches(cfg, contact_scale=1.) -> list[Branch]:
    g=cfg["geometry_mm"]
    materials=cfg["materials"]
    h=cfg["contacts_h_W_m2K"]
    other=cfg["other_resistances"]
    pad_area=g["support_pad_width"]*g["support_pad_length"]
    bore=pi*(g["mount_bore_diameter"]/2)**2
    pad_area-=g["mount_bolts_per_pad"]*bore
    bolt_area=pi*(g["mount_bolt_core_diameter"]/2)**2
    flange_area=pi*(g["coupling_outer_radius"]**2-g["coupling_inner_radius"]**2)-g["coupling_bolts"]*bore
    ring_area=pi*(g["carrier_outer_radius"]**2-g["carrier_inner_radius"]**2)
    root_points=[[g["pivot_x"],g["pivot_z"]],*g["arm_waypoints_xz"]]
    arm_length=sum(dist(a,b) for a,b in zip(root_points,root_points[1:]))
    coupling_length=g["gearbox_y"][0]-g["motor_y"][1]
    steel_bearing_carrier_R=(g["carrier_y"][1]-g["carrier_y"][0])*1e-3/(
        materials["aluminum"]["k_W_mK"]*ring_area*1e-6)

    def branch(id,pair,mat,n,length,area,h1,h2,remain,note):
        m=materials[mat] if mat else {"name":"Regolith contact / spreading","k_W_mK":None}
        scale=contact_scale if pair!="T-ground" else 1.
        return Branch(id,pair,m["name"],n,length,area,m["k_W_mK"],
                      scale*h[h1] if h1 else None,scale*h[h2] if h2 else None,remain,note)

    return [
        branch("CS_root","C-S","aluminum",1,arm_length,pi*g["arm_radius"]**2,
               "chassis_pivot",None,0.,"CAD rod centerline and nominal root seat. Inboard path ends at the S arm/saddle node."),
        branch("MS_pad","M-S","g10",1,g["support_pad_height"],pad_area,
               "g10","g10",0.,"G-10 pad through thickness, two bore areas removed. Contacts at both faces."),
        branch("MS_bolts","M-S","bolt",g["mount_bolts_per_pad"],g["mount_bolt_thermal_length"],bolt_area,
               "fastener_equivalent","fastener_equivalent",0.,"Parallel thermal shunts. Core and grip length are fastener assumptions."),
        branch("MS_harness","M-S","copper",g["harness_cores"],g["harness_length"],g["harness_area_per_core_mm2"],
               None,None,2*other["harness_termination_K_W_each"],"Harness thermal anchor on S. Two assumed termination resistances per core."),
        branch("GS_pad","G-S","g10",1,g["support_pad_height"],pad_area,
               "g10","g10",0.,"Gearbox G-10 pad with two nominal contact faces."),
        branch("GS_bolts","G-S","bolt",g["mount_bolts_per_pad"],g["mount_bolt_thermal_length"],bolt_area,
               "fastener_equivalent","fastener_equivalent",0.,"Parallel gearbox pad fastener shunts."),
        branch("MG_flange","M-G","aluminum",1,coupling_length,flange_area,
               "flange","flange",0.,"CAD annular adapter, with bolt bores removed from conductive area."),
        branch("MG_bolts","M-G","bolt",g["coupling_bolts"],coupling_length+4,bolt_area,
               "fastener_equivalent","fastener_equivalent",0.,"Parallel clamp bolts. Grip includes 4 mm assumed end allowance."),
        branch("MG_input","M-G","shaft",1,coupling_length,pi*g["drive_input_radius"]**2,
               "input_shaft_equivalent","input_shaft_equivalent",0.,"Steel drive shaft. Effective end contacts include unresolved internal transfer."),
        branch("GT_output","G-T","shaft",1,g["hub_inner_face_y"]-g["gearbox_y"][1],
               pi*g["drive_output_radius"]**2,"output_gear_equivalent","hub_clamp",0.,
               "Torque path: gearbox internal races/mesh, output shaft bulk, wheel hub clamp."),
        branch("ST_carrier","S-T","bearing",1,g["wheel_bearing_y"][1]-g["wheel_bearing_y"][0],
               ring_area,"bearing_rolling_equivalent","bearing_hub",steel_bearing_carrier_R,
               "Wheel load path independent of torque shaft. Additional series resistance is the 6061 carrier ring."),
        branch("Tg_patch","T-ground",None,1,0,other["regolith_patch_m2_per_wheel"]*1e6,
               "regolith",None,other["regolith_spreading_K_W_per_wheel"],
               "Contact and spreading assumed to reproduce v0.4 0.8 W/K over four wheels.")
    ]


def exposed_geometry(cfg):
    """Make the optics assumptions explicit and use the same metal area in both cases."""
    g=cfg["geometry_mm"]
    s=cfg["screening"]
    mm_to_m2=1e-6
    arm_points=[[g["pivot_x"],g["pivot_z"]],*g["arm_waypoints_xz"]]
    arm_length=sum(dist(a,b) for a,b in zip(arm_points,arm_points[1:]))
    bar=g["support_bar_y"][1]-g["support_bar_y"][0]
    bw,bh=g["support_bar_width"],g["support_bar_height"]
    carrier_length=g["wheel_bearing_y"][1]-g["carrier_y"][0]
    # Gross local suspension silhouette area proxy, distributed out of legacy 2 m² C + S area.
    a_s=(2*pi*g["arm_radius"]*arm_length+2*(bar*bw+bar*bh+bw*bh)
         +2*pi*g["carrier_outer_radius"]*carrier_length+2*24*53)*mm_to_m2
    a_c=s["legacy_chassis_and_suspension_area_m2"]-4*a_s

    housing={}
    for family,end_a,end_b,occupied_a,occupied_b in [
        ("motor",g["motor_inner_cap_open_radius"],g["coupling_cap_open_radius"],0.,g["coupling_outer_radius"]),
        ("gearbox",g["coupling_cap_open_radius"],g["gear_output_cap_open_radius"],
         g["coupling_outer_radius"],g["drive_output_radius"]),
    ]:
        r=g[family+"_radius"]
        lo,hi=g[family+"_y"]
        length=hi-lo
        thick=g["blanket_display_thickness"]
        metal_area=(2*pi*r*length+2*pi*r*r-pi*(occupied_a*occupied_a+occupied_b*occupied_b))*mm_to_m2
        opening=(g["foot_opening_width"]*g["foot_opening_length"]
                 +pi*(end_a**2-occupied_a**2+end_b**2-occupied_b**2))*mm_to_m2
        outer_radius=r+thick
        area_outer=(2*pi*outer_radius*(length+2*thick)+2*pi*outer_radius**2
                    -pi*(end_a**2+end_b**2)-g["foot_opening_width"]*g["foot_opening_length"])*mm_to_m2
        if not 0<opening<metal_area:
            raise ValueError("Invalid housing blanket coverage")
        housing[family]={"metal_area_m2":metal_area,"bare_opening_m2":opening,
                         "covered_metal_m2":metal_area-opening,"blanket_outer_m2":area_outer,
                         "radius_mm":r,"length_mm":length}
    return a_c,a_s,housing

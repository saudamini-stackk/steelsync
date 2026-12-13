"""
Generate 110 realistic synthetic near-miss incident notes for SteelSync (Jamshedpur plant)
and a separate 35-item ground-truth evaluation dataset.

All records are 100% synthetic and anonymised (no real worker names or confidential plant data).
"""

import csv
import json
import random
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)


def build_incidents():
    """Return 110 realistic synthetic near-miss incident notes + metadata."""
    random.seed(132)

    records = [
        # Exact Example 1 from specification
        {
            "incident_id": "INC001",
            "date": None,
            "time": None,
            "shift": "Morning",
            "location": "Walkway near Machine 4",
            "raw_note": "During the morning shift, an operator nearly slipped near Machine 4 after noticing oil leaking onto the walkway. No injury was reported.",
            "gt": {
                "who": "Operator",
                "shift": "Morning",
                "date": None,
                "time": None,
                "location": "Walkway near Machine 4",
                "incident_type": "Near miss",
                "description": "Operator nearly slipped",
                "observed_hazard": "Oil leakage",
                "hazard_category": "Slip and trip hazard",
                "explicitly_stated_cause": "Oil leaking onto the walkway",
                "possible_root_cause": None,
                "injury_reported": False,
                "source_evidence": "oil leaking onto the walkway",
                "missing_information": ["Date", "Exact time", "Source of oil leakage"],
            },
        },
        # Exact Example 2 style ambiguous note
        {
            "incident_id": "INC002",
            "date": None,
            "time": None,
            "shift": None,
            "location": "Near assembly area",
            "raw_note": "A worker noticed an unusual smell near the assembly area.",
            "gt": {
                "who": "Worker",
                "shift": None,
                "date": None,
                "time": None,
                "location": "Near assembly area",
                "incident_type": "Safety observation",
                "description": "Worker noticed an unusual smell",
                "observed_hazard": "Unusual smell",
                "hazard_category": "Ambiguous / unconfirmed hazard",
                "explicitly_stated_cause": None,
                "possible_root_cause": None,
                "injury_reported": None,
                "source_evidence": "noticed an unusual smell near the assembly area",
                "missing_information": ["Shift", "Date", "Exact time", "Source of smell", "Injury status"],
            },
        },
    ]

    # Templates across 9 realistic steel-plant hazard categories & shifts
    templates = [
        # 1. Slip and trip hazard - Oil leakage (recurs Morning, Evening, Night)
        {
            "observed_hazard": "Oil leakage",
            "hazard_category": "Slip and trip hazard",
            "notes": [
                ("Morning", "2026-11-02", "08:15", "Rolling Mill Stand 2", "Technician",
                 "On 2026-11-02 at 08:15 during morning shift, a technician stepped onto a patch of lubricating oil dripping from Rolling Mill Stand 2 and lost balance without falling. No injury reported.",
                 "lubricating oil dripping from Rolling Mill Stand 2", False),
                ("Evening", "2026-11-03", "16:40", "Hydraulic Pump Room", "Millwright",
                 "At 16:40 on 2026-11-03 in the evening shift, a millwright nearly slipped in the Hydraulic Pump Room due to hydraulic oil pooling beside Pump B. No injury occurred.",
                 "hydraulic oil pooling beside Pump B", False),
                ("Night", "2026-11-04", "01:25", "Gearbox Bay 1", "Lubrication Attendant",
                 "During night shift on 2026-11-04 at 01:25, a lubrication attendant almost fell near Gearbox Bay 1 because leaked gear oil coated the steel floor plate. No injury.",
                 "leaked gear oil coated the steel floor plate", False),
                ("Morning", "2026-11-06", None, "Cold Rolling Line 1", "Operator",
                 "On 2026-11-06 morning shift, an operator had a near-slip near Cold Rolling Line 1 after coolant oil spilled onto the access path. No injury reported.",
                 "coolant oil spilled onto the access path", False),
                ("Evening", None, "19:10", "Compressor House", "Utility Operator",
                 "At 19:10 during evening shift in the Compressor House, a utility operator noticed oil slick on the walkway and barely avoided slipping. Time logged; date missing. No injury.",
                 "oil slick on the walkway", False),
                ("Night", "2026-11-09", "02:50", "Coil Slitter 3", "Line Helper",
                 "On 2026-11-09 at 02:50 night shift, a line helper slipped slightly on spilled cutting oil near Coil Slitter 3 and caught the guardrail. No injury reported.",
                 "spilled cutting oil near Coil Slitter 3", False),
                ("Morning", "2026-11-12", "10:05", "Press Shop Bay 4", "Press Operator",
                 "On 2026-11-12 at 10:05 morning shift, a press operator nearly slipped by Press Shop Bay 4 after hydraulic fluid leaked onto the floor mat. No injury.",
                 "hydraulic fluid leaked onto the floor mat", False),
                ("Night", None, None, "Finishing Stand 5", "Inspector",
                 "During the night shift at Finishing Stand 5, an inspector nearly lost footing because oil had accumulated near the inspection pit. No injury was reported.",
                 "oil had accumulated near the inspection pit", False),
            ],
        },
        # 2. Crane & rigging hazard - Overhead crane load swing (recurs Morning, Evening, Night)
        {
            "observed_hazard": "Overhead crane load swing",
            "hazard_category": "Crane & rigging hazard",
            "notes": [
                ("Morning", "2026-11-02", "09:30", "SMS Crane Bay 2", "Rigger",
                 "On 2026-11-02 at 09:30 morning shift in SMS Crane Bay 2, a suspended steel billet swung unexpectedly toward a rigger because the tag line was not attached. Worker stepped clear; no injury.",
                 "suspended steel billet swung unexpectedly toward a rigger because the tag line was not attached", False),
                ("Evening", "2026-11-05", "18:20", "Coil Storage Yard", "Crane Spotter",
                 "At 18:20 on 2026-11-05 evening shift in the Coil Storage Yard, an overhead crane load drifted sideways during rapid trolley braking and nearly brushed a spotter. No injury.",
                 "overhead crane load drifted sideways during rapid trolley braking", False),
                ("Night", "2026-11-07", "03:10", "Billet Yard East", "Slinger",
                 "On 2026-11-07 at 03:10 night shift at Billet Yard East, a lifted bundle swung over the pedestrian walkway while the warning horn failed to sound. Slinger moved away unharmed.",
                 "lifted bundle swung over the pedestrian walkway", False),
                ("Morning", "2026-11-10", "11:15", "Ladle Bay 1", "Floor Helper",
                 "On 2026-11-10 at 11:15 morning shift in Ladle Bay 1, an empty ladle hook swung sharply when lifted off-centre and nearly struck a floor helper. No injury reported.",
                 "empty ladle hook swung sharply when lifted off-centre", False),
                ("Evening", None, "20:05", "Heavy Plate Bay", "Material Handler",
                 "At 20:05 during evening shift in Heavy Plate Bay, a plate stack swayed during hoist start and passed close to a material handler. No injury.",
                 "plate stack swayed during hoist start", False),
                ("Night", "2026-11-14", None, "Dispatch Crane Aisle", "Loader",
                 "On 2026-11-14 night shift in Dispatch Crane Aisle, a crane-carried coil swung due to uneven sling tension, forcing a loader to step back quickly. No injury.",
                 "crane-carried coil swung due to uneven sling tension", False),
            ],
        },
        # 3. Structural / housekeeping hazard - Unsecured floor grating (recurs Morning, Evening, Night)
        {
            "observed_hazard": "Unsecured floor grating",
            "hazard_category": "Structural / housekeeping hazard",
            "notes": [
                ("Morning", "2026-11-03", "07:45", "Scale Pit Walkway", "Fitter",
                 "On 2026-11-03 at 07:45 morning shift, a fitter's boot caught on a loose steel floor grating above the Scale Pit Walkway because two anchor clips were missing. No injury.",
                 "loose steel floor grating above the Scale Pit Walkway because two anchor clips were missing", False),
                ("Evening", "2026-11-06", "17:35", "Cooling Bed Trench", "Welder",
                 "At 17:35 on 2026-11-06 evening shift, a welder stepped onto an unbolted trench cover near the Cooling Bed Trench which tilted under weight. Worker steadied himself; no injury.",
                 "unbolted trench cover near the Cooling Bed Trench which tilted under weight", False),
                ("Night", "2026-11-11", "00:40", "Pickling Line Drain", "Shift Chemist",
                 "On 2026-11-11 at 00:40 night shift, a shift chemist nearly tripped into the Pickling Line Drain when a rusted grating panel shifted underfoot. No injury reported.",
                 "rusted grating panel shifted underfoot", False),
                ("Morning", None, "09:55", "Blast Furnace Walkway 3", "Helper",
                 "At 09:55 morning shift on Blast Furnace Walkway 3, a helper noticed a missing clamp on floor grating that rocked when stepped on. No injury.",
                 "missing clamp on floor grating that rocked when stepped on", False),
                ("Night", "2026-11-16", "04:15", "Sinter Plant Conveyor Deck", "Patrol Guard",
                 "On 2026-11-16 at 04:15 night shift on Sinter Plant Conveyor Deck, a patrol guard tripped slightly over a raised grating edge with no barricade tape. No injury.",
                 "raised grating edge with no barricade tape", False),
            ],
        },
        # 4. Mechanical / machine guarding - Missing or open machine guard (recurs Morning, Evening, Night)
        {
            "observed_hazard": "Missing machine guard",
            "hazard_category": "Mechanical / machine guarding",
            "notes": [
                ("Morning", "2026-11-04", "10:20", "Wire Rod Shearing Unit", "Machine Operator",
                 "On 2026-11-04 at 10:20 morning shift at Wire Rod Shearing Unit, an operator noticed the belt drive guard was left open after routine inspection while the motor was idling. No injury.",
                 "belt drive guard was left open after routine inspection", False),
                ("Evening", "2026-11-08", "15:50", "Lathe Bay Machine 7", "Machinist",
                 "At 15:50 on 2026-11-08 evening shift at Lathe Bay Machine 7, a machinist's sleeve came close to an exposed rotating chuck because the interlock shield had been removed. No injury.",
                 "exposed rotating chuck because the interlock shield had been removed", False),
                ("Night", "2026-11-12", "23:30", "Straightener Line 2", "Operator",
                 "On 2026-11-12 at 23:30 night shift at Straightener Line 2, an operator spotted a missing side safety cover over the pinch rollers before starting feed. No injury.",
                 "missing side safety cover over the pinch rollers", False),
                ("Morning", "2026-11-15", "08:50", "Grinding Station 3", "Grinder",
                 "On 2026-11-15 at 08:50 morning shift at Grinding Station 3, a spark shield was missing on Grinder 3 during test run, sending sparks near the operator's visor. No injury.",
                 "spark shield was missing on Grinder 3", False),
                ("Evening", None, None, "Roll Turning Shop", "Trainee",
                 "During evening shift in Roll Turning Shop, a trainee reached near an unguarded coupling that lacked its yellow protective cage. Supervisor halted work; no injury.",
                 "unguarded coupling that lacked its yellow protective cage", False),
            ],
        },
        # 5. Electrical hazard - Exposed or loose cable (recurs Morning, Evening, Night)
        {
            "observed_hazard": "Exposed electrical cable",
            "hazard_category": "Electrical hazard",
            "notes": [
                ("Morning", "2026-11-05", "07:20", "Welding Booth 6", "Fabricator",
                 "On 2026-11-05 at 07:20 morning shift at Welding Booth 6, a fabricator found frayed insulation exposing copper strands on a 440V welding lead lying in a damp spot. No shock or injury.",
                 "frayed insulation exposing copper strands on a 440V welding lead", False),
                ("Evening", "2026-11-09", "18:45", "MCC Panel Corridor", "Electrician",
                 "At 18:45 on 2026-11-09 evening shift in MCC Panel Corridor, an electrician observed a loose junction box cover with hanging live wire leads near eye level. No injury.",
                 "loose junction box cover with hanging live wire leads", False),
                ("Night", "2026-11-13", "01:55", "Caster Runout Table", "Maintenance Tech",
                 "On 2026-11-13 at 01:55 night shift at Caster Runout Table, a maintenance tech noticed a pinched portable floodlight cable sparking lightly against a metal rail. Isolated immediately; no injury.",
                 "pinched portable floodlight cable sparking lightly against a metal rail", False),
                ("Morning", "2026-11-17", "11:40", "Substation Annex", "Apprentice",
                 "On 2026-11-17 at 11:40 morning shift in Substation Annex, an apprentice nearly stepped onto an unshielded temporary extension cord routed across the doorway. No injury.",
                 "unshielded temporary extension cord routed across the doorway", False),
                ("Evening", "2026-11-19", "21:10", "Scrap Cutting Yard", "Gas Cutter",
                 "At 21:10 on 2026-11-19 evening shift in Scrap Cutting Yard, a heavy power cable had crushed outer sheathing where a cart rolled over it. No injury reported.",
                 "crushed outer sheathing where a cart rolled over it", False),
            ],
        },
        # 6. Mobile equipment / forklift hazard - Blind-spot near miss (recurs Morning, Evening, Night)
        {
            "observed_hazard": "Forklift blind-spot near miss",
            "hazard_category": "Mobile equipment / forklift hazard",
            "notes": [
                ("Morning", "2026-11-06", "09:10", "Packaging & Dispatch Gate", "Storekeeper",
                 "On 2026-11-06 at 09:10 morning shift at Packaging & Dispatch Gate, a reversing forklift with an obstructed rear view nearly struck a storekeeper walking out of the aisle. No injury.",
                 "reversing forklift with an obstructed rear view nearly struck a storekeeper", False),
                ("Evening", "2026-11-10", "17:05", "Warehouse Bay 3", "Forklift Driver",
                 "At 17:05 on 2026-11-10 evening shift in Warehouse Bay 3, a forklift braked abruptly at a blind corner when a pedestrian stepped past stacked pallets without a convex mirror check. No injury.",
                 "forklift braked abruptly at a blind corner when a pedestrian stepped past stacked pallets", False),
                ("Night", "2026-11-15", "03:40", "Raw Material Shed", "Loader",
                 "On 2026-11-15 at 03:40 night shift in Raw Material Shed, a loader narrowly avoided a battery pallet truck whose headlight was dim in the poorly lit bay. No injury.",
                 "battery pallet truck whose headlight was dim in the poorly lit bay", False),
                ("Morning", "2026-11-18", "08:05", "Dispatch Loading Dock", "Supervisor",
                 "On 2026-11-18 at 08:05 morning shift at Dispatch Loading Dock, a forklift carrying high crates entered the pedestrian lane without sounding its horn. No collision or injury.",
                 "forklift carrying high crates entered the pedestrian lane without sounding its horn", False),
                ("Night", None, "02:15", "Finished Goods Aisle 2", "Checker",
                 "At 02:15 night shift in Finished Goods Aisle 2, a checker had to jump aside as a reach truck rounded the rack corner too fast. No injury.",
                 "reach truck rounded the rack corner too fast", False),
            ],
        },
        # 7. Thermal / molten splash hazard - Hot slag / metal splash (recurs Morning, Evening, Night)
        {
            "observed_hazard": "Hot slag splash",
            "hazard_category": "Thermal / molten splash hazard",
            "notes": [
                ("Morning", "2026-11-07", "10:45", "Blast Furnace Cast House", "Furnace Helper",
                 "On 2026-11-07 at 10:45 morning shift in Blast Furnace Cast House, small droplets of hot slag splashed over the runner lip near a helper wearing full aluminised PPE. No burn or injury.",
                 "small droplets of hot slag splashed over the runner lip", False),
                ("Evening", "2026-11-11", "19:30", "SMS Converter Platform", "Teeming Operator",
                 "At 19:30 on 2026-11-11 evening shift on SMS Converter Platform, molten sparks sprayed during tapping when damp scrap was charged, landing near the safety barrier. No injury.",
                 "molten sparks sprayed during tapping when damp scrap was charged", False),
                ("Night", "2026-11-16", "00:55", "Continuous Caster Mold Deck", "Strand Operator",
                 "On 2026-11-16 at 00:55 night shift on Continuous Caster Mold Deck, hot scale popped from the mold face toward a strand operator standing behind the heat shield. No injury.",
                 "hot scale popped from the mold face", False),
                ("Morning", "2026-11-20", "06:50", "Electric Arc Furnace Bay", "Melter",
                 "On 2026-11-20 at 06:50 morning shift in Electric Arc Furnace Bay, slag overflowed slightly from the slag pot rim near the walkway chain. Area cleared; no injury.",
                 "slag overflowed slightly from the slag pot rim", False),
            ],
        },
        # 8. Airborne dust / fume hazard - Dust or fume accumulation (recurs Morning, Evening, Night)
        {
            "observed_hazard": "Dust and fume accumulation",
            "hazard_category": "Airborne dust / fume hazard",
            "notes": [
                ("Morning", "2026-11-08", "08:35", "Pickling Tank Line 2", "Line Operator",
                 "On 2026-11-08 at 08:35 morning shift at Pickling Tank Line 2, acid mist escaped past a partially open exhaust hood causing brief throat irritation before the operator stepped back. No medical treatment required.",
                 "acid mist escaped past a partially open exhaust hood", False),
                ("Evening", "2026-11-13", "16:20", "Sinter Crusher House", "Dust Collector Attendant",
                 "At 16:20 on 2026-11-13 evening shift in Sinter Crusher House, heavy iron ore dust plumed around conveyor transfer chute 4 when a side skirt seal detached. No injury.",
                 "heavy iron ore dust plumed around conveyor transfer chute 4 when a side skirt seal detached", False),
                ("Night", "2026-11-18", "03:05", "Galvanizing Line Entry", "Chemist",
                 "On 2026-11-18 at 03:05 night shift at Galvanizing Line Entry, welding fumes accumulated near the strip joiner because the local extraction fan was switched off. No injury.",
                 "welding fumes accumulated near the strip joiner because the local extraction fan was switched off", False),
                ("Evening", "2026-11-21", "20:40", "Lime Kiln Baghouse", "Attendant",
                 "At 20:40 on 2026-11-21 evening shift at Lime Kiln Baghouse, fine lime dust drifted across the inspection stairs after a hopper hatch latch loosened. No injury.",
                 "fine lime dust drifted across the inspection stairs after a hopper hatch latch loosened", False),
            ],
        },
        # 9. Ambiguous / unconfirmed hazard (deliberately vague notes to test no-hallucination!)
        {
            "observed_hazard": "Ambiguous observation",
            "hazard_category": "Ambiguous / unconfirmed hazard",
            "notes": [
                ("Morning", "2026-11-09", None, "Conveyor Gallery 2", "Worker",
                 "On 2026-11-09 during morning shift, a worker reported a strange vibration near Conveyor Gallery 2.",
                 "strange vibration near Conveyor Gallery 2", None),
                ("Evening", None, "18:15", "Substation Exterior", "Guard",
                 "At 18:15 during the evening shift, a guard heard an abnormal clicking sound near the substation exterior fence.",
                 "abnormal clicking sound near the substation exterior fence", None),
                ("Night", "2026-11-14", "02:30", "Finishing Bay", "Operator",
                 "On 2026-11-14 at 02:30 night shift, an operator felt a sudden draft of warm air near Finishing Bay door 3.",
                 "sudden draft of warm air near Finishing Bay door 3", None),
                (None, None, None, "Pump House Alley", "Technician",
                 "A technician noticed a faint burning odour while passing Pump House Alley.",
                 "faint burning odour while passing Pump House Alley", None),
                ("Morning", None, None, "Annealing Furnace Side", "Helper",
                 "During morning shift, a helper saw a puddle of clear liquid near the annealing furnace side wall.",
                 "puddle of clear liquid near the annealing furnace side wall", None),
            ],
        },
    ]

    # Expand across 110 total records with realistic variations, dates, times, shifts, and missing fields
    idx = 3
    zones = [
        "Rolling Mill Stand 1", "Rolling Mill Stand 3", "Blast Furnace Bay 2",
        "SMS Melt Shop", "Crane Bay 4", "Coil Yard North", "Pickling Line 1",
        "Compressor House B", "Packaging & Dispatch", "Raw Material Conveyor 2"
    ]
    roles = ["Operator", "Technician", "Rigger", "Fitter", "Helper", "Electrician", "Forklift Driver", "Inspector"]

    # First add all curated notes
    for group in templates:
        for shift, dt, tm, loc, who, note, evidence, inj in group["notes"]:
            inc_id = f"INC{idx:03d}"
            missing = []
            if dt is None:
                missing.append("Date")
            if tm is None:
                missing.append("Exact time")
            if shift is None:
                missing.append("Shift")
            if inj is None:
                missing.append("Injury status")
            if group["hazard_category"] == "Ambiguous / unconfirmed hazard":
                missing.append("Confirmed cause / hazard source")

            records.append({
                "incident_id": inc_id,
                "date": dt,
                "time": tm,
                "shift": shift,
                "location": loc,
                "raw_note": note,
                "gt": {
                    "who": who,
                    "shift": shift,
                    "date": dt,
                    "time": tm,
                    "location": loc,
                    "incident_type": "Safety observation" if group["hazard_category"] == "Ambiguous / unconfirmed hazard" else "Near miss",
                    "description": note.split(".")[0][:90],
                    "observed_hazard": group["observed_hazard"] if group["hazard_category"] != "Ambiguous / unconfirmed hazard" else "Unconfirmed observation",
                    "hazard_category": group["hazard_category"],
                    "explicitly_stated_cause": None if group["hazard_category"] == "Ambiguous / unconfirmed hazard" else evidence,
                    "possible_root_cause": None,
                    "injury_reported": inj,
                    "source_evidence": evidence,
                    "missing_information": missing,
                },
            })
            idx += 1

    # Generate remaining incidents up to 110 so we have rich multi-shift distribution
    scenario_generators = [
        ("Oil leakage", "Slip and trip hazard", "oil leaking from the gearbox onto the walkway",
         "During the {shift_l} shift{date_phrase}{time_phrase}, a {who_l} nearly slipped at {loc} due to oil leaking from the gearbox onto the walkway. No injury was reported."),
        ("Overhead crane load swing", "Crane & rigging hazard", "suspended coil swung sideways across the bay",
         "In the {shift_l} shift{date_phrase}{time_phrase} at {loc}, a {who_l} stepped back as a suspended coil swung sideways across the bay during lifting. No injury."),
        ("Unsecured floor grating", "Structural / housekeeping hazard", "unsecured floor grating shifted underfoot",
         "During {shift_l} shift{date_phrase}{time_phrase} near {loc}, a {who_l} stumbled when an unsecured floor grating shifted underfoot. No injury occurred."),
        ("Missing machine guard", "Mechanical / machine guarding", "missing safety guard over the drive belt",
         "At {loc} during {shift_l} shift{date_phrase}{time_phrase}, a {who_l} halted operations after spotting a missing safety guard over the drive belt. No injury reported."),
        ("Exposed electrical cable", "Electrical hazard", "damaged power cable with exposed conductors",
         "During {shift_l} shift{date_phrase}{time_phrase} in {loc}, a {who_l} noticed a damaged power cable with exposed conductors near the access ladder. No shock or injury."),
        ("Forklift blind-spot near miss", "Mobile equipment / forklift hazard", "forklift reversed at a blind junction without horn",
         "On {shift_l} shift{date_phrase}{time_phrase} at {loc}, a {who_l} narrowly avoided a collision when a forklift reversed at a blind junction without horn. No injury."),
        ("Hot slag splash", "Thermal / molten splash hazard", "hot slag droplets splashed onto the walkway edge",
         "During {shift_l} shift{date_phrase}{time_phrase} inside {loc}, a {who_l} observed hot slag droplets splashed onto the walkway edge behind the heat shield. No injury."),
        ("Dust and fume accumulation", "Airborne dust / fume hazard", "dense metallic dust cloud near the transfer chute",
         "In {loc} during {shift_l} shift{date_phrase}{time_phrase}, a {who_l} reported a dense metallic dust cloud near the transfer chute while ventilation lagged. No injury reported."),
        ("Wet / slippery floor", "Slip and trip hazard", "water pooling on the painted concrete floor",
         "During {shift_l} shift{date_phrase}{time_phrase} at {loc}, a {who_l} nearly lost footing because of water pooling on the painted concrete floor. No injury."),
        ("Unusual smell or noise", "Ambiguous / unconfirmed hazard", "unusual smell near the side wall",
         "During {shift_l} shift{date_phrase}{time_phrase} at {loc}, a {who_l} noticed an unusual smell near the side wall."),
    ]

    shifts = ["Morning", "Evening", "Night"]
    while idx <= 110:
        scen = scenario_generators[(idx - 1) % len(scenario_generators)]
        hazard, cat, evidence, tmpl = scen
        shift = shifts[(idx * 7) % 3]
        day = ((idx * 3) % 28) + 1
        dt = f"2026-11-{day:02d}" if idx % 5 != 0 else None
        hour_map = {"Morning": (6, 13), "Evening": (14, 21), "Night": (0, 5)}
        h0, h1 = hour_map[shift]
        hr = h0 + (idx % (h1 - h0 + 1))
        mn = (idx * 13) % 60
        tm = f"{hr:02d}:{mn:02d}" if idx % 4 != 0 else None
        loc = zones[idx % len(zones)]
        who = roles[idx % len(roles)]

        date_phrase = f" on {dt}" if dt else ""
        time_phrase = f" at {tm}" if tm else ""
        note = tmpl.format(
            shift_l=shift.lower(),
            date_phrase=date_phrase,
            time_phrase=time_phrase,
            who_l=who.lower(),
            loc=loc,
        )

        missing = []
        if dt is None:
            missing.append("Date")
        if tm is None:
            missing.append("Exact time")
        is_ambig = cat == "Ambiguous / unconfirmed hazard"
        if is_ambig:
            missing.extend(["Source of observation", "Injury status"])
        inj = None if is_ambig else False

        records.append({
            "incident_id": f"INC{idx:03d}",
            "date": dt,
            "time": tm,
            "shift": shift,
            "location": loc,
            "raw_note": note,
            "gt": {
                "who": who,
                "shift": shift,
                "date": dt,
                "time": tm,
                "location": loc,
                "incident_type": "Safety observation" if is_ambig else "Near miss",
                "description": note.split(".")[0][:95],
                "observed_hazard": hazard,
                "hazard_category": cat,
                "explicitly_stated_cause": None if is_ambig else evidence,
                "possible_root_cause": None,
                "injury_reported": inj,
                "source_evidence": evidence,
                "missing_information": missing,
            },
        })
        idx += 1

    return records


def write_outputs():
    records = build_incidents()

    # 1. Write CSV (input columns only — no ground truth leaked!)
    csv_path = DATA_DIR / "synthetic_incidents.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["incident_id", "date", "time", "shift", "location", "raw_note"])
        writer.writeheader()
        for r in records:
            writer.writerow({
                "incident_id": r["incident_id"],
                "date": r["date"] or "",
                "time": r["time"] or "",
                "shift": r["shift"] or "",
                "location": r["location"] or "",
                "raw_note": r["raw_note"],
            })

    # 2. Write Excel (.xlsx) if openpyxl is available
    xlsx_path = DATA_DIR / "synthetic_incidents.xlsx"
    try:
        import pandas as pd
        df = pd.read_csv(csv_path, keep_default_na=False)
        df.to_excel(xlsx_path, index=False, sheet_name="Synthetic_Incidents")
        print(f"Wrote {xlsx_path}")
    except Exception as exc:
        print(f"Skipping xlsx write for now ({exc}); will generate after openpyxl install.")

    # 3. Write SEPARATE ground_truth.json (35 stratified evaluation items across all categories & edge cases)
    # Stratified sample: include INC001, INC002, ambiguous cases, missing-date/time cases, and each hazard type across shifts
    gt_indices = [
        0, 1, 2, 3, 4, 8, 9, 10, 14, 15, 16, 19, 20, 21, 24, 25, 26,
        29, 30, 31, 34, 35, 38, 39, 41, 42, 43, 44, 45, 50, 58, 66, 75, 89, 99
    ]
    ground_truth_cases = []
    for i in gt_indices:
        rec = records[i]
        ground_truth_cases.append({
            "incident_id": rec["incident_id"],
            "raw_note": rec["raw_note"],
            "expected": {
                "incident_id": rec["incident_id"],
                **rec["gt"],
                "verification_status": "Pending supervisor review",
            },
        })

    gt_path = DATA_DIR / "ground_truth.json"
    with open(gt_path, "w", encoding="utf-8") as f:
        json.dump({
            "dataset_name": "SteelSync Ground Truth Evaluation Set",
            "warning": "RESTRICTED EVALUATION SET: Never expose expected outputs to the AI model at runtime or testing time.",
            "total_cases": len(ground_truth_cases),
            "cases": ground_truth_cases,
        }, f, indent=2)

    print(f"Generated {len(records)} synthetic incidents in {csv_path}")
    print(f"Generated {len(ground_truth_cases)} ground-truth test cases in {gt_path}")


if __name__ == "__main__":
    write_outputs()

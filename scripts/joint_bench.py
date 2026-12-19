"""Prepare and evaluate an external J2 bench record. No drive or hardware I/O."""
import argparse
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
from statistics import fmean, stdev

import bench_measurements as measurements
import joint_bearings_holding as holding
import robot_revision
import robot_spec
from manual_workflow_cli import output_path


DIRECTIONS = ("increasing", "decreasing")
SETUP_TEXT = ("evidence", "run_id", "operator", "recorded_at", "fixture_id", "actuator_serial",
              "angle_datum", "angle_instrument_and_calibration", "tip_instrument_and_calibration",
              "force_instrument_and_calibration", "lever_instrument_and_calibration")
RESOLUTIONS = ("angle_resolution_deg", "tip_resolution_mm", "force_resolution_n")
MEASUREMENTS = ("start_deg", "free_deg", "free_tip_mm", "low_n", "low_deg", "low_tip_mm",
                "high_n", "high_deg", "high_tip_mm", "returned_deg", "returned_tip_mm")


def plan():
    """Bind the zero-pose shoulder and registered plate interfaces to the reviewed revision."""
    source = holding.load_source()
    model = holding.Model(source)
    revision = robot_revision.resolve_robot_revision(
        "arm_nobrake@R0", source_sha256=source["source_refs"]["robot"]["sha256"])
    index = model.ids.index("J2_Shoulder")
    joint = model.joints[index]
    drive = next(a for a in model.robot["services"]["actuators"] if a["joint"] == joint["id"])
    vendor = model.library["parts"][drive["part"]]
    sections = {}
    for part in (model.housings[index], model.outputs[index]):
        section = part["section"]
        plate = model.plates[part["body"] + "_plate"]
        if (part["part"] != drive["part"] or part["actuator"] != drive["id"]
                or plate["frame"] != part["frame"] or plate["part"] != drive["part"]):
            raise ValueError("Shoulder and plate interfaces disagree")
        interface = vendor["interfaces"][section]
        sections[section] = {
            "plate": plate["body"],
            "link": part["owner"],
            "outer_radius_mm": plate["outer_radius_mm"],
            "clearance_radius_mm": plate["clearance_radius_mm"],
            "thickness_mm": robot_spec.evaluate(plate["thickness_mm"], model.parameters),
            "bolt_circle_mm": interface["bolt_circle_mm"],
            "hole_centres_mm": interface["hole_centres_mm"],
            "clearance_hole_mm": interface["plate_clearance_diameter_mm"],
            "locating_centres_mm": interface.get("locating_hole_centres_mm", []),
            "vendor_thread": interface["vendor_thread"],
            "face_to_usable_thread_end_min_mm": round(interface["fastener_stack_analysis"][
                "minimum_measured_face_to_usable_thread_end_mm"], 6),
        }
    output = model.outputs[index]["frame"]
    arm = holding.sub(model.origins[index + 1], model.origins[index])
    files = (holding.SOURCE, Path(holding.__file__), Path(robot_revision.__file__),
             Path(measurements.__file__), Path(__file__))
    return {
        "source_files_sha256": {f.relative_to(holding.ROOT).as_posix(): holding.sha(f) for f in files},
        "robot_revision": revision.alias, "revision_sha256": revision.revision_sha256,
        "joint": joint["id"], "actuator": drive["id"], "part": drive["part"],
        "limits_deg": joint["limits_deg"], "axis": model.axes[index],
        "joint_origin_mm": model.origins[index],
        "output_face_origin_mm": [robot_spec.evaluate(x, model.parameters) for x in output["origin"]],
        "nominal_elbow_radius_mm": holding.norm(holding.cross(arm, model.axes[index])),
        "sections": sections, "manufacturing_released": False,
    }


def schematic(p):
    """Draw the force and measurement stations with the two registered patterns."""
    labels = {"housing": "Gehäuse", "output": "Abtrieb"}
    panels = []
    for (name, plate), x in zip(p["sections"].items(), (170, 660)):
        radius = plate["outer_radius_mm"]
        pattern = "".join(
            f'<circle cx="{a}" cy="{-b}" r="{plate["clearance_hole_mm"]/2}" fill="#26586a"/>'
            for a, b in plate["hole_centres_mm"])
        pins = "".join(f'<path d="M{a-2} {-b}h4 M{a} {-b-2}v4" stroke="#af4d24" stroke-width="1"/>'
                       for a, b in plate["locating_centres_mm"])
        panels.append(f"""
        <g transform="translate({x},515)">
          <g transform="scale({90/radius})" stroke="#26586a" stroke-width="0.35" fill="#e1eff0">
            <circle r="{radius}"/><circle r="{plate["clearance_radius_mm"]}" fill="white"/>
            <circle r="{plate["bolt_circle_mm"]/2}" fill="none" stroke-dasharray="2 2"/>
            {pattern}{pins}
          </g>
          <text x="112" y="-56" font-weight="bold">{labels[name]} · {plate["plate"]}</text>
          <text x="112" y="-20">Ø {2*radius:g} × {plate["thickness_mm"]:g} mm</text>
          <text x="112" y="12">{len(plate["hole_centres_mm"])} × {plate["vendor_thread"]} · Lochkreis Ø {plate["bolt_circle_mm"]:g} mm</text>
          <text x="112" y="44">Durchgang Ø {plate["clearance_hole_mm"]:g} mm</text>
        </g>""")
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="740" viewBox="0 0 1120 740">
    <title>J2 · Schultergelenk und externer Messaufbau</title>
    <rect width="1120" height="740" fill="#fff"/>
    <g font-family="sans-serif" fill="#163642" font-size="18">
      <text x="60" y="50" font-size="29" font-weight="bold">J2 · Messaufbau am Schultergelenk</text>
      <text x="60" y="84">{p["part"]} · {p["robot_revision"]} · Maße in mm · schematisch</text>
      <rect x="60" y="112" width="1000" height="275" rx="14" fill="#f1f6f7"/>
      <path d="M215 227H825" stroke="#325f6a" stroke-width="26"/>
      <circle cx="215" cy="227" r="52" fill="#fff" stroke="#325f6a" stroke-width="6"/>
      <circle cx="215" cy="227" r="9" fill="#325f6a"/>
      <text x="95" y="150">Externer Winkel am Abtrieb</text>
      <path d="M215 160V175 M215 291V340 M825 261V340 M215 326H825" stroke="#325f6a" stroke-width="2"/>
      <text x="345" y="310">r · gemessener wirksamer Hebelarm</text>
      <text x="329" y="361">J2–J3 im Modell radial {p["nominal_elbow_radius_mm"]:g} mm</text>
      <path d="M825 137V207" stroke="#af4d24" stroke-width="4"/>
      <path d="M815 193L825 213L835 193Z" fill="#af4d24"/>
      <text x="500" y="158" fill="#af4d24">Tangentialkraft F am Messpunkt</text>
      <path d="M825 227H992 M847 210V260" stroke="#af4d24" stroke-width="2" stroke-dasharray="6 4"/>
      <text x="861" y="260">Weg am Ende</text>
      <text x="861" y="286">des Hebels</text>
      {''.join(panels)}
      <text x="60" y="646">Kreuze markieren die Zentrierhülsen. Beide Ansichten verwenden den registrierten Servorahmen.</text>
      <path d="M60 670H1060" stroke="#ccc"/>
      <text x="60" y="709" fill="#af4d24">Messplanung · Keine Bohrschablone oder Fertigungsfreigabe. Gewindetiefen und Aufbau am Muster prüfen.</text>
    </g></svg>
"""


def template(cycles):
    if type(cycles) is not int or cycles < 2:
        raise ValueError("Sample standard deviation requires at least two cycles")
    return {"format": "solidcraftbot.j2-measurements/1", "plan": plan(), "cycles": cycles,
            "setup": dict.fromkeys((*SETUP_TEXT, *RESOLUTIONS, "lever_mm", "target_deg")),
            "trials": [{"cycle": cycle, "approach": direction, **dict.fromkeys(MEASUREMENTS)}
                       for cycle in range(1, cycles + 1) for direction in DIRECTIONS]}


def trial(row, setup, limits):
    for name in MEASUREMENTS:
        value = measurements.numeric(row[name], name)
        if name.endswith("_deg") and not limits[0] <= value <= limits[1]:
            raise ValueError(f"{name} outside the J2 model range")
    sign = 1 if row["approach"] == "increasing" else -1
    if any(sign * (end - row["start_deg"]) <= 0 for end in (setup["target_deg"], row["free_deg"])):
        raise ValueError("Starting angle inconsistent with recorded approach")
    force = row["high_n"] - row["low_n"]
    angle = row["high_deg"] - row["low_deg"]
    travel = row["high_tip_mm"] - row["low_tip_mm"]
    if row["low_n"] <= 0:
        raise ValueError("A positive preload is required")
    for delta, resolution in zip((angle, travel, force), RESOLUTIONS):
        if delta > 0 and math.isfinite(delta) and (delta >= setup[resolution]
                                                  or math.isclose(delta, setup[resolution])):
            continue
        raise ValueError("Two positive load levels and resolved positive deflections required")
    torque = force * setup["lever_mm"] / 1000
    if not 0 < torque < math.inf or math.radians(angle) == 0:
        raise ValueError("Unusable moment or angular deflection")
    return {"cycle": row["cycle"], "approach": row["approach"],
            "position_error_deg": row["free_deg"] - setup["target_deg"],
            "torque_increment_nm": torque, "external_deflection_deg": angle, "tip_deflection_mm": travel,
            "angular_stiffness_nm_per_rad": torque / math.radians(angle),
            "tip_stiffness_n_per_mm": force / travel,
            "return_shift_deg": row["returned_deg"] - row["free_deg"],
            "return_shift_mm": row["returned_tip_mm"] - row["free_tip_mm"]}


def analyze(raw):
    record = measurements.read_record(raw)
    if not isinstance(record, dict) or not isinstance(record.get("trials"), list):
        raise ValueError("Expected trial list")
    rows = record["trials"]
    cycles = record.get("cycles")
    if type(cycles) is not int or len(rows) != cycles * 2:
        raise ValueError("Incomplete bidirectional series")
    expected = template(cycles)
    if (record.keys() != expected.keys() or record["format"] != expected["format"]
            or robot_revision.canonical_sha256(record["plan"]) != robot_revision.canonical_sha256(expected["plan"])):
        raise ValueError("Changed bench plan or source revision")
    setup = record["setup"]
    if not isinstance(setup, dict) or setup.keys() != expected["setup"].keys():
        raise ValueError("Expected complete setup record")
    for key in SETUP_TEXT:
        if not isinstance(setup[key], str) or not setup[key].strip():
            raise ValueError(f"Missing {key}")
    if (setup["evidence"] not in ("operator_recorded", "synthetic")
            or datetime.fromisoformat(setup["recorded_at"]).tzinfo is None):
        raise ValueError("Declare evidence and a timestamp with time zone")
    if any(measurements.numeric(setup[key], key) <= 0 for key in (*RESOLUTIONS, "lever_mm")):
        raise ValueError("Positive instrument resolutions and measured lever required")
    low, high = record["plan"]["limits_deg"]
    if not low < measurements.numeric(setup["target_deg"], "target_deg") < high:
        raise ValueError("Both approach directions must fit within the model range")

    pairs = {}
    results = []
    for row in rows:
        if (not isinstance(row, dict) or row.keys() != expected["trials"][0].keys()
                or type(row["cycle"]) is not int or not 1 <= row["cycle"] <= cycles
                or row["approach"] not in DIRECTIONS):
            raise ValueError("Invalid trial fields or identity")
        key = (row["cycle"], row["approach"])
        if key in pairs:
            raise ValueError("Duplicate approach in one cycle")
        pairs[key] = row
        results.append(trial(row, setup, (low, high)))

    def series(field, direction):
        return [pairs[i, direction][field] for i in range(1, cycles + 1)]

    metrics = {}
    for unit, field in (("deg", "free_deg"), ("mm", "free_tip_mm")):
        up, down = (series(field, direction) for direction in DIRECTIONS)
        offsets = [a - b for a, b in zip(up, down)]
        metrics[unit] = {"paired_reversal": offsets, "signed_mean_reversal": fmean(offsets),
                         "mean_absolute_reversal": fmean(map(abs, offsets)),
                         "repeatability_sample_sd": dict(zip(DIRECTIONS, (stdev(up), stdev(down))))}
    return {"format": "solidcraftbot.j2-observations/1", "setup": setup, "cycles": cycles,
            "raw_sha256": hashlib.sha256(raw).hexdigest(), "plan": record["plan"],
            "trials": results,
            "unloaded_external_measurements": metrics, "acceptance_limits": None,
            "physical_execution_verified": False, "manufacturing_released": False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    prepare = modes.add_parser("template")
    prepare.add_argument("path", type=Path)
    prepare.add_argument("--cycles", type=int, default=3)
    evaluate = modes.add_parser("analyze")
    evaluate.add_argument("path", type=Path)
    evaluate.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.mode == "template":
            document = template(args.cycles)
            dest = args.path
        else:
            document = analyze(args.path.read_bytes())
            dest = args.out
        dest = output_path(dest)
        if dest.suffix != ".json" or dest.exists():
            raise ValueError("Choose a new JSON file in exports/")
        content = json.dumps(document, indent=2, allow_nan=False) + "\n"
        if args.mode == "template":
            with output_path(dest.with_suffix(".svg")).open("x", encoding="utf-8") as handle:
                handle.write(schematic(document["plan"]))
        with dest.open("x", encoding="utf-8") as handle:
            handle.write(content)
        print(dest)
    except (OSError, ValueError, ArithmeticError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()

# client/automotive_api_client.py

import json
import urllib.request
import urllib.error

import FreeCAD as App


API_URL = "http://127.0.0.1:8000/workflow/run"


class AutomotiveAPIClient:
    """
    Client minimal pour appeler l'API FastAPI automotive_ai_platform.
    """

    def __init__(self, api_url=API_URL):
        self.api_url = api_url

    def run_vehicle_workflow(self):
        payload = {
           "request_id": "REQ-FREECAD-STEERING-COLUMN-V1",
           "user_goal": "Créer une architecture SUV compact DS4 avec profil ergonomique, loi de confort Hx, mannequin conducteur H50 Fx, colonne de direction, volant, vision avant, vision arrière, lignes de style, surfaces avancées et script FreeCAD",
            "target_agent": None,
            "vehicle_context": {
                "vehicle_type": "SUV compact",
                "overall_length_mm": 4400,
                "overall_width_mm": 1850,
                "overall_height_mm": 1650,
                "wheelbase_mm": 2700,
                "line_plancher_z_mm": 100.0,
                "line_plancher_y_mm": -390.0,
                "line_plancher_x_min_mm": 691.545,
                "line_plancher_x_max_mm": 1142.088,
                "aa27_talon_sol_vodm_mm": 311.496,
                "steering_wheel_diameter_mm": 370.0,
                "column_outer_diameter_mm": 42.0,
                "column_inner_diameter_mm": 30.0,
                "steering_depth_adjustment_mm": 60.0,
                "steering_height_adjustment_mm": 45.0,
                
                "steering_bc_angle_deg": 59.0,
                "steering_lower_joint_ratio_on_wheel_to_pinion": 0.45,
                "target_column_angle_deg": 63.0,
                "target_column_length_mm": 340.0,
                "intermediate_shaft_angle_deg": 18.0,
                "intermediate_shaft_length_mm": 380.0,
                "front_track_mm": 1580.0,
                "vehicle_coordinate_mode": "front_axle_origin",
                "front_axle_x_mm": 0.0,
                "front_overhang_mm": 884.0,

                "rack_x_offset_from_front_axle_mm": -120.0,
                "rack_z_mm": 180.0,
                "rack_length_mm": 1598.0,
 
                "pinion_y_mm": -330.0,
                "pinion_diameter_mm": 45.0,
                "pinion_input_rear_offset_mm": 80.0,
                "pinion_input_z_offset_mm": 130.0,

                "steering_lower_joint_ratio_on_wheel_to_pinion": 0.55,
                "front_track_mm": 1580.0,
                "wheel_radius_mm": 340.0,
                "vodm_ground_z": -211.496,
                
                "rack_bar_diameter_mm": 28.0,
                "rack_inner_joint_span_mm": 700.0,
                "rack_position_mode": "from_front_wheels",
                "rack_x_from_front_wheel_center_mm": 120.0,
                "rack_z_from_wheel_center_mm": -170,
                "rack_y_center_mm": 0.0,

                "rack_housing_diameter_mm": 55.0,
                "rack_bar_diameter_mm": 28.0,            

                "steering_ab_length_mm": 390,
                "steering_ab_angle_deg": 18,
                "steering_ab_x_sign": -1.0,
                "steering_ab_z_sign": -1.0,
                "steering_reference_scale": 1.0,
                "pinion_to_rack_z_offset_mm": 90.0,
                
                "steering_arm_x_offset_from_wheel_center_mm": -80.0,
                "steering_arm_y_inboard_offset_mm": 120.0,
                "steering_arm_z_offset_from_rack_mm": 0.0,

                "tie_rod_outer_z_offset_mm": 0.0,

                "rack_ratio": 18.0,
                "steering_total_turns": 2.8,
                "max_wheel_angle_deg": 35.0,
                
                "confort_avant": {
                "mannequin_50_REFERENCE": 129.711
                },
                "driver_y_mm": -355.0,
                "hx": {
                    "x": 1200,
                    "y": -355,
                    "z": 420
                },
                "aa27_talon_sol_vodm_mm": 311.496,
                "vodm_ground_z": 0.0,
                "roof_z_mm": 1450,
                "mannequin": "H50"
            },
            "technical_context": {
                "target_software": "FreeCAD",
                "execution_mode": "workbench_command"
            },
            "files_context": [],
            "expected_output": "vehicle_architecture_with_cad_script"
        }

        data = json.dumps(payload).encode("utf-8")

        request = urllib.request.Request(
            self.api_url,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST"
        )

        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                response_data = response.read().decode("utf-8")
                return json.loads(response_data)

        except urllib.error.URLError as error:
            App.Console.PrintError(
                "[AutomotiveAI] Erreur API : {}\n".format(error)
            )
            return None

    @staticmethod
    def extract_cad_code(workflow_result):
        if not workflow_result:
            return None

        for agent_result in workflow_result.get("agents", []):
            if agent_result.get("agent_name") == "CADAgent":
                data = agent_result.get("data", {})
                return data.get("generated_code")

        return None
def run_fem_analysis(force=1000):
    young_modulus = 210000  # MPa
    deformation = force / young_modulus
    return deformation

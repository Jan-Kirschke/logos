from orchestrator.pipeline import Orchestrator

orc = Orchestrator()

# Neue Fakten, die das System erforschen, verifizieren und abspeichern soll:
claims = [
    "Ist die Erde eine Scheibe?",
    "Nutzen Fledermäuse Echolokation?",
    "Atmen Blauwale Sauerstoff?"
]

for claim in claims:
    print(f"\n[System] Analysiere: '{claim}'...")
    ans = orc.ask(claim)
    print(f"[System] Antwort: {ans.verdict.human_answer}")
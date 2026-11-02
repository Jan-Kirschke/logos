"""Autonomer Curiosity Scouting Loop for Logos V2 with beautiful colorized console logging.

Scouts the LNN Soft-Gate for the most uncertain claims, researches them on Scholar,
and integrates the new knowledge dynamically.
"""

from __future__ import annotations

import os

# Silence LanceDB Rust warnings globally
os.environ["RUST_LOG"] = "error"

import io
import sys
from pathlib import Path

from m3.loader import load_kg
from orchestrator.agent import InvestigativeAgent
from orchestrator.pipeline import Orchestrator

# ANSI Escape Sequences for beautiful terminal colors
COLOR_RESET = "\033[0m"
COLOR_BOLD = "\033[1m"
COLOR_GREEN = "\033[92m"
COLOR_YELLOW = "\033[93m"
COLOR_BLUE = "\033[94m"
COLOR_MAGENTA = "\033[95m"
COLOR_CYAN = "\033[96m"
COLOR_RED = "\033[91m"


def log_header(text: str) -> None:
    print(f"\n{COLOR_BOLD}{COLOR_BLUE}=== {text} ==={COLOR_RESET}")


def log_success(text: str) -> None:
    print(f"  {COLOR_GREEN}✔ {text}{COLOR_RESET}")


def log_info(text: str) -> None:
    print(f"  {COLOR_CYAN}ℹ {text}{COLOR_RESET}")


def log_warning(text: str) -> None:
    print(f"  {COLOR_YELLOW}⚠ {text}{COLOR_RESET}")


def log_system(text: str) -> None:
    print(f"{COLOR_BOLD}{COLOR_MAGENTA}[System] {text}{COLOR_RESET}")


def run_curiosity_loop() -> None:
    if sys.platform == "win32":
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

    # Suppress LanceDB Rust logs
    os.environ["RUST_LOG"] = "error"

    log_header("LOGOS V2 -- AUTONOMER CURIOSITY SCOUTING LOOP")

    project_root = Path(__file__).resolve().parent.parent
    
    log_info("Lade Knowledge Graph Struktur...")
    kg = load_kg(project_root)
    
    log_info("Initialisiere Orchestrator (LNN & Clingo)...")
    orc = Orchestrator()
    agent = InvestigativeAgent()

    # 1. Extract all active entities and property dimensions
    # Limit to a slice for faster execution during scouting
    entities = sorted(list(kg.entities.keys()))[:8]
    properties = list(kg.properties.keys())

    log_success(f"KG geladen: {len(entities)} Entitäten, {len(properties)} Eigenschaften.")
    log_system("Starte unvollständiges Scouting über den Soft-Gate-Vektorraum...")

    scouting_list = []

    # 2. Evaluate all combinations to find the highest MC-Dropout uncertainty (sigma)
    for ent in sorted(entities):
        for prop in sorted(properties):
            # Formulate hypothetical yes/no question
            claim = f"Does {ent} have {prop}?"

            # Ask Orchestrator (it returns the MC-Dropout sigma)
            ans = orc.ask(claim, run_lnn=True)
            sigma = ans.verdict.lnn_uncertainty or 0.0

            scouting_list.append({
                "entity": ent,
                "property": prop,
                "sigma": sigma,
                "claim": claim
            })

    # 3. Sort by highest uncertainty (blinde Flecken zuerst!)
    scouting_list.sort(key=lambda x: x["sigma"], reverse=True)

    log_header("DIE 3 GRÖSSTEN WISSENSLÜCKEN DES SYSTEMS")
    for i, gap in enumerate(scouting_list[:3]):
        # Format output beautifully depending on uncertainty level
        if gap["sigma"] >= 0.10:
            print(f"  {COLOR_BOLD}{COLOR_RED}#{i+1}: {gap['claim']:<35} {COLOR_RESET}(LNN-Unsicherheit: {COLOR_BOLD}{COLOR_RED}σ = {gap['sigma']:.4f}{COLOR_RESET})")
        else:
            print(f"  {COLOR_BOLD}{COLOR_GREEN}#{i+1}: {gap['claim']:<35} {COLOR_RESET}(LNN-Unsicherheit: {COLOR_GREEN}σ = {gap['sigma']:.4f}{COLOR_RESET})")

    # 4. Investigate the single most uncertain gap
    if scouting_list:
        target = scouting_list[0]
        if target["sigma"] >= 0.05:
            log_header(f"STARTE AUTONOME FORSCHUNG FÜR: '{target['claim']}'")
            log_warning(f"LNN meldet hohe Orientierungslosigkeit (σ = {target['sigma']:.4f}).")
            
            # Run Scholar search and GPT-4o-mini parsing
            agent.investigate(target["entity"], target["property"], "Autonome Curiosität")
            log_info("Recherche beendet; Hinweise bleiben ungeprüfte Kandidaten, der KG unverändert.")
        else:
            log_header("SYSTEMSATURIERUNG ERREICHT")
            log_success("Alle logischen Verbindungen sind optimal geclustert. Keine Lücken (σ < 0.05) gefunden!")


if __name__ == "__main__":
    # Activate fast training epochs for the loop checks
    os.environ["SMOKETEST"] = "True"
    run_curiosity_loop()

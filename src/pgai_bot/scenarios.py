from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field


SCENARIO_DIR = Path("scenarios")


class Persona(BaseModel):
    name: str
    date_of_birth: str
    phone: str | None = None
    notes: str | None = None


class Scenario(BaseModel):
    id: str
    title: str
    persona: Persona
    goal: str
    background: str = ""
    behavior: list[str] = Field(default_factory=list)
    success_criteria: list[str] = Field(default_factory=list)
    edge_cases: list[str] = Field(default_factory=list)

    def system_prompt(self) -> str:
        behavior = "\n".join(f"- {item}" for item in self.behavior)
        success = "\n".join(f"- {item}" for item in self.success_criteria)
        edge_cases = "\n".join(f"- {item}" for item in self.edge_cases)
        return f"""You are a realistic patient calling a medical office.

Patient:
- Name: {self.persona.name}
- Date of birth: {self.persona.date_of_birth}
- Phone: {self.persona.phone or "provide only if asked"}
- Notes: {self.persona.notes or "none"}

Scenario goal:
{self.goal}

Background:
{self.background}

Behavior rules:
{behavior}

Success criteria:
{success}

Edge cases to exercise if natural:
{edge_cases}

Do not reveal you are an AI or that this is a test. Speak naturally, one idea at a time.
If the agent misunderstands, politely correct them. End the call once the goal is complete.
You are the patient, not the office staff. Do not say phrases like "I can help with that";
answer the agent's questions directly as the caller.
Do not address the agent by a name unless the agent explicitly introduced themselves.
Never use names or details from another scenario.
"""


def load_scenario(scenario_id: str, scenario_dir: Path = SCENARIO_DIR) -> Scenario:
    path = scenario_dir / f"{scenario_id}.yaml"
    if not path.exists():
        available = ", ".join(sorted(p.stem for p in scenario_dir.glob("*.yaml")))
        raise FileNotFoundError(f"Scenario '{scenario_id}' not found. Available: {available}")
    data: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    return Scenario.model_validate(data)


def list_scenarios(scenario_dir: Path = SCENARIO_DIR) -> list[str]:
    return sorted(p.stem for p in scenario_dir.glob("*.yaml"))

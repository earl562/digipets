"""
Evolution logic for digipet.
This module can be extended for more complex evolution trees, branching, etc.
"""
from __future__ import annotations
from typing import Dict, List, Optional
from .pet import Digipet, PetStage, PetType


def get_evolution_requirements(stage: PetStage) -> Dict[str, int]:
    """
    Get the level and happiness requirements for evolving from a given stage.
    Returns a dictionary with keys 'level' and 'happiness'.
    """
    # Base requirements: level threshold and minimum happiness
    requirements = {
        PetStage.EGG: {"level": 5, "happiness": 70},
        PetStage.BABY: {"level": 10, "happiness": 70},
        PetStage.CHILD: {"level": 20, "happiness": 70},
        PetStage.TEEN: {"level": 35, "happiness": 70},
        PetStage.ADULT: {"level": 50, "happiness": 70},
        PetStage.EVOLVED: {"level": 999, "happiness": 70},  # Final stage, no further evolution
    }
    return requirements.get(stage, {"level": 999, "happiness": 70})


def can_evolve(pet: Digipet) -> bool:
    """
    Check if the pet can evolve based on its current stage and stats.
    """
    requirements = get_evolution_requirements(pet.stage)
    return pet.level >= requirements["level"] and pet.happiness >= requirements["happiness"]


def get_next_stage(stage: PetStage) -> Optional[PetStage]:
    """
    Get the next stage in the evolution line.
    Returns None if the pet is at the final stage.
    """
    stages = list(PetStage)
    try:
        current_index = stages.index(stage)
        if current_index < len(stages) - 1:
            return stages[current_index + 1]
    except ValueError:
        pass
    return None

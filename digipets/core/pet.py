"""
Digipet core model.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Optional, Dict, Any
import time


class PetStage(Enum):
    """Evolution stages of the digipet."""
    EGG = auto()
    BABY = auto()
    CHILD = auto()
    TEEN = auto()
    ADULT = auto()
    EVOLVED = auto()


class PetType(Enum):
    """Types of digipets, inspired by elements or attributes."""
    FIRE = "fire"
    WATER = "water"
    EARTH = "earth"
    AIR = "air"
    LIGHT = "light"
    DARK = "dark"


@dataclass
class Digipet:
    """
    Represents a digipet that grows and evolves with the user.
    """
    # Identity
    name: str = "Digipet"
    pet_type: PetType = PetType.FIRE
    stage: PetStage = PetStage.EGG

    # Stats
    level: int = 1
    experience: int = 0
    happiness: int = 50  # 0-100
    hunger: int = 50     # 0-100 (lower is hungrier)
    energy: int = 50     # 0-100

    # Timestamps
    created_at: float = field(default_factory=time.time)
    last_interaction: float = field(default_factory=time.time)
    last_fed: float = field(default_factory=time.time)
    last_played: float = field(default_factory=time.time)

    # Gateway integration
    gateway_config: Optional[Dict[str, Any]] = None
    gateway_data: Optional[Dict[str, Any]] = None

    def __post_init__(self):
        """Ensure stats are within bounds."""
        self.happiness = max(0, min(100, self.happiness))
        self.hunger = max(0, min(100, self.hunger))
        self.energy = max(0, min(100, self.energy))

    def to_dict(self) -> Dict[str, Any]:
        """Convert pet to dictionary for serialization."""
        return {
            "name": self.name,
            "pet_type": self.pet_type.value,
            "stage": self.stage.name,
            "level": self.level,
            "experience": self.experience,
            "happiness": self.happiness,
            "hunger": self.hunger,
            "energy": self.energy,
            "created_at": self.created_at,
            "last_interaction": self.last_interaction,
            "last_fed": self.last_fed,
            "last_played": self.last_played,
            "gateway_config": self.gateway_config,
            "gateway_data": self.gateway_data,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Digipet":
        """Create pet from dictionary."""
        pet = cls(
            name=data.get("name", "Digipet"),
            pet_type=PetType(data.get("pet_type", PetType.FIRE.value)),
            stage=PetStage[data.get("stage", PetStage.EGG.name)],
            level=data.get("level", 1),
            experience=data.get("experience", 0),
            happiness=data.get("happiness", 50),
            hunger=data.get("hunger", 50),
            energy=data.get("energy", 50),
            created_at=data.get("created_at", time.time()),
            last_interaction=data.get("last_interaction", time.time()),
            last_fed=data.get("last_fed", time.time()),
            last_played=data.get("last_played", time.time()),
            gateway_config=data.get("gateway_config"),
            gateway_data=data.get("gateway_data"),
        )
        return pet

    def update_stats(self, delta_happiness: int = 0, delta_hunger: int = 0, delta_energy: int = 0):
        """Update pet stats with clamping."""
        self.happiness = max(0, min(100, self.happiness + delta_happiness))
        self.hunger = max(0, min(100, self.hunger + delta_hunger))
        self.energy = max(0, min(100, self.energy + delta_energy))
        self.last_interaction = time.time()

    def feed(self, amount: int = 20):
        """Feed the pet to reduce hunger."""
        # Feeding reduces hunger (makes less hungry)
        self.update_stats(delta_hunger=-amount)
        self.last_fed = time.time()
        # Feeding also increases happiness a bit
        self.update_stats(delta_happiness=5)

    def play(self, amount: int = 15):
        """Play with the pet to increase happiness and decrease energy."""
        self.update_stats(delta_happiness=amount, delta_energy=-amount//2)
        self.last_played = time.time()

    def rest(self, amount: int = 10):
        """Let the pet rest to restore energy."""
        self.update_stats(delta_energy=amount)
        # Resting slightly increases happiness
        self.update_stats(delta_happiness=3)

    def gain_experience(self, amount: int):
        """Gain experience and potentially level up."""
        self.experience += amount
        # Simple leveling: every 100 exp = level up
        while self.experience >= 100 * self.level:
            self.experience -= 100 * self.level
            self.level += 1
            # Level up might trigger evolution check
            self._check_evolution()

    def _check_evolution(self):
        """Check if the pet should evolve based on level and stats."""
        # Evolution criteria: level threshold and happiness above certain point
        evolution_levels = {
            PetStage.EGG: 5,
            PetStage.BABY: 10,
            PetStage.CHILD: 20,
            PetStage.TEEN: 35,
            PetStage.ADULT: 50,
        }

        current_level_threshold = evolution_levels.get(self.stage, 999)
        if self.level >= current_level_threshold and self.happiness >= 70:
            self._evolve()

    def _evolve(self):
        """Evolve the pet to the next stage."""
        stages = list(PetStage)
        current_index = stages.index(self.stage)
        if current_index < len(stages) - 1:
            self.stage = stages[current_index + 1]
            # Reset level upon evolution? Or keep? Let's keep level but give a boost.
            # In many games, evolution resets level to 1 of new form.
            # We'll set level to 1 for the new stage but give a bonus.
            self.level = 1
            self.experience = 0
            # Evolution increases base stats
            self.happiness = min(100, self.happiness + 10)
            self.energy = min(100, self.energy + 10)

    def interact_with_gateway(self):
        """
        Interact with the configured gateway if available.
        This is where the digipet can grow based on external app usage.
        """
        if self.gateway_config is None:
            return

        # Example: if gateway tracks steps, we could convert steps to experience
        # This is extensible - each gateway implementation defines how to interact
        if self.gateway_data:
            # Simulate gaining experience from gateway data
            # For example, if gateway_data has 'steps', convert steps to exp
            steps = self.gateway_data.get("steps", 0)
            if steps > 0:
                exp_gain = steps // 100  # 100 steps = 1 exp
                if exp_gain > 0:
                    self.gain_experience(exp_gain)
                    # Also affect happiness based on activity
                    self.update_stats(delta_happiness=min(5, exp_gain))

    def get_status_summary(self) -> str:
        """Get a short summary of the pet's status."""
        return (
            f"{self.name} ({self.pet_type.value.upper()}) - "
            f"Stage: {self.stage.name.title()}, "
            f"Level: {self.level}, "
            f"Happiness: {self.happiness}%, "
            f"Hunger: {self.hunger}%, "
            f"Energy: {self.energy}%"
        )

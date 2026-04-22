"""
Configuration management for digipet.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional, Dict, Any
import json
import os


@dataclass
class DigipetConfig:
    """
    Configuration for the digipet application.
    """
    # Pet settings
    pet_name: str = "Digipet"
    pet_type: str = "fire"  # fire, water, earth, air, light, dark

    # Gateway settings
    gateway_type: str = "manual"  # manual, file, etc.
    gateway_config: Dict[str, Any] = field(default_factory=dict)

    # Application settings
    update_interval: int = 5  # seconds between status updates in TUI
    save_file: str = "digipet_save.json"

    @classmethod
    def load(cls, config_path: str = "digipet_config.json") -> "DigipetConfig":
        """Load configuration from a JSON file."""
        if not os.path.exists(config_path):
            return cls()  # Return default config
        try:
            with open(config_path, 'r') as f:
                data = json.load(f)
            return cls(**data)
        except (json.JSONDecodeError, TypeError):
            return cls()  # Return default on error

    def save(self, config_path: str = "digipet_config.json") -> None:
        """Save configuration to a JSON file."""
        with open(config_path, 'w') as f:
            json.dump(self.__dict__, f, indent=2)

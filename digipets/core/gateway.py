"""
Gateway abstraction for digipet to interact with external applications.
"""
from __future__ import annotations
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
import json
import os
import subprocess


class Gateway(ABC):
    """
    Abstract base class for gateways.
    A gateway connects the digipet to an external application or data source.
    """

    def __init__(self, config: Dict[str, Any]):
        self.config = config

    @abstractmethod
    def fetch_data(self) -> Dict[str, Any]:
        """
        Fetch data from the external source.
        Returns a dictionary of data that the digipet can use.
        """
        raise NotImplementedError

    @abstractmethod
    def send_data(self, data: Dict[str, Any]) -> bool:
        """
        Send data to the external source (optional).
        Returns True if successful.
        """
        raise NotImplementedError


class FileGateway(Gateway):
    """
    A simple file-based gateway for demonstration.
    Reads and writes JSON data from/to a file.
    """

    def fetch_data(self) -> Dict[str, Any]:
        file_path = self.config.get("file_path", "digipet_data.json")
        if not os.path.exists(file_path):
            return {}
        try:
            with open(file_path, 'r') as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            return {}

    def send_data(self, data: Dict[str, Any]) -> bool:
        file_path = self.config.get("file_path", "digipet_data.json")
        try:
            with open(file_path, 'w') as f:
                json.dump(data, f, indent=2)
            return True
        except OSError:
            return False


class ManualGateway(Gateway):
    """
    A gateway that allows manual input via CLI/TUI.
    For hackathon purposes, we can simulate data.
    """

    def fetch_data(self) -> Dict[str, Any]:
        # In a real scenario, this might read from stdin or a queue.
        # For now, we return empty or maybe some default.
        return self.config.get("default_data", {})

    def send_data(self, data: Dict[str, Any]) -> bool:
        # Just store the data in config for demonstration.
        self.config["last_sent"] = data
        return True


class CommandGateway(Gateway):
    """
    A configurable shell gateway.

    The command should write JSON to stdout so the pet can convert it into
    experience, streaks, or any other app-specific signal.
    """

    def fetch_data(self) -> Dict[str, Any]:
        command = self.config.get("command")
        if not command:
            return {}

        try:
            completed = subprocess.run(
                command,
                shell=True,
                check=False,
                capture_output=True,
                text=True,
            )
        except OSError:
            return {}

        if completed.returncode != 0 or not completed.stdout.strip():
            return {}

        try:
            return json.loads(completed.stdout)
        except json.JSONDecodeError:
            return {}

    def send_data(self, data: Dict[str, Any]) -> bool:
        command = self.config.get("send_command")
        if not command:
            return False

        try:
            completed = subprocess.run(
                command,
                shell=True,
                check=False,
                input=json.dumps(data),
                capture_output=True,
                text=True,
            )
        except OSError:
            return False
        return completed.returncode == 0


def create_gateway(gateway_type: str, config: Dict[str, Any]) -> Optional[Gateway]:
    """
    Factory function to create a gateway instance.
    """
    gateways = {
        "file": FileGateway,
        "manual": ManualGateway,
        "command": CommandGateway,
    }
    cls = gateways.get(gateway_type.lower())
    if cls:
        return cls(config)
    return None

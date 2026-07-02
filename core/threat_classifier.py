"""
VigiLens PDD — Threat Level Classification  (ported from VIGILENS)

Duration-based tiers:
  Low      : 15 – 30 s
  Medium   : 30 – 60 s
  High     : 60 – 120 s
  Critical : > 120 s
"""

import logging
from typing import Tuple

import config

logger = logging.getLogger("vigilens.core.threat_classifier")


class ThreatClassifier:
    """Classifies the threat level of an abandoned object."""

    def classify(
        self,
        duration_sec: float,
        object_class_id: int = None,
        num_persons: int = 0,
        bbox: Tuple = None,
        frame_width: int = 960,
        frame_height: int = 540,
    ) -> str:
        """
        Return threat level string based on abandonment duration.

        Returns:
            One of: "low", "medium", "high", "critical"
        """
        if duration_sec >= config.THREAT_CRITICAL_MIN:
            level = "critical"
        elif duration_sec >= config.THREAT_HIGH_MIN:
            level = "high"
        elif duration_sec >= config.THREAT_MEDIUM_MIN:
            level = "medium"
        else:
            level = "low"

        logger.debug(
            f"[Threat] duration={duration_sec:.1f}s → {level}"
        )
        return level

    @staticmethod
    def get_threat_color(threat_level: str) -> Tuple[int, int, int]:
        """BGR color tuple for OpenCV drawing."""
        colors = {
            "low":      (0, 0, 255),      # red for active alerts
            "medium":   (0, 215, 255),    # amber/yellow
            "high":     (0, 140, 255),    # orange
            "critical": (0, 0, 255),      # red
        }
        return colors.get(threat_level, (255, 255, 255))

    @staticmethod
    def get_threat_hex(threat_level: str) -> str:
        """Hex color for CSS/JS."""
        colors = {
            "low":      "#ef4444",        # red for active alerts
            "medium":   "#f59e0b",        # amber/yellow
            "high":     "#f97316",        # orange
            "critical": "#ef4444",        # red
        }
        return colors.get(threat_level, "#94a3b8")

    @staticmethod
    def get_threat_label(threat_level: str) -> str:
        """Short uppercase label for UI badges."""
        labels = {
            "low":      "LOW",
            "medium":   "MED",
            "high":     "HIGH",
            "critical": "CRIT",
        }
        return labels.get(threat_level, "?")

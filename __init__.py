"""
ComfyUI-RegionalPrompting
Regional Prompting für ComfyUI - verschiedene Prompts für verschiedene Bildbereiche.

Features:
    - Masken für beliebige Bildregionen erstellen
    - Mehrere Prompts verschiedenen Regionen zuweisen
    - Kompatibel mit CharacterBuilder, StyleSelector, SettingSelector etc.
    - Vordefinierte Layouts (Links/Rechts, Oben/Unten, 2x2, etc.)
    - Weiche Übergänge (Feathering) zwischen Regionen

Nodes:
    - MaskRegionCreator: Erstellt Masken für Bildregionen
    - RegionalPromptComposer: Kombiniert Prompts mit Masken
    - RegionalConditioningCombiner: Erzeugt finales Conditioning
    - SimpleRegionalPrompt: Einfacher 2-Regionen Node
    - MaskFromRegions: Multi-Layout Masken-Generator

Verwendung:
    1. MaskRegionCreator oder MaskFromRegions für Masken
    2. CharacterBuilder/StyleSelector etc. für Prompts
    3. RegionalPromptComposer zum Kombinieren
    4. RegionalConditioningCombiner für finales Conditioning
    5. Conditioning an KSampler

Oder einfach:
    SimpleRegionalPrompt für 2 Regionen (Person links, Person rechts etc.)
"""

from .regional_prompting import (
    NODE_CLASS_MAPPINGS,
    NODE_DISPLAY_NAME_MAPPINGS
)

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]

__version__ = "1.0.2"

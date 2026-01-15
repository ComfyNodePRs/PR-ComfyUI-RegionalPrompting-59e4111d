# ComfyUI-RegionalPrompting

Regional Prompting für ComfyUI - verschiedene Prompts für verschiedene Bildbereiche zuweisen.

## Features

- Masken für beliebige Bildregionen erstellen (rechteckig, oval, vordefiniert)
- Mehrere Prompts verschiedenen Regionen zuweisen
- **Volle Kompatibilität** mit CharacterBuilder, StyleSelector, SettingSelector, QualityEnhancer
- Vordefinierte Layouts (Links/Rechts, Oben/Unten, 2x2, 1x3, etc.)
- Weiche Übergänge (Feathering) zwischen Regionen
- Strength-Kontrolle pro Region

## Installation

```bash
# In ComfyUI Docker Container
sudo docker cp ComfyUI-RegionalPrompting comfyui-exp:/opt/ComfyUI/custom_nodes/
sudo docker restart comfyui-exp
```

## Nodes

### 1. SimpleRegionalPrompt (Empfohlen für Einsteiger)

Der einfachste Weg für 2-Regionen Szenen.

**Inputs:**
- `clip`: CLIP Model
- `width/height`: Bildgröße
- `split_mode`: left_right, top_bottom, center_surround
- `split_ratio`: Wo die Teilung erfolgt (0.5 = Mitte)
- `global_prompt`: Gilt für gesamtes Bild
- `region_a_prompt`: Linke/Obere Region (oder Zentrum)
- `region_b_prompt`: Rechte/Untere Region (oder Rand)
- `negative_prompt`: Negative Beschreibung
- `feather`: Weiche Kanten (0-0.3)

**Outputs:**
- `positive`: Kombiniertes Conditioning
- `negative`: Negative Conditioning
- `mask_a/mask_b`: Die erstellten Masken (für Debugging)

### 2. MaskRegionCreator

Erstellt eine einzelne Maske für einen Bildbereich.

**Inputs:**
- `width/height`: Bildgröße
- `region_type`: rectangle, oval, left_half, right_half, top_half, bottom_half, center, full
- `x_start/y_start/x_end/y_end`: Koordinaten (0.0-1.0)
- `feather`: Weiche Kanten
- `invert`: Maske umkehren

**Outputs:**
- `mask`: Die erstellte Maske
- `x, y, region_width, region_height`: Pixel-Koordinaten

### 3. MaskFromRegions

Erstellt bis zu 4 Masken aus vordefinierten Layouts.

**Layouts:**
- `1x2`: Links | Rechts
- `2x1`: Oben | Unten
- `1x3`: 3 Spalten
- `3x1`: 3 Reihen
- `2x2`: 4 Quadrate
- `1+2`: 1 oben, 2 unten
- `2+1`: 2 oben, 1 unten
- `custom`: Eigene Regionen definieren

**Custom Format:**
```
x1,y1,x2,y2
0,0,0.5,0.5
0.5,0,1,0.5
0,0.5,1,1
```

### 4. RegionalPromptComposer

Kombiniert mehrere Prompts mit ihren Masken.

**Inputs:**
- `global_prompt`: Basis-Prompt für gesamtes Bild
- `region1-4_prompt`: STRING-Input (von CharacterBuilder etc.)
- `region1-4_mask`: MASK-Input (von MaskRegionCreator etc.)
- `region1-4_strength`: Stärke pro Region (0-2)
- `negative_prompt`: Negative Beschreibung

**Outputs:**
- `regional_data`: Strukturierte Daten für Combiner
- `combined_prompt_preview`: Textvorschau
- `negative_prompt`: Durchreichung

### 5. RegionalConditioningCombiner

Wandelt RegionalPromptComposer-Output in finales Conditioning um.

**Inputs:**
- `regional_data`: Von RegionalPromptComposer
- `clip`: CLIP Model
- `base_conditioning`: Optional, als Basis
- `blend_mode`: average, add, max

**Outputs:**
- `positive`: Finales positives Conditioning
- `negative`: Finales negatives Conditioning

---

## Workflow-Beispiele

### Beispiel 1: Zwei Personen (Links/Rechts)

```
┌─────────────────┐     ┌─────────────────┐
│ CharacterBuilder│     │ CharacterBuilder│
│ (Person 1)      │     │ (Person 2)      │
└────────┬────────┘     └────────┬────────┘
         │                       │
         │     ┌─────────────┐   │
         └────►│ SimpleRegional│◄─┘
               │ Prompt       │
               │ split: L/R   │
               └──────┬───────┘
                      │
               ┌──────▼───────┐
               │   KSampler   │
               └──────────────┘
```

### Beispiel 2: Vordergrund + Hintergrund

```
┌─────────────────┐     ┌─────────────────┐
│ CharacterBuilder│     │ SettingSelector │
│ (Person)        │     │ (Hintergrund)   │
└────────┬────────┘     └────────┬────────┘
         │                       │
         │     ┌─────────────┐   │
         └────►│ SimpleRegional│◄─┘
               │ split: center │
               │ _surround     │
               └──────┬────────┘
                      │
               ┌──────▼───────┐
               │   KSampler   │
               └──────────────┘
```

### Beispiel 3: Komplexes 4-Regionen Layout

```
┌───────────────┐
│ MaskFromRegions│
│ layout: 2x2   │
└───┬───┬───┬───┘
    │   │   │   │ (4 Masken)
    ▼   ▼   ▼   ▼
┌───────────────────────────────────────────┐
│           RegionalPromptComposer          │
│  ┌──────────┐┌──────────┐┌──────────┐┌──────────┐
│  │Character ││Character ││Setting   ││Style     │
│  │Builder 1 ││Builder 2 ││Selector  ││Selector  │
│  └──────────┘└──────────┘└──────────┘└──────────┘
└───────────────────────┬───────────────────┘
                        │
                        ▼
              ┌─────────────────────┐
              │RegionalConditioning │
              │     Combiner        │
              └──────────┬──────────┘
                         │
                  ┌──────▼───────┐
                  │   KSampler   │
                  └──────────────┘
```

---

## Tipps

### Feathering

- `0.0`: Harte Kanten (kann zu sichtbaren Übergängen führen)
- `0.02-0.05`: Leichte Weichzeichnung (empfohlen)
- `0.1+`: Sehr weiche Übergänge (für natürliche Blends)

### Strength

- `1.0`: Normal
- `<1.0`: Schwächer, mehr vom globalen Prompt sichtbar
- `>1.0`: Stärker, kann aber zu Artefakten führen

### Best Practices

1. **Global Prompt** für Stil/Qualität verwenden (z.B. StyleSelector Output)
2. **Region Prompts** für spezifische Inhalte (CharacterBuilder, SettingSelector)
3. **Feathering** für natürliche Übergänge verwenden
4. **QualityEnhancer** am Ende der Prompt-Kette für finale Verbesserungen

---

## Kompatibilität

Vollständig kompatibel mit:
- ComfyUI-CharacterBuilder
- ComfyUI-StyleSelector
- ComfyUI-SettingSelector
- ComfyUI-QualityEnhancer
- ComfyUI-LMStudio-PromptRewriter
- Standard ComfyUI CLIP/VAE/KSampler

## Abhängigkeiten

- NumPy (Standard in ComfyUI)
- SciPy (für Feathering - meist bereits installiert)
- PyTorch (Standard in ComfyUI)

Falls SciPy fehlt:
```bash
pip install scipy
```

## Beispiel-Workflows

Im `workflows/` Ordner findest du fertige JSON-Workflows:

- **two_characters_example.json** - Zwei Charaktere Links/Rechts mit SimpleRegionalPrompt
- **four_regions_advanced.json** - 4-Regionen Layout (2x2) mit CharacterBuilder + SettingSelector

Importieren: ComfyUI → Load → Workflow JSON auswählen

## Technische Details

### CLIP Encoding

Der Node verwendet eine robuste CLIP-API mit Fallback für verschiedene ComfyUI-Versionen:

```python
def encode_text(clip, text):
    tokens = clip.tokenize(text)
    try:
        # Modern ComfyUI API
        output = clip.encode_from_tokens(tokens, return_pooled=True, return_dict=True)
        cond = output.pop("cond")
        return [[cond, output]]
    except (TypeError, KeyError):
        # Fallback für ältere API
        result = clip.encode_from_tokens(tokens, return_pooled=True)
        if isinstance(result, tuple) and len(result) == 2:
            cond, pooled = result
            return [[cond, {"pooled_output": pooled}]]
        else:
            return [[result, {"pooled_output": None}]]
```

**Hinweis zu pooled_output:**
- **SD1.5-Modelle**: `pooled_output: None` ist normales Verhalten
- **SDXL-Modelle**: `pooled_output` enthält einen Tensor

### Masken-Format

Masken werden als PyTorch Tensor im Format `[1, H, W]` zurückgegeben:
- Werte: 0.0 (außerhalb) bis 1.0 (innerhalb der Region)
- Feathering erzeugt Zwischenwerte für weiche Übergänge

### Conditioning-Struktur

Regionale Conditionings werden als Liste kombiniert:
```python
[
    [cond_tensor, {"pooled_output": pooled}],           # Global
    [cond_tensor, {"pooled_output": pooled, "mask": mask_a, ...}],  # Region A
    [cond_tensor, {"pooled_output": pooled, "mask": mask_b, ...}],  # Region B
]
```

## Changelog

### 1.0.2 (aktuell)
- **Verbesserung**: Robustere CLIP-API mit Fallback für verschiedene ComfyUI-Versionen
- **Kompatibilität**: Funktioniert jetzt zuverlässig mit SD1.5 und SDXL
- SD1.5: `pooled_output: None` ist normales Verhalten
- SDXL: `pooled_output` enthält korrekten Tensor

### 1.0.1
- **Bugfix**: CLIP-Encoding für SDXL korrigiert (`return_dict=True`)
- **Bugfix**: `pooled_output` wird jetzt korrekt gesetzt
- Robustere Fehlerbehandlung bei fehlendem SciPy

### 1.0.0
- Initiales Release
- 5 Nodes: SimpleRegionalPrompt, MaskRegionCreator, MaskFromRegions, RegionalPromptComposer, RegionalConditioningCombiner
- Vordefinierte Layouts und Custom-Regionen
- Feathering-Unterstützung

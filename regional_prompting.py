# ComfyUI Regional Prompting
# Ermöglicht das Zuweisen von Prompts zu spezifischen Bildbereichen
# Kompatibel mit CharacterBuilder, StyleSelector und anderen STRING-Nodes

import torch
import numpy as np
import comfy.sd


def encode_text(clip, text):
    """
    Encodes text using CLIP, compatible with both SD1.5 and SDXL.
    Returns conditioning in the correct format.

    Note: pooled_output is None for SD1.5 models (normal behavior).
    SDXL models will have a valid pooled_output tensor.
    """
    tokens = clip.tokenize(text)

    # Try different API approaches for compatibility
    try:
        # Modern ComfyUI API
        output = clip.encode_from_tokens(tokens, return_pooled=True, return_dict=True)
        cond = output.pop("cond")
        return [[cond, output]]
    except (TypeError, KeyError):
        # Fallback for older API
        result = clip.encode_from_tokens(tokens, return_pooled=True)
        if isinstance(result, tuple) and len(result) == 2:
            cond, pooled = result
            return [[cond, {"pooled_output": pooled}]]
        else:
            return [[result, {"pooled_output": None}]]


class MaskRegionCreator:
    """
    Erstellt rechteckige oder ovale Masken für Bildregionen.
    Kann mit Conditioning (Set Area) oder Attention Couple verwendet werden.
    """

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "width": ("INT", {"default": 1024, "min": 64, "max": 8192, "step": 8}),
                "height": ("INT", {"default": 1024, "min": 64, "max": 8192, "step": 8}),
                "region_type": (["rectangle", "oval", "left_half", "right_half",
                                "top_half", "bottom_half", "center", "full"],),
            },
            "optional": {
                "x_start": ("FLOAT", {"default": 0.0, "min": 0.0, "max": 1.0, "step": 0.01}),
                "y_start": ("FLOAT", {"default": 0.0, "min": 0.0, "max": 1.0, "step": 0.01}),
                "x_end": ("FLOAT", {"default": 0.5, "min": 0.0, "max": 1.0, "step": 0.01}),
                "y_end": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 1.0, "step": 0.01}),
                "feather": ("FLOAT", {"default": 0.0, "min": 0.0, "max": 0.5, "step": 0.01}),
                "invert": ("BOOLEAN", {"default": False}),
            }
        }

    RETURN_TYPES = ("MASK", "INT", "INT", "INT", "INT")
    RETURN_NAMES = ("mask", "x", "y", "region_width", "region_height")
    FUNCTION = "create_mask"
    CATEGORY = "prompt/regional"

    def create_mask(self, width, height, region_type,
                    x_start=0.0, y_start=0.0, x_end=0.5, y_end=1.0,
                    feather=0.0, invert=False):

        # Preset-Regionen
        if region_type == "left_half":
            x_start, y_start, x_end, y_end = 0.0, 0.0, 0.5, 1.0
        elif region_type == "right_half":
            x_start, y_start, x_end, y_end = 0.5, 0.0, 1.0, 1.0
        elif region_type == "top_half":
            x_start, y_start, x_end, y_end = 0.0, 0.0, 1.0, 0.5
        elif region_type == "bottom_half":
            x_start, y_start, x_end, y_end = 0.0, 0.5, 1.0, 1.0
        elif region_type == "center":
            x_start, y_start, x_end, y_end = 0.25, 0.25, 0.75, 0.75
        elif region_type == "full":
            x_start, y_start, x_end, y_end = 0.0, 0.0, 1.0, 1.0

        # Pixel-Koordinaten berechnen
        px_x_start = int(x_start * width)
        px_y_start = int(y_start * height)
        px_x_end = int(x_end * width)
        px_y_end = int(y_end * height)

        region_w = px_x_end - px_x_start
        region_h = px_y_end - px_y_start

        # Maske erstellen
        mask = np.zeros((height, width), dtype=np.float32)

        if region_type == "oval":
            # Ovale Maske
            center_x = (px_x_start + px_x_end) / 2
            center_y = (px_y_start + px_y_end) / 2
            radius_x = region_w / 2
            radius_y = region_h / 2

            y_coords, x_coords = np.ogrid[:height, :width]
            ellipse = ((x_coords - center_x) / max(radius_x, 1)) ** 2 + ((y_coords - center_y) / max(radius_y, 1)) ** 2
            mask = (ellipse <= 1).astype(np.float32)
        else:
            # Rechteckige Maske
            mask[px_y_start:px_y_end, px_x_start:px_x_end] = 1.0

        # Feathering (Weiche Kanten)
        if feather > 0:
            try:
                import scipy.ndimage as ndimage
                feather_pixels = int(max(width, height) * feather)
                if feather_pixels > 0:
                    mask = ndimage.gaussian_filter(mask, sigma=feather_pixels)
                    mask = np.clip(mask, 0, 1)
            except ImportError:
                print("Warning: scipy not installed, feathering disabled")

        if invert:
            mask = 1.0 - mask

        # Als Tensor zurückgeben
        mask_tensor = torch.from_numpy(mask).unsqueeze(0)

        return (mask_tensor, px_x_start, px_y_start, region_w, region_h)


class RegionalPromptComposer:
    """
    Kombiniert mehrere Prompts für verschiedene Regionen.
    Nimmt STRING-Inputs von CharacterBuilder, StyleSelector, etc.
    Gibt strukturierte Daten für RegionalConditioningCombiner aus.
    """

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "global_prompt": ("STRING", {
                    "multiline": True,
                    "default": "",
                    "placeholder": "Globaler Prompt (gilt für gesamtes Bild)..."
                }),
            },
            "optional": {
                "region1_prompt": ("STRING", {"multiline": True, "default": "", "forceInput": True}),
                "region1_mask": ("MASK",),
                "region1_strength": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 2.0, "step": 0.05}),

                "region2_prompt": ("STRING", {"multiline": True, "default": "", "forceInput": True}),
                "region2_mask": ("MASK",),
                "region2_strength": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 2.0, "step": 0.05}),

                "region3_prompt": ("STRING", {"multiline": True, "default": "", "forceInput": True}),
                "region3_mask": ("MASK",),
                "region3_strength": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 2.0, "step": 0.05}),

                "region4_prompt": ("STRING", {"multiline": True, "default": "", "forceInput": True}),
                "region4_mask": ("MASK",),
                "region4_strength": ("FLOAT", {"default": 1.0, "min": 0.0, "max": 2.0, "step": 0.05}),

                "negative_prompt": ("STRING", {"multiline": True, "default": ""}),
            }
        }

    RETURN_TYPES = ("REGIONAL_PROMPTS", "STRING", "STRING")
    RETURN_NAMES = ("regional_data", "combined_prompt_preview", "negative_prompt")
    FUNCTION = "compose"
    CATEGORY = "prompt/regional"

    def compose(self, global_prompt,
                region1_prompt="", region1_mask=None, region1_strength=1.0,
                region2_prompt="", region2_mask=None, region2_strength=1.0,
                region3_prompt="", region3_mask=None, region3_strength=1.0,
                region4_prompt="", region4_mask=None, region4_strength=1.0,
                negative_prompt=""):

        regions = []
        preview_parts = [f"[GLOBAL] {global_prompt}"] if global_prompt else []

        region_data = [
            (region1_prompt, region1_mask, region1_strength, "Region 1"),
            (region2_prompt, region2_mask, region2_strength, "Region 2"),
            (region3_prompt, region3_mask, region3_strength, "Region 3"),
            (region4_prompt, region4_mask, region4_strength, "Region 4"),
        ]

        for prompt, mask, strength, name in region_data:
            if prompt and prompt.strip() and mask is not None:
                regions.append({
                    "prompt": prompt.strip(),
                    "mask": mask,
                    "strength": strength,
                    "name": name
                })
                preview_parts.append(f"[{name}] {prompt.strip()[:50]}...")

        regional_prompts = {
            "global_prompt": global_prompt,
            "regions": regions,
            "negative_prompt": negative_prompt
        }

        preview = "\n".join(preview_parts)

        return (regional_prompts, preview, negative_prompt)


class RegionalConditioningCombiner:
    """
    Kombiniert Regional Prompts mit CLIP zu einem finalen Conditioning.
    Nutzt ComfyUI's native Conditioning (Set Mask) Funktionalität.
    """

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "regional_data": ("REGIONAL_PROMPTS",),
                "clip": ("CLIP",),
            },
            "optional": {
                "base_conditioning": ("CONDITIONING",),
            }
        }

    RETURN_TYPES = ("CONDITIONING", "CONDITIONING")
    RETURN_NAMES = ("positive", "negative")
    FUNCTION = "combine"
    CATEGORY = "prompt/regional"

    def combine(self, regional_data, clip, base_conditioning=None):

        global_prompt = regional_data.get("global_prompt", "")
        regions = regional_data.get("regions", [])
        negative_prompt = regional_data.get("negative_prompt", "")

        # Start mit Global Conditioning oder Base
        if global_prompt:
            all_conds = encode_text(clip, global_prompt)
        elif base_conditioning is not None:
            all_conds = list(base_conditioning)
        else:
            all_conds = encode_text(clip, "")

        # Regionale Conditionings hinzufügen
        for region in regions:
            prompt = region["prompt"]
            mask = region["mask"]
            strength = region["strength"]

            # Encode prompt
            region_cond = encode_text(clip, prompt)

            # Apply mask to conditioning
            c = region_cond[0][0]
            c_dict = dict(region_cond[0][1])
            c_dict["mask"] = mask
            c_dict["set_area_to_bounds"] = False
            c_dict["mask_strength"] = strength

            all_conds.append([c, c_dict])

        # Negative Conditioning
        negative_cond = encode_text(clip, negative_prompt if negative_prompt else "")

        return (all_conds, negative_cond)


class SimpleRegionalPrompt:
    """
    Vereinfachter Node für 2 Regionen (Links/Rechts oder Oben/Unten).
    Perfekt für Szenen mit 2 Charakteren oder Subjekt + Hintergrund.
    """

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "clip": ("CLIP",),
                "width": ("INT", {"default": 1024, "min": 64, "max": 8192, "step": 8}),
                "height": ("INT", {"default": 1024, "min": 64, "max": 8192, "step": 8}),
                "split_mode": (["left_right", "top_bottom", "center_surround"],),
                "split_ratio": ("FLOAT", {"default": 0.5, "min": 0.1, "max": 0.9, "step": 0.05}),
            },
            "optional": {
                "global_prompt": ("STRING", {"multiline": True, "default": ""}),
                "region_a_prompt": ("STRING", {"multiline": True, "default": "", "forceInput": True}),
                "region_b_prompt": ("STRING", {"multiline": True, "default": "", "forceInput": True}),
                "negative_prompt": ("STRING", {"multiline": True, "default": ""}),
                "feather": ("FLOAT", {"default": 0.05, "min": 0.0, "max": 0.3, "step": 0.01}),
            }
        }

    RETURN_TYPES = ("CONDITIONING", "CONDITIONING", "MASK", "MASK")
    RETURN_NAMES = ("positive", "negative", "mask_a", "mask_b")
    FUNCTION = "process"
    CATEGORY = "prompt/regional"

    def process(self, clip, width, height, split_mode, split_ratio,
                global_prompt="", region_a_prompt="", region_b_prompt="",
                negative_prompt="", feather=0.05):

        # Masken erstellen
        mask_a = np.zeros((height, width), dtype=np.float32)
        mask_b = np.zeros((height, width), dtype=np.float32)

        if split_mode == "left_right":
            split_x = int(width * split_ratio)
            mask_a[:, :split_x] = 1.0
            mask_b[:, split_x:] = 1.0
        elif split_mode == "top_bottom":
            split_y = int(height * split_ratio)
            mask_a[:split_y, :] = 1.0
            mask_b[split_y:, :] = 1.0
        elif split_mode == "center_surround":
            margin_x = int(width * (1 - split_ratio) / 2)
            margin_y = int(height * (1 - split_ratio) / 2)
            mask_a[margin_y:height-margin_y, margin_x:width-margin_x] = 1.0
            mask_b = 1.0 - mask_a

        # Feathering
        if feather > 0:
            try:
                import scipy.ndimage as ndimage
                feather_px = int(max(width, height) * feather)
                if feather_px > 0:
                    mask_a = ndimage.gaussian_filter(mask_a, sigma=feather_px)
                    mask_b = ndimage.gaussian_filter(mask_b, sigma=feather_px)
            except ImportError:
                print("Warning: scipy not installed, feathering disabled")

        mask_a_tensor = torch.from_numpy(mask_a).unsqueeze(0)
        mask_b_tensor = torch.from_numpy(mask_b).unsqueeze(0)

        # Conditioning aufbauen - start with empty or global
        if global_prompt:
            all_conds = encode_text(clip, global_prompt)
        else:
            all_conds = []

        # Region A
        if region_a_prompt:
            region_a_cond = encode_text(clip, region_a_prompt)
            c = region_a_cond[0][0]
            c_dict = dict(region_a_cond[0][1])
            c_dict["mask"] = mask_a_tensor
            c_dict["set_area_to_bounds"] = False
            c_dict["mask_strength"] = 1.0
            all_conds.append([c, c_dict])

        # Region B
        if region_b_prompt:
            region_b_cond = encode_text(clip, region_b_prompt)
            c = region_b_cond[0][0]
            c_dict = dict(region_b_cond[0][1])
            c_dict["mask"] = mask_b_tensor
            c_dict["set_area_to_bounds"] = False
            c_dict["mask_strength"] = 1.0
            all_conds.append([c, c_dict])

        # Falls keine Prompts, leeres Conditioning
        if not all_conds:
            all_conds = encode_text(clip, "")

        # Negative Conditioning
        negative_cond = encode_text(clip, negative_prompt if negative_prompt else "")

        return (all_conds, negative_cond, mask_a_tensor, mask_b_tensor)


class MaskFromRegions:
    """
    Erstellt mehrere Masken aus einer Region-Definition.
    Nützlich für komplexere Layouts (3+ Bereiche).
    """

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "width": ("INT", {"default": 1024, "min": 64, "max": 8192, "step": 8}),
                "height": ("INT", {"default": 1024, "min": 64, "max": 8192, "step": 8}),
                "layout": (["1x2", "2x1", "1x3", "3x1", "2x2", "1+2", "2+1", "custom"],),
            },
            "optional": {
                "custom_regions": ("STRING", {
                    "multiline": True,
                    "default": "0,0,0.5,1\n0.5,0,1,1",
                    "placeholder": "x1,y1,x2,y2 (eine Region pro Zeile, 0-1 normalisiert)"
                }),
                "feather": ("FLOAT", {"default": 0.02, "min": 0.0, "max": 0.2, "step": 0.01}),
            }
        }

    RETURN_TYPES = ("MASK", "MASK", "MASK", "MASK", "INT")
    RETURN_NAMES = ("mask_1", "mask_2", "mask_3", "mask_4", "num_regions")
    FUNCTION = "create_masks"
    CATEGORY = "prompt/regional"

    def create_masks(self, width, height, layout, custom_regions="", feather=0.02):
        # Vordefinierte Layouts
        layouts = {
            "1x2": [(0,0,0.5,1), (0.5,0,1,1)],
            "2x1": [(0,0,1,0.5), (0,0.5,1,1)],
            "1x3": [(0,0,0.33,1), (0.33,0,0.66,1), (0.66,0,1,1)],
            "3x1": [(0,0,1,0.33), (0,0.33,1,0.66), (0,0.66,1,1)],
            "2x2": [(0,0,0.5,0.5), (0.5,0,1,0.5), (0,0.5,0.5,1), (0.5,0.5,1,1)],
            "1+2": [(0,0,1,0.5), (0,0.5,0.5,1), (0.5,0.5,1,1)],
            "2+1": [(0,0,0.5,0.5), (0.5,0,1,0.5), (0,0.5,1,1)],
        }

        if layout == "custom" and custom_regions:
            regions = []
            for line in custom_regions.strip().split('\n'):
                parts = line.strip().split(',')
                if len(parts) == 4:
                    try:
                        regions.append(tuple(float(p) for p in parts))
                    except ValueError:
                        continue
        else:
            regions = layouts.get(layout, [(0,0,1,1)])

        # Masken erstellen
        masks = []
        for region in regions[:4]:
            x1, y1, x2, y2 = region
            mask = np.zeros((height, width), dtype=np.float32)

            px_x1 = int(x1 * width)
            px_y1 = int(y1 * height)
            px_x2 = int(x2 * width)
            px_y2 = int(y2 * height)

            mask[px_y1:px_y2, px_x1:px_x2] = 1.0

            if feather > 0:
                try:
                    import scipy.ndimage as ndimage
                    feather_px = int(max(width, height) * feather)
                    if feather_px > 0:
                        mask = ndimage.gaussian_filter(mask, sigma=feather_px)
                except ImportError:
                    pass

            masks.append(torch.from_numpy(mask).unsqueeze(0))

        # Auf 4 auffüllen
        while len(masks) < 4:
            masks.append(torch.zeros((1, height, width)))

        return (masks[0], masks[1], masks[2], masks[3], len(regions))


# Node mappings
NODE_CLASS_MAPPINGS = {
    "MaskRegionCreator": MaskRegionCreator,
    "RegionalPromptComposer": RegionalPromptComposer,
    "RegionalConditioningCombiner": RegionalConditioningCombiner,
    "SimpleRegionalPrompt": SimpleRegionalPrompt,
    "MaskFromRegions": MaskFromRegions,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "MaskRegionCreator": "Mask Region Creator",
    "RegionalPromptComposer": "Regional Prompt Composer",
    "RegionalConditioningCombiner": "Regional Conditioning Combiner",
    "SimpleRegionalPrompt": "Simple Regional Prompt (2 Regions)",
    "MaskFromRegions": "Mask From Regions (Multi-Layout)",
}

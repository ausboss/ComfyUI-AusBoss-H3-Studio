"""Stands in for MiniMax H3, so the whole node can be clicked through in seconds with no models and no graphics card.

Link this folder into custom_nodes beside H3 Studio on a test ComfyUI. Never ship it to anybody's own install."""

import sys

import torch


def pixels_of(video):
    frames = [step for step in range(video.shape[2]) for _ in range(1 if step % 5 == 0 else 4)]
    shades = video.mean((0, 1, 3, 4))[frames]
    return torch.ones(len(frames), video.shape[3] * 16, video.shape[4] * 16, 3) * shades[:, None, None, None]


def fake_core(name, **inputs):
    from comfy.nested_tensor import NestedTensor

    if name in ("MiniMaxH3ImageToVideo", "MiniMaxH3ReferenceToVideo"):
        return [["words", {}]], {"length": inputs["length"], "width": inputs["width"], "height": inputs["height"]}
    if name == "MiniMaxH3AddGuide":
        return (inputs["positive"],)
    if name == "RandomNoise":
        return (inputs["noise_seed"],)
    if name == "SamplerCustomAdvanced":
        latent = inputs["latent_image"]
        steps = (latent["length"] - 5) // 17 * 5 + 2
        level = 0.25 + (inputs["noise"] % 7) / 14  # Another seed is another grey, so a new take looks like one.
        video = torch.full((1, 24, steps, latent["height"] // 16, latent["width"] // 16), level)
        return ({"samples": NestedTensor((video, torch.ones(1, 64, 1, round(latent["length"] / 24 * 40))))},)
    if name in ("VAEDecode", "VAEDecodeTiled"):
        return (pixels_of(inputs["samples"]["samples"].tensors[0]),)
    if name == "VAEDecodeAudio":
        steps = inputs["samples"]["samples"].tensors[1].shape[-1]
        return ({"waveform": torch.zeros(1, 2, round(steps / 40 * 44100)), "sample_rate": 44100},)
    if name == "BasicScheduler":
        return (torch.tensor([1.0, 0.0]),)
    return ("x",)


class StandIn:
    CATEGORY = "testing"
    FUNCTION = "give"
    RETURN_TYPES = ("MODEL", "CLIP", "VAE")

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"lora": (["one", "two"],)}}

    def give(self, lora):
        for module in list(sys.modules.values()):
            if hasattr(module, "AusBossH3Studio") and hasattr(module, "core"):
                module.core = fake_core
        return (lora, lora, lora)


NODE_CLASS_MAPPINGS = {"H3StandIn": StandIn}
NODE_DISPLAY_NAME_MAPPINGS = {"H3StandIn": "H3 stand-in"}

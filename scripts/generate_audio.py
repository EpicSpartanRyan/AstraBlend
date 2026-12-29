"""Audio local con Stable Audio Open 1.0 (texto -> estereo 44.1kHz, hasta 47s).
Requiere extra: uv sync --extra audio. Primer uso descarga el modelo (gated en HF).
Uso: generate_audio.py "prompt" salida.wav [--seconds 20]
"""
import argparse, sys
from pathlib import Path

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("prompt"); ap.add_argument("output")
    ap.add_argument("--seconds", type=float, default=20.0)
    a = ap.parse_args()
    if not 0 < a.seconds <= 47:
        ap.error("--seconds debe ser mayor que 0 y como máximo 47")
    try:
        import torch
        from diffusers import StableAudioPipeline
        import soundfile as sf
    except ImportError:
        print("Falta el extra de audio: uv sync --extra audio"); return 1
    cuda = torch.cuda.is_available()
    pipe = StableAudioPipeline.from_pretrained(
        "stabilityai/stable-audio-open-1.0", torch_dtype=torch.float16 if cuda else torch.float32)
    pipe = pipe.to("cuda" if cuda else "cpu")
    audio = pipe(a.prompt, audio_end_in_s=a.seconds, num_inference_steps=100, output_type="pt").audios[0]
    Path(a.output).parent.mkdir(parents=True, exist_ok=True)
    sf.write(a.output, audio.T.float().cpu().numpy(), pipe.vae.sampling_rate)
    print(f"Audio -> {a.output}")
    return 0

if __name__ == "__main__":
    sys.exit(main())

"""Offline, one model per process. No model-authored paths, plugins or commands."""

import json
import os
import resource
import sys
import time
from pathlib import Path

from PIL import Image

if __package__:
    from .vision_protocol import fixture, inspect_response, prompt
else:
    from vision_protocol import fixture, inspect_response, prompt

GIB = 1024**3


def prepare(image, edge, smol):
    image = image.convert("RGB")
    image.thumbnail((edge, edge), Image.Resampling.LANCZOS)
    content = image.size
    if smol:
        canvas = Image.new("RGB", (512, 512), "white")
        canvas.paste(image, ((512 - image.width) // 2, (512 - image.height) // 2))
        image = canvas
    return image, content


def memory(torch):
    result = {"peak_rss_mib": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)}
    if torch.cuda.is_available():
        free, total = torch.cuda.mem_get_info()
        result.update(
            free_mib=free // 2**20,
            total_mib=total // 2**20,
            peak_allocated_mib=torch.cuda.max_memory_allocated() // 2**20,
            peak_reserved_mib=torch.cuda.max_memory_reserved() // 2**20,
        )
    return result


def emit(event, **data):
    print(json.dumps(dict(event=event, **data), ensure_ascii=False), flush=True)


def termination(ids, eos, limit):
    stops = eos if isinstance(eos, (list, tuple)) else [eos]
    if ids and ids[-1] in stops:
        return "eos"
    return "length" if len(ids) >= limit else "other"


class Runner:
    def __init__(self, weights, model_key, device, quant):
        import torch
        from transformers import AutoModelForImageTextToText, AutoProcessor

        self.torch = torch
        self.device = device
        self.smol = model_key == "smol500"
        if device == "cuda":
            if not torch.cuda.is_available():
                raise RuntimeError("CUDA unavailable")
            free, total = torch.cuda.mem_get_info()
            ceiling = min(12 * GIB, free - GIB)
            if ceiling < (4 if self.smol else 6 if quant == "nf4" else 10) * GIB:
                raise RuntimeError("Insufficient free GPU memory")
            self.ceiling = ceiling
            torch.cuda.set_per_process_memory_fraction(ceiling / total)
            torch.cuda.reset_peak_memory_stats()
        elif model_key != "smol500":
            raise RuntimeError("CPU restricted to explicit small-model tests")
        else:
            torch.set_num_threads(min(4, os.cpu_count() or 1))
        dtype = torch.float16 if device == "cuda" else torch.float32
        common = {"local_files_only": True, "trust_remote_code": False}
        start = time.monotonic()
        self.processor = AutoProcessor.from_pretrained(weights, **common)
        if self.smol:
            self.processor.image_processor.do_image_splitting = False
            self.processor.image_processor.size = {"longest_edge": 512}
        kwargs = {}
        if quant == "nf4":
            if device != "cuda" or self.smol:
                raise RuntimeError("Unsupported NF4 configuration")
            from transformers import BitsAndBytesConfig

            kwargs["quantization_config"] = BitsAndBytesConfig(
                load_in_4bit=True,
                bnb_4bit_quant_type="nf4",
                bnb_4bit_compute_dtype=torch.float16,
                llm_int8_skip_modules=["visual", "lm_head"],
            )
        self.processor_s = round(time.monotonic() - start, 3)
        start = time.monotonic()
        self.model = AutoModelForImageTextToText.from_pretrained(
            weights,
            dtype=dtype,
            device_map={"": device},
            use_safetensors=True,
            attn_implementation="sdpa",
            **common,
            **kwargs,
        ).eval()
        self.weights_s = round(time.monotonic() - start, 3)
        if quant == "nf4" and not getattr(self.model, "is_loaded_in_4bit", False):
            raise RuntimeError("4-bit load could not be verified")

    def infer(self, images, edge, tokens, context=None, retry=False, video_times=None, retained=()):
        torch = self.torch
        start = time.monotonic()
        pictures, sizes = zip(
            *(prepare(im, min(edge, 512) if self.smol else edge, self.smol) for im in images)
        )
        question = prompt(context, len(images) > 1, retry, retained)
        messages = [
            {
                "role": "user",
                "content": [{"type": "image"} for _ in pictures] + [{"type": "text", "text": question}],
            }
        ]
        if video_times:
            messages[0]["content"] = [{"type": "video"}, {"type": "text", "text": question}]
        text = self.processor.apply_chat_template(messages, add_generation_prompt=True, tokenize=False)
        # For a single bounded retry, prefill syntax only. Never synthesize a value or closing delimiter.
        prefix = '{"description":"' if retry and "description" not in retained else ""
        if video_times:
            import numpy as np

            # Optional native processor probe on sparse pre-decoded evidence only.
            media = {
                "videos": [np.stack([np.asarray(im) for im in pictures])],
                "videos_kwargs": {
                    "do_sample_frames": False,
                    "video_metadata": [
                        {
                            "fps": 1000.0,
                            "total_num_frames": round(video_times[-1] * 1000) + 1,
                            "frames_indices": [round(t * 1000) for t in video_times],
                        }
                    ],
                },
            }
        else:
            media = {"images": list(pictures)}
        inputs = self.processor(text=[text + prefix], return_tensors="pt", **media)
        n = inputs.input_ids.shape[-1]
        if n + tokens > 4096:
            raise ValueError("context limit")
        grid = inputs.get("video_grid_thw" if video_times else "image_grid_thw")
        dims = (
            [[int(w) * 16, int(h) * 16] for _, h, w in grid.tolist()]
            if grid is not None
            else [im.size for im in pictures]
        )
        inputs = inputs.to(self.device)
        pre = time.monotonic() - start
        start = time.monotonic()
        with torch.inference_mode():
            out = self.model.generate(**inputs, do_sample=False, max_new_tokens=tokens, use_cache=True)
        ids = out[:, n:].cpu()
        raw = self.processor.batch_decode(ids, skip_special_tokens=True)[0]
        elapsed = time.monotonic() - start
        start = time.monotonic()
        stop = termination(ids[0].tolist(), self.model.generation_config.eos_token_id, tokens)
        info = inspect_response(prefix + raw, stop == "length")
        valid = info["valid"] or (
            "description" in retained and all(e["reason"] == "required" for e in info["errors"])
        )
        if self.device == "cuda" and torch.cuda.max_memory_reserved() > self.ceiling:
            raise RuntimeError("GPU out of memory budget")
        return dict(
            raw=raw,
            termination_reason=stop,
            truncated=stop == "length",
            token_limit=tokens,
            syntax_prefix=prefix,
            valid=valid,
            input_tokens=n,
            generated_tokens=ids.shape[-1],
            content_sizes=sizes,
            model_sizes=dims,
            preprocessing_s=round(pre, 4),
            generation_s=round(elapsed, 4),
            validation_s=round(time.monotonic() - start, 4),
            **memory(torch),
        )


def classify(exc):
    detail = str(exc).lower()
    if "out of memory" in detail or "insufficient free" in detail:
        return "GPU memory limit or OOM"
    if isinstance(exc, ImportError):
        return "missing or incompatible vision dependency"
    if "bitsandbytes" in detail or "4-bit" in detail:
        return "unsupported 4-bit configuration"
    if "cuda" in detail:
        return "CUDA initialization or inference failed"
    return type(exc).__name__


def process(runner, plan):
    cfg = plan["config"]
    for i, job in enumerate([{"kind": "probe", "ids": []}, *plan["jobs"]]):
        probe = i == 0
        images = [fixture()] if probe else [Image.open(file).convert("RGB") for file in job["files"]]
        if job["kind"] == "sheet":
            sheet = Image.new(
                "RGB", (sum(im.width for im in images), max(im.height for im in images)), "white"
            )
            sheet.paste(images[0])
            sheet.paste(images[1], (images[0].width, 0))
            images = [sheet]
        accepted = False
        reason = ""
        retained = []
        for attempt in range(2):
            edge = min(cfg["edge"], 384) if "OOM" in reason else cfg["edge"]
            tokens = min(cfg["tokens"], 160) if "OOM" in reason else cfg["tokens"]
            try:
                result = runner.infer(
                    images,
                    edge,
                    tokens,
                    job.get("context"),
                    bool(attempt),
                    job.get("times") if job["kind"] == "video" else None,
                    retained,
                )
                emit("generation", job=i, attempt=attempt, **result)
                retained = list(
                    inspect_response(result["syntax_prefix"] + result["raw"], result["truncated"])["fields"]
                )
                accepted = result["valid"]
                if accepted:
                    break
            except Exception as exc:  # noqa: BLE001 - isolate third-party model failures
                reason = classify(exc)
                emit("failure", job=i, attempt=attempt, reason=reason)
                if "OOM" not in reason:
                    break
        if probe and not accepted:
            emit("stopped", reason="Synthetic image check did not return a usable observation")
            return
        if i and not accepted and attempt and "OOM" in reason:
            emit("stopped", reason="Repeated out of memory")
            return
        emit("progress", job=i, accepted=accepted)


def main():
    import torch

    plan = json.loads(Path(sys.argv[1]).read_text())
    cfg = plan["config"]
    start = time.monotonic()
    emit("before_init", torch_version=torch.__version__, **memory(torch))
    runner = Runner(plan["weights"], cfg["model"], cfg["device"], cfg["quantization"])
    emit(
        "initialized",
        processor_s=runner.processor_s,
        weights_s=runner.weights_s,
        initialization_s=round(time.monotonic() - start, 3),
        **memory(torch),
    )
    process(runner, plan)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001 - isolate third-party model failures
        emit("stopped", reason=classify(exc))
        sys.exit(1)

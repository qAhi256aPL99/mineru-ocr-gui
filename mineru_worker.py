"""Run MinerU with a bounded Torch allocator and a CPU VLM."""

import os


def configure_memory():
    import torch

    cpu_only = os.environ.get("MINERU_GUI_CPU_ONLY") == "1"
    budget_mb = int(os.environ.get("MINERU_GUI_MEMORY_MB", "3072"))
    use_cuda = not cpu_only and torch.cuda.is_available()
    os.environ["MINERU_DEVICE_MODE"] = "cuda" if use_cuda else "cpu"
    os.environ["MINERU_MODEL_SMALL_BACKEND"] = "torch"
    os.environ["MINERU_MODEL_VLM_ENGINE"] = "llama-cpp"
    os.environ["MINERU_MODEL_VLM_MAX_CONCURRENCY"] = "1"
    os.environ["MINERU_PROCESSING_WINDOW_SIZE"] = "1"
    # The Windows llama.cpp wheel uses Vulkan, independently of Torch/CUDA.
    os.environ["GGML_VK_VISIBLE_DEVICES"] = ""
    if use_cuda:
        total = torch.cuda.get_device_properties(0).total_memory
        torch.cuda.set_per_process_memory_fraction(min(budget_mb * 1024**2 / total, 1.0), 0)
    print(f"显存策略：PyTorch {'预算 ' + str(budget_mb) + ' MiB' if use_cuda else 'CPU'}；视觉模型 CPU 单并发；每窗口 1 页", flush=True)

    # MinerU 4.0.8 does not expose these engine options through mineru-kit.
    # Override only inside this disposable worker, never installed packages.
    import mineru_llama_cpp
    from mineru.backend.analysis.pdf import constants

    class CpuEngine(mineru_llama_cpp.Engine):
        def __init__(self, *args, **kwargs):
            kwargs.update(n_gpu_layers=0, n_parallel=1)
            super().__init__(*args, **kwargs)

    mineru_llama_cpp.Engine = CpuEngine
    constants.BATCH_RATIO = 1
    constants.OCR_DET_BASE_BATCH_SIZE = 1
    constants.MFR_BASE_BATCH_SIZE = 1
    constants.LAYOUT_BASE_BATCH_SIZE = 1


def main():
    configure_memory()
    from mineru.kit.main import main as kit_main

    try:
        kit_main()
    finally:
        if os.environ["MINERU_DEVICE_MODE"] == "cuda":
            import torch

            print(f"PyTorch 峰值显存：{torch.cuda.max_memory_reserved() / 1024**2:.0f} MiB（不含驱动及其他后端）", flush=True)


if __name__ == "__main__":
    main()

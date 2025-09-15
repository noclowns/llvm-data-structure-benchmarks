import argparse
import contextlib
import logging
import os
import subprocess
from pathlib import Path
from graph_results import parse_benchmark_results, graph_results


def main():
    parser = argparse.ArgumentParser(
        description="Builds & runs benchmarks, saves results, and produces graphs."
    )
    parser.add_argument(
        "-f", "--file", type=str, default=None,
        help="Path to a previously saved benchmark output file. "
             "If not provided, benchmarks are built and run live."
    )
    parser.add_argument(
        "-o", "--output", type=str, default="output.txt",
        help="Path to save benchmark output when running live (default: output.txt)."
    )
    parser.add_argument(
        "-g", "--graphs-dir", type=str, default="graphs",
        help="Directory to save graphs (default: graphs/)."
    )
    parser.add_argument(
        "-m", "--max-elements", type=int, nargs="+",
        default=[64, 256, 1024, 16384],
        help="List of element counts to generate graphs for."
    )
    args = parser.parse_args()

    if args.file:
        logging.info("Using previously saved results from %s", args.file)
        results_raw = Path(args.file).read_text(encoding="utf-8").splitlines()
    else:
        logging.info("Building and running benchmarks...")
        results_raw = build_and_run()
        Path(args.output).write_text("\n".join(results_raw), encoding="utf-8")
        logging.info("Benchmark output saved to %s", args.output)

    graphs_dir = Path(args.graphs_dir)
    graphs_dir.mkdir(parents=True, exist_ok=True)

    for max_elements in args.max_elements:
        logging.info("Generating graph for max_elements=%d", max_elements)
        results = parse_benchmark_results(results_raw, None, max_elements)
        graph_results(results, graphs_dir / f"container_size_up_to_{max_elements}")


def build_and_run():
    """Builds the benchmarks using CMake and runs them, returning raw output lines."""
    with friendly_cd_to_repo_root():
        build_dir = Path("build")
        build_dir.mkdir(exist_ok=True)

        try:
            subprocess.check_call(["cmake", "-S", ".", "-B", str(build_dir)])
            subprocess.check_call(["cmake", "--build", str(build_dir)])
            benchmark_output = subprocess.check_output(
                [str(build_dir / "llvm_data_structure_benchmarks"),
                 "--benchmark_color=false"],
                text=True
            )
        except subprocess.CalledProcessError as e:
            raise RuntimeError("Build or benchmark execution failed.") from e

        return benchmark_output.splitlines()


@contextlib.contextmanager
def friendly_cd_to_repo_root(additional_path: str | None = None):
    """
    Context manager for changing directories to repo root (detected by source file).
    Optionally cd into a subpath inside the repo.
    """
    def _cd_up_until_file_path_exists(file_to_check_for: str, max_levels: int = 3):
        for _ in range(max_levels):
            if file_to_check_for not in os.listdir():
                os.chdir("..")
            else:
                return
        raise FileNotFoundError(
            f"Could not find {file_to_check_for} after {max_levels} directory levels"
        )

    prev_dir = os.getcwd()
    try:
        _cd_up_until_file_path_exists("data_structure_benchmarks.cpp")
        if additional_path:
            os.chdir(additional_path)
        yield
    finally:
        os.chdir(prev_dir)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(message)s")
    main()

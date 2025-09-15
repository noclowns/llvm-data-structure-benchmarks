#!/usr/bin/env python3
import os
import argparse
import re
from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, List, Iterator, Tuple

import plotly.graph_objs as go
import plotly.io as pio

# Ensure 'kaleido' is installed for static image export instead of the depricated 'orca'
try:
    import kaleido  # noqa: F401
except ImportError:
    raise SystemExit(
        "Error: 'kaleido' is not installed. Please install it with:\n\n"
        "    pip install -U kaleido\n"
        "\nThis package is required for plotly image export."
    )

@dataclass
class BenchmarkResults:
    data: dict
    sizes_in_bytes: List[int]
    cardinalities: List[int]


def main():
    parser = argparse.ArgumentParser(description="Graphs the results of running the benchmarks")
    parser.add_argument(
        "--file", type=str, required=True,
        help="Path to the file that contains the benchmark output"
    )
    parser.add_argument(
        "--min_elements", type=int, default=0,
        help="The minimum container size to graph; 0 for no minimum"
    )
    parser.add_argument(
        "--max_elements", type=int, default=0,
        help="The maximum container size to graph; 0 for no maximum"
    )
    args = parser.parse_args()

    with open(args.file) as out_file:
        results = parse_benchmark_results(out_file, args.min_elements, args.max_elements)

    graph_results(results, "out")


def parse_benchmark_results(
    benchmark_output: Iterator[str],
    min_elements: int = 0,
    max_elements: int = 0
) -> BenchmarkResults:
    """
    Parse benchmark output lines into structured results.
    """

    def data_type_to_size(data_type: str) -> int:
        sizes = {"int": 4, "size_16": 16, "size_64": 64}
        if data_type not in sizes:
            raise ValueError(f"Unknown type {data_type}")
        return sizes[data_type]

    benchmark_re = re.compile(
        r"^(\w+)<([\w<>:, ]+), (\w+)>/(\d+)\s+(\d+) ns\s+(\d+) ns\s+(\d+)$"
    )

    data: Dict[str, Dict[int, Dict[str, Dict[int, int]]]] = defaultdict(
        lambda: defaultdict(lambda: defaultdict(dict))
    )
    data_sizes, cardinalities = set(), set()

    for line in benchmark_output:
        match = benchmark_re.match(line)
        if not match:
            continue

        benchmark_fn, container_type, dtype, num_elems, _, cpu_time, _ = match.groups()

        if container_type.startswith("std_"):
            container_type = container_type.replace("std_", "std::")

        data_size = data_type_to_size(dtype)
        num_elems, cpu_time = int(num_elems), int(cpu_time)

        if (not min_elements or num_elems >= min_elements) and \
           (not max_elements or num_elems <= max_elements):
            data[benchmark_fn][data_size][container_type][num_elems] = cpu_time
            data_sizes.add(data_size)
            cardinalities.add(num_elems)

    return BenchmarkResults(
        data=data,
        sizes_in_bytes=sorted(data_sizes),
        cardinalities=sorted(cardinalities)
    )


def graph_results(benchmark_results: BenchmarkResults, out_dir: str) -> None:
    os.makedirs(out_dir, exist_ok=True)

    for benchmark_fn, data_sizes_for_fn in benchmark_results.data.items():
        for data_size, container_types_at_size in data_sizes_for_fn.items():
            max_cardinality = 0
            traces = []

            for container_type, num_elements_for_container in container_types_at_size.items():
                times = [
                    num_elements_for_container.get(card, None)  # None → gap in graph
                    for card in benchmark_results.cardinalities
                ]
                max_cardinality = max(max_cardinality, *num_elements_for_container.keys())

                traces.append(go.Scatter(
                    x=benchmark_results.cardinalities,
                    y=times,
                    mode="lines+markers",
                    name=container_type
                ))

            layout = go.Layout(
                title=f"{benchmark_fn}() Time (at {data_size} Byte Data Size) by Number of Elements",
                xaxis=dict(title="Number of Elements in the Container"),
                yaxis=dict(title="Time (nanoseconds)")
            )
            figure = go.Figure(data=traces, layout=layout)
            output_file = os.path.join(
                out_dir,
                name_file(benchmark_fn, data_size, max_cardinality)
            )
            pio.write_image(figure, output_file)


def name_file(benchmark_function_name: str, data_size: int, max_container_size: int) -> str:
    container_kind = None
    for potential in ["vector", "set", "map"]:
        if f"_{potential}_" in benchmark_function_name:
            container_kind = potential
            break

    op_decoder = {
        "rand_read": "Random reads",
        "sequential_read": "Sequential reads",
        "insert": "Insertion",
        "lookup": "Random lookup",
        "set_read": "Random lookup",
    }

    for key, decoded in op_decoder.items():
        if key in benchmark_function_name:
            return f"{decoded} in {container_kind}s up to {max_container_size} elements ({data_size} byte data).png"

    return f"{benchmark_function_name}_data_size_{data_size}.png"


def debug_dump_data(data: dict) -> None:
    for benchmark_fn, data_by_container_type in data.items():
        print(f"{benchmark_fn}:")
        for container_type, data_by_size in data_by_container_type.items():
            print(f"\t{container_type}")
            for size, data_by_num_elements in data_by_size.items():
                print(f"\t\tData size {size}")
                for elements, cpu_time_ns in data_by_num_elements.items():
                    print(f"\t\t\t{elements}: {cpu_time_ns}")


if __name__ == "__main__":
    main()

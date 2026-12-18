
import csv
import matplotlib.pyplot as plt


# Read average latencies from CSV files
def read_results(filename):

    results = {}

    with open(filename, newline="") as file:

        reader = csv.DictReader(file)

        for row in reader:

            results[row["Experiment"]] = float(
                row["Average (ms)"]
            )

    return results


cache_on = read_results("docs/performance_on.csv")
cache_off = read_results("docs/performance_off.csv")


# Generate comparison chart
def plot_comparison(experiments, labels, title, filename):

    on_values = [cache_on[e] for e in experiments]
    off_values = [cache_off[e] for e in experiments]

    positions = list(range(len(experiments)))
    width = 0.35

    fig, ax = plt.subplots(figsize=(10, 6))

    bars_on = ax.bar(
        [x - width / 2 for x in positions],
        on_values,
        width=width,
        label="With Cache",
        color="#2563EB"
    )

    bars_off = ax.bar(
        [x + width / 2 for x in positions],
        off_values,
        width=width,
        label="Without Cache",
        color="#F59E0B"
    )

    ax.bar_label(bars_on, fmt="%.2f", padding=3)
    ax.bar_label(bars_off, fmt="%.2f", padding=3)

    ax.set_xticks(positions)
    ax.set_xticklabels(labels)

    ax.set_ylabel("Average Response Time (ms)")
    ax.set_title(title)

    ax.set_ylim(
        0, max(on_values + off_values) * 1.25
    )

    ax.legend()
    ax.grid(axis="y", alpha=0.25)
    ax.set_axisbelow(True)

    fig.tight_layout()

    fig.savefig(filename, dpi=300, bbox_inches="tight")

    plt.close(fig)

    print("Saved:", filename)


# Figure 1: Query performance
plot_comparison(
    ["Book Info Query", "Search Query"],
    ["Book Information", "Search"],
    "Query Performance With and Without Cache",
    "docs/query_performance.png"
)


# Figure 2: Write performance
plot_comparison(
    ["Purchase", "Catalog Update"],
    ["Purchase", "Catalog Update"],
    "Write Operation Performance",
    "docs/write_performance.png"
)


# Figure 3: Cache consistency overhead
plot_comparison(
    [
        "Cache Invalidation",
        "Query After Update",
        "Repeated Query"
    ],
    [
        "Invalidation",
        "First Query\nAfter Update",
        "Repeated Query"
    ],
    "Cache Consistency and Invalidation Performance",
    "docs/cache_consistency_performance.png"
)


# Generate combined results table
with open(
    "docs/performance_comparison.csv",
    "w",
    newline=""
) as file:

    writer = csv.writer(file)

    writer.writerow([
        "Operation",
        "With Cache (ms)",
        "Without Cache (ms)",
        "Improvement (%)"
    ])

    for operation in cache_on:

        on = cache_on[operation]
        off = cache_off[operation]

        improvement = ((off - on) / off) * 100

        writer.writerow([
            operation,
            round(on, 4),
            round(off, 4),
            round(improvement, 2)
        ])


print("Saved: docs/performance_comparison.csv")
print("ALL GRAPHS GENERATED SUCCESSFULLY")


import json
import time
import csv
import os
import sys
import statistics
import subprocess
from urllib.request import Request, urlopen
from urllib.error import HTTPError

FRONTEND = "http://localhost:5000"
CATALOG1 = "http://localhost:5001"
CATALOG2 = "http://localhost:5003"

ITEM_ID = 2
QUERY_COUNT = 100
BUY_COUNT = 20
UPDATE_COUNT = 20

# Select benchmark mode
if len(sys.argv) != 2 or sys.argv[1] not in ("on", "off"):
    print("Usage: python performance_test.py on|off")
    sys.exit(1)

mode = sys.argv[1]

# Verify the actual cache configuration
actual_cache_mode = subprocess.check_output(
    [
        "docker", "compose", "exec", "-T", "frontend",
        "python", "-c",
        "import os; print(os.getenv('CACHE_ENABLED', 'true').lower())"
    ],
    text=True
).strip()

expected_mode = "true" if mode == "on" else "false"

if actual_cache_mode != expected_mode:
    raise RuntimeError("Incorrect CACHE_ENABLED configuration")

results = {}


# Send HTTP request and measure latency
def measure_request(url, method="GET", data=None):

    body = None

    if data is not None:
        body = json.dumps(data).encode()

    request = Request(
        url,
        data=body,
        method=method,
        headers={"Content-Type": "application/json"}
    )

    start = time.perf_counter()

    try:
        with urlopen(request, timeout=100) as response:
            raw = response.read()

    except HTTPError as error:
        raise RuntimeError(
            f"HTTP {error.code}: {error.read().decode()}"
        )

    end = time.perf_counter()

    latency_ms = (end - start) * 1000

    return json.loads(raw), latency_ms


# Store one measurement
def save_result(experiment, latency):

    if experiment not in results:
        results[experiment] = []

    results[experiment].append(latency)


# Get book information
def get_book():

    data, latency = measure_request(
        f"{FRONTEND}/info/{ITEM_ID}"
    )

    return data


# Update book through Catalog
def update_book(data):

    return measure_request(
        f"{CATALOG1}/update/{ITEM_ID}",
        method="PUT",
        data=data
    )


# Verify both catalog replicas
def verify_catalog():

    frontend_data = get_book()

    catalog1_data, _ = measure_request(
        f"{CATALOG1}/info/{ITEM_ID}"
    )

    catalog2_data, _ = measure_request(
        f"{CATALOG2}/info/{ITEM_ID}"
    )

    assert frontend_data == catalog1_data == catalog2_data

    return frontend_data


print("=== BAZAR PERFORMANCE TEST ===")
print("Cache enabled:", actual_cache_mode)

initial_book = verify_catalog()
initial_stock = initial_book["quantity"]
initial_price = initial_book["price"]

print("Initial stock:", initial_stock)
print("Initial price:", initial_price)


# Experiment 1: Book Information Queries

print("\nRunning book information query test...")

# Warm-up requests
for _ in range(5):
    get_book()

for _ in range(QUERY_COUNT):

    data, latency = measure_request(
        f"{FRONTEND}/info/{ITEM_ID}"
    )

    save_result("Book Info Query", latency)


# Experiment 2: Search Queries

print("Running search query test...")

search_url = (
    f"{FRONTEND}/search/distributed%20systems"
)

# Warm-up requests
for _ in range(5):
    measure_request(search_url)

for _ in range(QUERY_COUNT):

    data, latency = measure_request(search_url)

    save_result("Search Query", latency)


# Experiment 3: Purchase Requests

print("Running purchase test...")

# Add enough stock for the experiment
update_book({"quantity_change": BUY_COUNT})

for _ in range(BUY_COUNT):

    # Access the book before purchasing
    get_book()

    data, latency = measure_request(
        f"{FRONTEND}/purchase/{ITEM_ID}",
        method="POST"
    )

    assert data["message"] == "Purchase successful"

    save_result("Purchase", latency)

# Verify inventory returned to original quantity
assert verify_catalog()["quantity"] == initial_stock


# Experiment 4: Cache Consistency

print("Running cache consistency test...")

for i in range(UPDATE_COUNT):

    # Fill cache before update
    get_book()

    # Alternate between two prices
    new_price = (
        initial_price + 1
        if i % 2 == 0
        else initial_price
    )

    update_data, update_latency = update_book({
        "price": new_price
    })

    save_result(
        "Cache Invalidation",
        update_data["invalidation_ms"]
    )

    save_result(
        "Catalog Update",
        update_latency
    )

    # First query after invalidation
    data, latency = measure_request(
        f"{FRONTEND}/info/{ITEM_ID}"
    )

    assert data["price"] == new_price

    save_result(
        "Query After Update",
        latency
    )

    # Repeated query
    data, latency = measure_request(
        f"{FRONTEND}/info/{ITEM_ID}"
    )

    assert data["price"] == new_price

    save_result(
        "Repeated Query",
        latency
    )


# Verify final state

final_book = verify_catalog()

assert final_book["quantity"] == initial_stock
assert final_book["price"] == initial_price

print("\nFinal stock:", final_book["quantity"])
print("Final price:", final_book["price"])


# Create output directory

os.makedirs("docs", exist_ok=True)

summary_file = f"docs/performance_{mode}.csv"
samples_file = f"docs/performance_samples_{mode}.csv"


# Save individual measurements

with open(samples_file, "w", newline="") as file:

    writer = csv.writer(file)

    writer.writerow([
        "Cache Mode",
        "Experiment",
        "Trial",
        "Latency (ms)"
    ])

    for experiment, values in results.items():

        for trial, value in enumerate(values, 1):

            writer.writerow([
                mode,
                experiment,
                trial,
                round(value, 4)
            ])


# Print and save summary

print("\n=== PERFORMANCE RESULTS ===")

with open(summary_file, "w", newline="") as file:

    writer = csv.writer(file)

    writer.writerow([
        "Experiment",
        "Requests",
        "Average (ms)",
        "Minimum (ms)",
        "Maximum (ms)"
    ])

    for experiment, values in results.items():

        average = statistics.mean(values)
        minimum = min(values)
        maximum = max(values)

        writer.writerow([
            experiment,
            len(values),
            round(average, 4),
            round(minimum, 4),
            round(maximum, 4)
        ])

        print(f"\n{experiment}")
        print(f"Requests: {len(values)}")
        print(f"Average: {average:.4f} ms")
        print(f"Minimum: {minimum:.4f} ms")
        print(f"Maximum: {maximum:.4f} ms")


print("\nSummary saved to:", summary_file)
print("Raw measurements saved to:", samples_file)
print("\nPERFORMANCE TEST COMPLETED")

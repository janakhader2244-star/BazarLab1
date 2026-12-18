
import json
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from concurrent.futures import ThreadPoolExecutor

FRONTEND = "http://localhost:5000"
CATALOG1 = "http://localhost:5001"
CATALOG2 = "http://localhost:5003"
ORDER1 = "http://localhost:5002"
ORDER2 = "http://localhost:5004"

ITEM_ID = 2


# Send an HTTP request
def send_request(url, method="GET", data=None):

    body = None

    if data is not None:
        body = json.dumps(data).encode()

    request = Request(
        url,
        data=body,
        method=method,
        headers={"Content-Type": "application/json"}
    )

    try:
        with urlopen(request, timeout=100) as response:
            return response.status, json.loads(response.read())

    except HTTPError as error:
        return error.code, json.loads(error.read())


# Send a request and check successful response
def get_data(url):

    status, data = send_request(url)

    assert status == 200, (status, data)

    return data


# Send one purchase request
def purchase(request_id):

    status, data = send_request(
        f"{FRONTEND}/purchase/{ITEM_ID}",
        method="POST"
    )

    return request_id, status, data


print("=== CONCURRENT CONSISTENCY TEST ===")

# Get initial stock and fill the cache
before = get_data(f"{FRONTEND}/info/{ITEM_ID}")
get_data(f"{FRONTEND}/info/{ITEM_ID}")

initial_stock = before["quantity"]

assert initial_stock > 0, "Book must be in stock"

assert before == get_data(f"{CATALOG1}/info/{ITEM_ID}")
assert before == get_data(f"{CATALOG2}/info/{ITEM_ID}")

orders_before = get_data(f"{ORDER1}/orders")

assert orders_before == get_data(f"{ORDER2}/orders")

total_requests = initial_stock + 2

print("Initial stock:", initial_stock)
print("Concurrent purchase requests:", total_requests)

# Send concurrent requests
with ThreadPoolExecutor(max_workers=8) as executor:

    results = list(
        executor.map(
            purchase,
            range(1, total_requests + 1)
        )
    )

successful = 0
rejected = 0
successful_ids = set()

for request_id, status, data in results:

    print(f"Request {request_id}: HTTP {status} - {data}")

    if status == 200:

        successful += 1
        successful_ids.add(data["order_id"])

    elif status == 409:

        rejected += 1


print("\n=== TEST RESULTS ===")

print("Successful purchases:", successful)
print("Rejected purchases:", rejected)

# Verify catalog consistency
catalog1 = get_data(f"{CATALOG1}/info/{ITEM_ID}")
catalog2 = get_data(f"{CATALOG2}/info/{ITEM_ID}")
frontend = get_data(f"{FRONTEND}/info/{ITEM_ID}")

print("Catalog 1 stock:", catalog1["quantity"])
print("Catalog 2 stock:", catalog2["quantity"])
print("Frontend stock:", frontend["quantity"])

assert successful == initial_stock
assert rejected == 2

assert catalog1["quantity"] == 0
assert catalog2["quantity"] == 0
assert frontend["quantity"] == 0

assert catalog1 == catalog2 == frontend

print("Catalog consistency: PASSED")
print("Cache consistency: PASSED")
print("Overselling prevention: PASSED")

# Verify order consistency
orders1 = get_data(f"{ORDER1}/orders")
orders2 = get_data(f"{ORDER2}/orders")

assert orders1 == orders2

assert len(orders1) == len(orders_before) + successful

previous_ids = {order["order_id"] for order in orders_before}

new_ids = {
    order["order_id"]
    for order in orders1
    if order["order_id"] not in previous_ids
}

assert new_ids == successful_ids

print("Order replication consistency: PASSED")

# Restore inventory for future experiments
status, data = send_request(
    f"{CATALOG2}/update/{ITEM_ID}",
    method="PUT",
    data={"quantity_change": successful}
)

assert status == 200

restored = get_data(f"{FRONTEND}/info/{ITEM_ID}")

assert restored["quantity"] == initial_stock
assert restored == get_data(f"{CATALOG1}/info/{ITEM_ID}")
assert restored == get_data(f"{CATALOG2}/info/{ITEM_ID}")

print("Inventory restored:", restored["quantity"])

print("\nALL CONSISTENCY TESTS PASSED")

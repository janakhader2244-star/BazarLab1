
import os
import requests
from urllib.parse import quote
from flask import Flask, jsonify
from itertools import cycle
from threading import Lock, Condition

app = Flask(__name__)

CATALOG_URLS = os.getenv(
    "CATALOG_URLS",
    "http://catalog1:5001,http://catalog2:5001"
).split(",")

ORDER_URLS = os.getenv(
    "ORDER_URLS",
    "http://order1:5002,http://order2:5002"
).split(",")

# Round Robin
catalog_cycle = cycle(CATALOG_URLS)
order_cycle = cycle(ORDER_URLS)

catalog_lock = Lock()
order_lock = Lock()

# In-memory cache
cache = {}

# Cache synchronization
cache_condition = Condition()

# Books currently being updated
updating_items = set()

# Version of each cached book
versions = {}

CACHE_ENABLED = os.getenv(
    "CACHE_ENABLED", "true"
).lower() == "true"


def get_catalog_url():
    with catalog_lock:
        return next(catalog_cycle)


def get_order_url():
    with order_lock:
        return next(order_cycle)


def forward_request(url, method="GET"):
    try:
        print(f"[LOAD BALANCER] {method} {url}", flush=True)

        response = requests.request(
            method,
            url,
            timeout=90 if method == "POST" else 5
        )

        return jsonify(
            response.json()
        ), response.status_code

    except requests.exceptions.JSONDecodeError:
        return jsonify({
            "error": "Invalid backend response"
        }), 502

    except requests.RequestException:
        return jsonify({
            "error": "Backend service unavailable"
        }), 503


def cached_request(cache_key, path, item_id=None):

    while True:

        with cache_condition:

            # Wait until the book update is complete
            ready = cache_condition.wait_for(
                lambda: item_id not in updating_items,
                timeout=10
            )

            if not ready:
                return jsonify({
                    "error": "Book update in progress"
                }), 503

            current_version = versions.get(item_id, 0)

            if CACHE_ENABLED and cache_key in cache:
                print(
                    f"[CACHE HIT] {cache_key}",
                    flush=True
                )

                return jsonify(cache[cache_key]), 200

        if CACHE_ENABLED:
            print(f"[CACHE MISS] {cache_key}", flush=True)
        else:
            print("[CACHE DISABLED]", flush=True)

        catalog_url = get_catalog_url()

        response, status_code = forward_request(
            f"{catalog_url}{path}"
        )

        with cache_condition:

            # Prevent storing outdated data
            if (
                item_id in updating_items
                or versions.get(item_id, 0) != current_version
            ):
                continue

            if CACHE_ENABLED and status_code == 200:

                cache[cache_key] = response.get_json()

                print(
                    f"[CACHE STORE] {cache_key}",
                    flush=True
                )

            return response, status_code


# Invalidate cache before a database update
@app.route("/invalidate/<int:item_id>", methods=["POST"])
def invalidate(item_id):

    with cache_condition:

        if item_id in updating_items:
            return jsonify({
                "error": "Update already in progress"
            }), 409

        updating_items.add(item_id)

        versions[item_id] = versions.get(item_id, 0) + 1

        cache.pop(f"info:{item_id}", None)

        print(
            f"[CACHE INVALIDATE] info:{item_id}",
            flush=True
        )

    return jsonify({
        "message": "Cache invalidated",
        "item_id": item_id
    }), 200


# Allow reads again after synchronization
@app.route("/update-complete/<int:item_id>", methods=["POST"])
def update_complete(item_id):

    with cache_condition:

        updating_items.discard(item_id)

        cache_condition.notify_all()

        print(
            f"[UPDATE COMPLETE] info:{item_id}",
            flush=True
        )

    return jsonify({
        "message": "Update completed"
    }), 200


@app.route("/search/<path:topic>", methods=["GET"])
def search(topic):

    encoded_topic = quote(topic, safe="")

    return cached_request(
        f"search:{topic}",
        f"/search/{encoded_topic}"
    )


@app.route("/info/<int:item_id>", methods=["GET"])
def info(item_id):

    return cached_request(
        f"info:{item_id}",
        f"/info/{item_id}",
        item_id
    )


@app.route("/purchase/<int:item_id>", methods=["POST"])
def purchase(item_id):

    order_url = get_order_url()

    return forward_request(
        f"{order_url}/purchase/{item_id}",
        method="POST"
    )


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=5000,
        threaded=True
    )

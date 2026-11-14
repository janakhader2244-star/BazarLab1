
import os
import requests
from urllib.parse import quote
from flask import Flask, jsonify

app = Flask(__name__)

CATALOG_URL = os.getenv(
    "CATALOG_URL", "http://catalog:5001"
)

ORDER_URL = os.getenv(
    "ORDER_URL", "http://order:5002"
)


def forward_request(url, method="GET"):
    try:
        response = requests.request(
            method, url, timeout=5
        )

        return jsonify(
            response.json()
        ), response.status_code

    except requests.RequestException:
        return jsonify({
            "error": "Backend service unavailable"
        }), 503

    except ValueError:
        return jsonify({
            "error": "Invalid backend response"
        }), 502


@app.route("/search/<path:topic>", methods=["GET"])
def search(topic):
    encoded_topic = quote(topic, safe="")

    return forward_request(
        f"{CATALOG_URL}/search/{encoded_topic}"
    )


@app.route("/info/<int:item_id>", methods=["GET"])
def info(item_id):
    return forward_request(
        f"{CATALOG_URL}/info/{item_id}"
    )


@app.route("/purchase/<int:item_id>", methods=["POST"])
def purchase(item_id):
    return forward_request(
        f"{ORDER_URL}/purchase/{item_id}",
        method="POST"
    )


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=5000,
        threaded=True
    )

